import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from . import game


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.mkdir(exist_ok=True, parents=True)
        self.db = self.path / "episode.sqlite3"
        self.key = os.getenv("HOST_KEY") or self.local_key()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS episode (id INTEGER PRIMARY KEY, rev INTEGER, body TEXT);
                CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, body TEXT);
                CREATE TABLE IF NOT EXISTS command_receipts (key TEXT PRIMARY KEY, rev INTEGER);
            """)
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT body FROM episode WHERE id=1").fetchone()
            if not record:
                source = self.path / "pack.json"
                if not source.exists():
                    source = Path(__file__).with_name("demo.json")
                state = game.initial(json.loads(source.read_text()))
                db.execute("INSERT INTO episode VALUES(1,0,?)", (json.dumps(state),))
            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                if record:
                    self.add_intro_to_unplayed_game(db, json.loads(record[0]))
                db.execute("PRAGMA user_version = 1")

    @staticmethod
    def add_intro_to_unplayed_game(db, state):
        first_round = min(card["round"] for card in state["questions"])
        if (state["phase"] == "board" and state["round"] == first_round
                and state["active"] is None and not state["played"] and not any(state["scores"])):
            state["phase"] = "game_intro"
            db.execute("UPDATE episode SET body=?, rev=rev+1 WHERE id=1", (json.dumps(state, ensure_ascii=False),))

    def local_key(self):
        target = self.path / "host.key"
        if not target.exists():
            with open(target, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.write(secrets.token_urlsafe(24))
        return target.read_text().strip()

    def read(self):
        with closing(sqlite3.connect(self.db)) as db:
            rev, body, undo = db.execute(
                "SELECT rev, body, EXISTS(SELECT 1 FROM history) FROM episode").fetchone()
            return rev, json.loads(body), bool(undo)

    def commit(self, revision, op, data, request_id=None):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if request_id:
                receipt = db.execute("SELECT rev FROM command_receipts WHERE key=?", (request_id,)).fetchone()
                if receipt:
                    return receipt[0]
            rev, before = db.execute("SELECT rev,body FROM episode").fetchone()
            # Bets can arrive at once. The supergame session and stage
            # still have to match when each bet is written.
            game.require(revision == rev or (op == "final_bet" and revision < rev), "Игра уже изменилась")
            if op == "undo":
                previous = db.execute("SELECT id,body FROM history ORDER BY id DESC LIMIT 1").fetchone()
                game.require(previous, "Нет действий для отмены")
                new = previous[1]
                db.execute("DELETE FROM history WHERE id=?", (previous[0],))
            else:
                state = json.loads(before)
                game.apply(state, op, data)
                new = json.dumps(state, ensure_ascii=False)
                db.execute("INSERT INTO history(body) VALUES(?)", (before,))
            db.execute("UPDATE episode SET rev=?,body=? WHERE id=1", (rev+1,new))
            if request_id:
                db.execute("INSERT INTO command_receipts VALUES(?,?)", (request_id, rev+1))
                db.execute("DELETE FROM command_receipts WHERE rev<=?", (rev-1000,))
        return rev+1
