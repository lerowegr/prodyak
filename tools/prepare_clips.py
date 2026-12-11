"""Prepare the workbook's YouTube answers as browser-playable files for the episode."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def youtube_id(answer):
    url = urlsplit(answer) if answer.startswith(("https://", "http://")) else None
    if not url:
        return None
    if url.hostname == "youtu.be":
        value = url.path.lstrip("/")
    elif url.hostname in ("youtube.com", "www.youtube.com") and url.path == "/watch":
        value = parse_qs(url.query).get("v", [""])[0]
    else:
        return None
    return value if re.fullmatch(r"[a-zA-Z0-9_-]{11}", value) else None


def compatible(path):
    if not path.is_file():
        return False
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,pix_fmt:format=duration",
         "-of", "json", str(path)], capture_output=True, text=True)
    if result.returncode:
        return False
    info = json.loads(result.stdout)
    streams = info.get("streams", [])
    return (any(s.get("codec_name") == "h264" and s.get("pix_fmt") == "yuv420p" for s in streams)
            and any(s.get("codec_name") == "aac" for s in streams)
            and float(info.get("format", {}).get("duration") or 0) > 0)


def prepare(episode):
    questions = json.loads((episode / "pack.json").read_text())["questions"]
    ids = list(dict.fromkeys(i for q in questions if (i := youtube_id(q["answer"]))))
    clips = episode / "clips"
    clips.mkdir(exist_ok=True)
    failed = []
    for video in ids:
        output = clips / f"{video}.mp4"
        if compatible(output):
            print(f"{video}: уже готов")
            continue
        with tempfile.TemporaryDirectory(dir=clips) as temp:
            folder = Path(temp)
            try:
                subprocess.run([sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
                                "--no-progress", "--socket-timeout", "18", "--retries", "1",
                                "-f", "bv*[height<=1080]+ba/b[height<=1080]/best",
                                "-o", str(folder / "source.%(ext)s"),
                                "https://www.youtube.com/watch?v=" + video], check=True)
                source, = folder.glob("source.*")
                encoded = folder / "finished.mp4"
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
                                "-map", "0:v:0", "-map", "0:a:0", "-c:v", "libx264",
                                "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p",
                                "-preset", "fast", "-crf", "20", "-c:a", "aac",
                                "-movflags", "+faststart", str(encoded)], check=True)
                if not compatible(encoded):
                    raise ValueError("MP4 не прошёл проверку формата")
                encoded.replace(output)
            except (subprocess.CalledProcessError, ValueError) as error:
                print(f"{video}: {error}", file=sys.stderr)
                failed.append(video)
    print(f"Готово MP4: {len(ids)-len(failed)} из {len(ids)}.")
    return not failed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episode", type=Path, default=Path("data"))
    sys.exit(0 if prepare(parser.parse_args().episode) else 1)
