import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from app.store import Store
from tools.sync_episode import sync_episode


class EpisodeUpdateTest(unittest.TestCase):
    def test_replace_question_image_while_video_answer_is_playing(self):
        with tempfile.TemporaryDirectory() as work:
            current, incoming = (Path(work) / name for name in ("live", "new"))
            current.mkdir()
            (incoming / "media").mkdir(parents=True)
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            q = pack["questions"][0]
            q.update(answer="https://youtu.be/abcdefghijk", image="0" * 24 + ".jpeg")
            (current / "pack.json").write_text(json.dumps(pack))
            store = Store(current)
            for rev, (op, data) in enumerate([
                ("game_start", {}),
                ("select", {"id": q["id"]}), ("assign", {"seat": 1}),
                ("correct", {}), ("reveal", {}), ("play", {}),
            ]):
                store.commit(rev, op, data)
            rev, original, _ = store.read()
            image = b"updated question illustration"
            q["image"] = hashlib.sha256(image).hexdigest()[:24] + ".jpeg"
            (incoming / "media" / q["image"]).write_bytes(image)
            (incoming / "pack.json").write_text(json.dumps(pack))
            self.assertEqual(sync_episode(incoming, current), rev + 1)
            _, updated, _ = store.read()
            original["questions"][0]["image"] = q["image"]
            self.assertEqual(updated, original)
            self.assertEqual(sync_episode(incoming, current), rev + 1)
            store.commit(rev + 1, "close", {})
            self.assertEqual(store.read()[1]["phase"], "board")

    def test_merge_preserves_manual_edits_scores_and_undo(self):
        with tempfile.TemporaryDirectory() as work:
            current, incoming = (Path(work) / name for name in ("live", "new"))
            current.mkdir()
            incoming.mkdir()
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            (current / "pack.json").write_text(json.dumps(pack))
            store = Store(current)
            q = pack["questions"][0]
            store.commit(0, "edit", {"id": q["id"], "prompt": "Edited on stage", "answer": q["answer"]})
            store.commit(1, "adjust", {"seat": 0, "delta": 300})
            q.update(prompt="New workbook prompt", answer="New workbook answer")
            (incoming / "pack.json").write_text(json.dumps(pack))
            version = sync_episode(incoming, current)
            self.assertEqual(sync_episode(incoming, current), version)
            _, state, _ = store.read()
            self.assertEqual(state["scores"], [300, 0, 0])
            self.assertEqual(state["questions"][0]["prompt"], "Edited on stage")
            self.assertEqual(state["questions"][0]["answer"], "New workbook answer")
            store.commit(version, "undo", {})
            _, state, _ = store.read()
            self.assertEqual(state["scores"], [0, 0, 0])
            self.assertEqual(state["questions"][0]["answer"], "New workbook answer")

    def test_open_question_can_stay_on_screen_during_unrelated_update(self):
        with tempfile.TemporaryDirectory() as work:
            current, incoming = (Path(work) / name for name in ("live", "new"))
            current.mkdir()
            incoming.mkdir()
            pack = json.loads((Path(__file__).parents[1] / "app/demo.json").read_text())
            pack["questions"].append(dict(pack["questions"][0], id="next"))
            (current / "pack.json").write_text(json.dumps(pack))
            store = Store(current)
            rev = store.commit(0, "game_start", {})
            store.commit(rev, "select", {"id": pack["questions"][0]["id"]})
            pack["questions"][1]["theme"] = "New theme"
            (incoming / "pack.json").write_text(json.dumps(pack))
            version = sync_episode(incoming, current)
            self.assertEqual(store.read()[1]["questions"][1]["theme"], "New theme")
            pack["questions"][0]["answer"] = "Different answer to the open question"
            (incoming / "pack.json").write_text(json.dumps(pack))
            with self.assertRaisesRegex(ValueError, "открытый вопрос"):
                sync_episode(incoming, current)
            self.assertEqual(store.read()[0], version)
