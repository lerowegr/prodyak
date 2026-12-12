import asyncio
import hashlib
import hmac
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import game
from .store import Store

DIST = Path(__file__).resolve().parents[1] / "web/dist"


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store(os.environ.get("DATA_DIR", "data"))
    app.state.changed = asyncio.Condition()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def token(i):
    return hmac.new(app.state.store.key.encode(), f"seat/{i}".encode(), hashlib.sha256).hexdigest()


def role(auth):
    if not auth:
        return "screen"
    given = auth.removeprefix("Bearer ").encode()
    if hmac.compare_digest(given, app.state.store.key.encode()):
        return "host"
    for i in range(3):
        if hmac.compare_digest(given, token(i).encode()):
            return i
    raise HTTPException(403, "Проверьте код или ссылку места")


@app.get("/api/state")
def state(response: Response, authorization: str = Header(default="")):
    role_id = role(authorization)
    rev, s, undo = app.state.store.read()
    response.headers["Cache-Control"] = "no-store"
    private = role_id == "host"
    cards = []
    for q in s["questions"]:
        card = {k: q[k] for k in ("id", "round", "theme", "value")}
        on_screen = q["id"] == s["active"] and s["phase"] != "modifier"
        if private:
            card.update(q, ready=game.ready(q))
        elif on_screen:
            card.update(prompt=q["prompt"], image=q.get("image"), eligible=q.get("eligible"))
            if s["phase"] == "reveal":
                card["answer"] = q["answer"]
                card["answer_image"] = q.get("answer_image")
        if private or on_screen:
            clip = game.clip_id(q)
            card.update(clip=clip, play_question_clip=clip.startswith("tt-"),
                        vertical=bool(q.get("vertical")))
            if private or s["phase"] == "reveal" or clip.startswith("tt-"):
                card["youtube"] = game.video_id(q.get("youtube")) or game.video_id(q.get("answer"))
        cards.append(card)
    result = {k: v for k,v in s.items() if k not in ("questions", "finals", "supergame")}
    modifier = s.get("modifier")
    if modifier:
        if private:
            result["modifier"] = {**modifier, "needs_score": game.penalty_pending(modifier)}
        elif modifier["kind"] == "penalty" and not modifier["targets"]:
            result["modifier"] = {"title": "Модификатор", "targets": []}
    result["supergame"] = game.public_supergame(s, role_id)
    result.update(rev=rev, questions=cards, role=role_id,
                  clip_preloads=sorted({clip for q in s["questions"] if (clip := game.clip_id(q))}))
    if private:
        result.update(undo=undo, seats=[token(i) for i in range(3)], finals=s["finals"])
    return result


class Action(BaseModel):
    rev: int
    op: str = Field(max_length=20)
    data: dict = Field(default_factory=dict)
    request_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")


@app.post("/api/action")
async def action(a: Action, authorization: str = Header(default="")):
    actor = role(authorization)
    if type(actor) is int and a.op == "final_bet":
        a.data = {**a.data, "seat": actor, "lock": False}
    elif actor != "host":
        raise HTTPException(403, "Нужен пульт ведущей")
    elif a.op == "final_bet":
        a.data["lock"] = True
    try:
        request_id = f"{actor}:{a.request_id}" if a.request_id else None
        version = app.state.store.commit(a.rev, a.op, a.data, request_id)
    except game.RuleError as e:
        raise HTTPException(409, str(e)) from e
    async with app.state.changed:
        app.state.changed.notify_all()
    return {"rev": version}


@app.websocket("/ws")
async def changes(ws: WebSocket):
    await ws.accept()
    sent = -1
    try:
        while True:
            async with app.state.changed:
                revision = app.state.store.read()[0]
                if revision == sent:
                    try:
                        await asyncio.wait_for(app.state.changed.wait(), timeout=12)
                    except TimeoutError:
                        pass
                    revision = app.state.store.read()[0]
            await ws.send_json({"rev": revision})
            sent = revision
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass


@app.get("/media/{name}")
def media(name: str):
    if not re.fullmatch(r"[a-f0-9]{24}\.(jpeg|png|gif|webp)", name):
        raise HTTPException(404)
    target = app.state.store.path / "media" / name
    if not target.is_file():
        raise HTTPException(404)
    return FileResponse(target)


@app.get("/clips/{name}")
def clip(name: str):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}\.mp4", name):
        raise HTTPException(404)
    target = app.state.store.path / "clips" / name
    if not target.is_file():
        raise HTTPException(404)
    return FileResponse(target, media_type="video/mp4")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/")
@app.get("/host")
@app.get("/screen")
@app.get("/player/{seat}")
@app.get("/studio/{layout}")
def page():
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=str(DIST), check_dir=False), name="assets")
