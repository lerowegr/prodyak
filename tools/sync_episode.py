"""Install a private pack on an existing board without resetting scores or host edits."""
import argparse
import filecmp
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path


def publish_file(source, target):
    target.parent.mkdir(exist_ok=True, parents=True)
    if target.is_file() and filecmp.cmp(source, target, shallow=False):
        return
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as staging:
        name = Path(staging.name)
        try:
            with source.open("rb") as stream:
                shutil.copyfileobj(stream, staging)
            staging.flush()
            os.replace(name, target)
        finally:
            name.unlink(missing_ok=True)


def sync_episode(source, dest):
    incoming = json.loads((source / "pack.json").read_bytes())
    db_path = dest / "episode.sqlite3"
    baseline_path = dest / "pack.json"
    if not baseline_path.is_file() or not db_path.is_file():
        raise ValueError("Для обновления нужна существующая база и предыдущий pack.json.")
    before = json.loads(baseline_path.read_bytes())
    old = {q["id"]: q for q in before["questions"]}
    latest = {q["id"]: q for q in incoming["questions"]}
    if list(old) != list(latest) or len(latest) != len(incoming["questions"]):
        raise ValueError("Изменился состав или порядок ячеек. Нужен отдельный прогон.")
    images = {q["image"] for q in latest.values() if q.get("image")}
    images.update(f["answer_image"] for f in incoming.get("finals", []) if f.get("answer_image"))
    for image in images:
        if not re.fullmatch(r"[a-f0-9]{24}\.(jpeg|png|gif|webp)", image):
            raise ValueError("Некорректное имя изображения")
        original = source / "media" / image
        if hashlib.sha256(original.read_bytes()).hexdigest()[:24] != image.split(".")[0]:
            raise ValueError(f"Файл изображения повреждён: {image}")
        publish_file(original, dest / "media" / image)
    for clip in (source / "clips").glob("*.mp4"):
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}\.mp4", clip.name) or not clip.stat().st_size:
            raise ValueError(f"Некорректный файл видео: {clip.name}")
        publish_file(clip, dest / "clips" / clip.name)

    def merged(body):
        state = json.loads(body)
        for q in state["questions"]:
            if q["id"] not in old:  # Additional questions entered by the host.
                continue
            prior, updated = old[q["id"]], latest[q["id"]]
            for key, value in updated.items():
                if q.get(key) == prior.get(key):
                    q[key] = value
        if state.get("finals") == before.get("finals"):
            state["finals"] = incoming.get("finals", [])
        return state

    with sqlite3.connect(db_path, timeout=15) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT rev,body FROM episode WHERE id=1").fetchone()
        if not row:
            raise ValueError("Не найдена активная игра.")
        rev, body = row
        current = json.loads(body)
        updated = merged(body)
        if current != updated:
            active = current["active"]
            if active is not None:
                old_card = next(q for q in current["questions"] if q["id"] == active)
                new_card = next(q for q in updated["questions"] if q["id"] == active)
                # Once the answer is revealed, the prompt and its illustration
                # have left the screen. They can be refreshed during playback.
                protected = ("answer", "clip", "theme", "value", "round")
                if current["phase"] != "reveal":
                    protected += ("prompt", "image")
                if any(old_card.get(k) != new_card.get(k) for k in protected):
                    raise ValueError("Изменился открытый вопрос. Вернитесь на поле и повторите обновление.")
            db.execute("UPDATE episode SET body=?,rev=rev+1 WHERE id=1",
                       (json.dumps(updated, ensure_ascii=False),))
            rev += 1
        for key, snapshot in db.execute("SELECT id,body FROM history").fetchall():
            new_state = merged(snapshot)
            if new_state != json.loads(snapshot):
                db.execute("UPDATE history SET body=? WHERE id=?", (json.dumps(new_state, ensure_ascii=False), key))
        db.commit()
        publish_file(source / "pack.json", baseline_path)
    return rev


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print("Версия игры после обновления:", sync_episode(args.source, args.destination))
