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

    def test_simultaneous_buzz_and_undo_after_restart(self):
        self.act("select", id="demo-1")
        rev = self.act("open")
        def buzz(i):
            try:
                self.store.commit(rev, "buzz", {"seat":i})
                return True
            except RuleError:
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(buzz, [0,1])), 1)
        player = self.store.read()[1]["speaker"]
        self.act("wrong")
        self.act("open")
        with self.assertRaises(RuleError):
            self.act("buzz", seat=player)
        self.act("buzz", seat=2)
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
