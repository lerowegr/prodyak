import concurrent.futures
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.game import RuleError, apply, initial
from app.store import Store


class GameTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)
        self.act("game_start")

    def act(self, op, **data):
        return self.store.commit(self.store.read()[0], op, data)

    def test_reset_waits_for_host_to_open_the_first_round(self):
        self.act("rename", seat=0, name="Анатолий")
        self.act("reset")
        state = self.store.read()[1]
        self.assertEqual((state["phase"], state["round"]), ("game_intro", 1))
        self.assertEqual(state["names"][0], "Анатолий")
        with self.assertRaisesRegex(RuleError, "Сначала начните игру"):
            self.act("select", id="demo-1")
        self.act("game_start")
        with self.assertRaises(RuleError):
            self.act("game_start")
        self.act("select", id="demo-1")

    def test_upgrade_shows_intro_on_an_unplayed_board_once(self):
        with closing(sqlite3.connect(self.store.db)) as db, db:
            db.execute("PRAGMA user_version=0")
        self.store = Store(self.store.path)
        self.assertEqual(self.store.read()[1]["phase"], "game_intro")
        self.act("game_start")
        self.store = Store(self.store.path)
        self.assertEqual(self.store.read()[1]["phase"], "board")

    def test_retry_after_lost_response_does_not_repeat_command(self):
        self.act("select", id="demo-1")
        self.act("assign", seat=0)
        rev = self.store.read()[0]
        request = "f" * 32
        decided = self.store.commit(rev, "correct", {}, request)
        self.store = Store(self.store.path)
        self.assertEqual(self.store.commit(rev, "correct", {}, request), decided)
        self.assertEqual(self.store.read()[0], decided)
        self.assertEqual(self.store.read()[1]["scores"], [100, 0, 0])

    def test_modifiers_open_separately_and_apply_once(self):
        state = self.store.read()[1]
        card = state["questions"][0]
        self.act("adjust", seat=0, delta=100)
        self.act("edit", id=card["id"], prompt="МОДИФИКАТОР", answer='"-67 баллов"')
        self.act("select", id=card["id"])
        self.assertEqual(self.store.read()[1]["phase"], "modifier")
        self.act("modifier_apply", seat=0)
        with self.assertRaises(RuleError):
            self.act("modifier_apply", seat=0)
        self.assertEqual(self.store.read()[1]["scores"], [100, 0, 0])
        self.act("modifier_score")
        with self.assertRaises(RuleError):
            self.act("modifier_score")
        self.assertEqual(self.store.read()[1]["scores"], [33, 0, 0])
        self.act("modifier_continue")
        self.assertEqual(self.store.read()[1]["played"], [card["id"]])

        self.act("reset")
        self.act("edit", id=card["id"], prompt="ДАЙ ДРУГУ", answer="Ответ")
        self.act("game_start")
        self.act("select", id=card["id"])
        with self.assertRaises(RuleError):
            self.act("modifier_apply", source=0, seat=0)
        self.act("modifier_apply", source=0, seat=2)
        self.act("modifier_continue")
        state = self.store.read()[1]
        self.assertEqual((state["phase"], state["speaker"]), ("speaking", 2))
        with self.assertRaises(RuleError):
            self.act("assign", seat=0)
        self.act("correct")
        self.assertEqual(self.store.read()[1]["scores"], [0, 0, 100])

        self.act("reset")
        self.act("adjust", seat=0, delta=200)
        self.act("adjust", seat=1, delta=100)
        self.act("edit", id=card["id"], prompt="МОДИФИКАТОР", answer="Поменяйся баллами с другим участником")
        self.act("game_start")
        self.act("select", id=card["id"])
        self.act("modifier_apply", source=0, seat=1)
        self.act("modifier_continue")
        self.assertEqual(self.store.read()[1]["scores"], [100, 200, 0])

    def test_legacy_continue_button_scores_penalty_before_returning_to_board(self):
        self.act("edit", id="demo-1", prompt="МОДИФИКАТОР", answer='"-67 баллов"')
        self.act("select", id="demo-1")
        self.act("modifier_apply", seat=0)
        self.act("modifier_continue")
        state = self.store.read()[1]
        self.assertEqual((state["phase"], state["scores"]), ("modifier", [-67, 0, 0]))
        self.act("modifier_continue")
        state = self.store.read()[1]
        self.assertEqual((state["phase"], state["scores"]), ("board", [-67, 0, 0]))

    def test_simultaneous_host_assignments_and_undo_after_restart(self):
        self.act("select", id="demo-1")
        rev = self.store.read()[0]
        def assign(i):
            try:
                self.store.commit(rev, "assign", {"seat": i})
                return True
            except RuleError:
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(assign, [0,1])), 1)
        player = self.store.read()[1]["speaker"]
        self.act("wrong")
        with self.assertRaises(RuleError):
            self.act("assign", seat=player)
        self.act("assign", seat=2)
        self.act("correct")
        self.store = Store(self.store.path)
        self.assertEqual(self.store.read()[1]["scores"][2], 100)
        self.act("undo")
        self.assertEqual(self.store.read()[1]["scores"][2], 0)
        self.act("correct")
        self.act("reveal")
        self.act("close")
        self.act("finish")
        self.assertEqual(self.store.read()[1]["winner"], 2)

    def test_swap_uses_the_players_chosen_for_this_card(self):
        state = initial({"questions": [{
            "id": "swap", "round": 2, "prompt": "МОДИФИКАТОР",
            "answer": "Поменяйся баллами с другим участником",
        }]})
        state.update(scores=[-67, 400, 0], chooser=0)
        apply(state, "game_start", {})
        apply(state, "select", {"id": "swap"})
        self.assertEqual(state["modifier"]["source"], 0)
        apply(state, "modifier_apply", {"source": 1, "seat": 0})
        self.assertEqual(state["scores"], [400, -67, 0])

    def test_reveal_starts_video_answer_with_sound(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            pack["questions"][0]["answer"] = "https://youtu.be/abcdefghijk"
            (Path(folder) / "pack.json").write_text(json.dumps(pack))
            store = Store(folder)
            rev = store.commit(0, "game_start", {})
            store.commit(rev, "select", {"id": pack["questions"][0]["id"]})
            store.commit(rev + 1, "reveal", {})
            state = store.read()[1]
            self.assertEqual(state["phase"], "reveal")
            self.assertTrue(state["playing"])
            store.commit(rev + 2, "play", {})
            self.assertFalse(store.read()[1]["playing"])

    def test_reveal_starts_local_clip_with_sound(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            pack["questions"][0].update(clip="tt-r20c2-01", answer="со звуком")
            (Path(folder) / "pack.json").write_text(json.dumps(pack))
            store = Store(folder)
            rev = store.commit(0, "game_start", {})
            store.commit(rev, "select", {"id": pack["questions"][0]["id"]})
            store.commit(rev + 1, "reveal", {})
            state = store.read()[1]
            self.assertEqual(state["phase"], "reveal")
            self.assertTrue(state["playing"])
            store.commit(rev + 2, "play", {})
            self.assertFalse(store.read()[1]["playing"])

    def test_all_questions_and_tie(self):
        with self.assertRaises(RuleError):
            self.act("finish")
        self.act("select", id="demo-1")
        self.act("defer")
        self.act("select", id="demo-1")
        self.act("reveal")
        self.act("close")
        with self.assertRaises(RuleError):
            self.act("finish")
        self.act("extra", theme="Ничья", prompt="Вопрос", answer="Ответ", value=100, tie=True)
        self.act("assign", seat=1)
        self.act("correct")
        self.act("reveal")
        self.act("close")
        self.act("finish")
        self.assertEqual(self.store.read()[1]["winner"], 1)
