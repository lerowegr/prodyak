import concurrent.futures
import json
import tempfile
import unittest
from pathlib import Path

from app.game import RuleError
from app.store import Store


class GameTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)

    def act(self, op, **data):
        return self.store.commit(self.store.read()[0], op, data)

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

    def test_reveal_starts_video_answer_with_sound(self):
        with tempfile.TemporaryDirectory() as folder:
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            pack["questions"][0]["answer"] = "https://youtu.be/abcdefghijk"
            (Path(folder) / "pack.json").write_text(json.dumps(pack))
            store = Store(folder)
            rev = store.read()[0]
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
            rev = store.read()[0]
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
