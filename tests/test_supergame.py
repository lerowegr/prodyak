import json
import tempfile
import unittest
from pathlib import Path

from app.game import RuleError, public_supergame
from app.store import Store


class SupergameTest(unittest.TestCase):
    def test_round_transition_through_final_winner(self):
        with tempfile.TemporaryDirectory() as folder:
            demo = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            demo["questions"].append(dict(demo["questions"][0], id="round-2", round=2))
            demo["finals"] = [dict(theme=f"Тема {i}", prompt="Вопрос", answer="Ответ") for i in range(5)]
            (Path(folder) / "pack.json").write_text(json.dumps(demo))
            store = Store(folder)

            def state():
                return store.read()[1]

            def act(op, **data):
                return store.commit(store.read()[0], op, data)

            def play(card):
                act("select", id=card)
                act("reveal")
                act("close")

            act("game_start")
            with self.assertRaises(RuleError):
                act("advance")
            play("demo-1")
            act("advance")
            self.assertEqual((state()["phase"], state()["round"]), ("round_intro", 2))
            act("round_open")
            play("round-2")
            for i, score in enumerate([500, 300, 100]):
                act("adjust", seat=i, delta=score)
            act("final_start")
            self.assertEqual(public_supergame(state(), "screen"), {"stage": "intro"})
            act("final_open")
            for i in range(4):
                view = public_supergame(state(), "screen")
                self.assertEqual(view["turn"], i % 3)
                act("final_exclude", topic=i)
            self.assertEqual(public_supergame(state(), "screen"), {"stage": "topic"})
            act("final_topic", prompt="Вопрос", answer="Ответ")
            revision, snapshot, _ = store.read()
            session = snapshot["supergame"]["session"]
            with self.assertRaises(RuleError):
                act("final_bet", session="old", seat=0, bet=100)
            with self.assertRaises(RuleError):
                act("final_bet", session=session, seat=0, bet=501)
            with self.assertRaises(RuleError):
                act("final_confirm")
            for i, bet in enumerate([350, 200, 0]):
                store.commit(revision, "final_bet", dict(session=session, seat=i, bet=bet))
            act("final_bet", session=session, seat=1, bet=200, lock=True)
            self.assertTrue(public_supergame(state(), 1)["bet_locked"])
            with self.assertRaises(RuleError):
                act("final_bet", session=session, seat=1, bet=100)
            self.assertEqual(public_supergame(state(), 1)["own_bet"], 200)
            self.assertEqual(public_supergame(state(), "screen"), {"stage": "bets", "theme": "Тема 4"})
            self.assertEqual(public_supergame(state(), "host")["bets"], [350, 200, 0])
            act("final_confirm")
            with self.assertRaises(RuleError):
                act("final_bet", session=session, seat=0, bet=1)
            self.assertNotIn("answer", public_supergame(state(), 2))
            for i, correct in enumerate([False, True, True]):
                act("final_judge", seat=i, correct=correct)
            self.assertEqual(state()["scores"], [500, 300, 100])
            act("final_reveal")
            self.assertEqual(state()["scores"], [150, 500, 100])
            self.assertNotIn("bets", public_supergame(state(), "screen"))
            with self.assertRaises(RuleError):
                act("final_win", seat=0)
            act("final_win", seat=1)
            self.assertEqual((state()["phase"], state()["winner"]), ("finished", 1))
            self.assertIsNone(public_supergame(state(), "screen"))
