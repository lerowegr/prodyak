"""Rules for a single live episode. SQLite serializes commands in store.py."""
import re
import time
from urllib.parse import parse_qs, urlparse


class RuleError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise RuleError(message)


def video_id(value):
    if not isinstance(value, str) or not value.startswith(("https://", "http://")):
        return ""
    try:
        url = urlparse(value)
    except ValueError:
        return ""
    host = (url.hostname or "").lower()
    if host == "youtu.be":
        candidate = url.path.strip("/").split("/")[0]
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com",
                  "youtube-nocookie.com", "www.youtube-nocookie.com"}:
        parts = url.path.strip("/").split("/")
        if parts[0] in {"shorts", "embed", "live"} and len(parts) > 1:
            candidate = parts[1]
        else:
            candidate = parse_qs(url.query).get("v", [""])[0]
    else:
        return ""
    return candidate if re.fullmatch(r"[a-zA-Z0-9_-]{11}", candidate) else ""


def clip_id(q):
    if not q:
        return ""
    clip = q.get("clip")
    if isinstance(clip, str) and re.fullmatch(r"[a-zA-Z0-9_-]{11}", clip):
        return clip
    return video_id(q.get("answer"))


def ready(q):
    return bool((q["prompt"] or q.get("image")) and q["answer"])


def initial(pack):
    return dict(questions=pack["questions"], finals=pack.get("finals", []),
                names=["Председатель комитета 1", "Председатель комитета 2", "Председатель факультета"],
                scores=[0, 0, 0], round=min(q["round"] for q in pack["questions"]),
                phase="board", active=None, played=[], attempted=[], speaker=None,
                began=None, buzzed=None, chooser=None, motion=True, winner=None, bonus=False, replay=0, playing=False)


def current(s):
    return next((q for q in s["questions"] if q["id"] == s["active"]), None)


def leaders(s):
    return [i for i, score in enumerate(s["scores"]) if score == max(s["scores"])]


def seat(value):
    require(type(value) is int and 0 <= value < 3, "Нет такого места")
    return value


def text_field(data, key, limit=2400):
    value = data.get(key, "")
    require(isinstance(value, str) and len(value) <= limit, "Проверьте длину текста")
    return value.strip()


def activate(s, q):
    require(ready(q), "Заполните карточку перед открытием")
    s.update(active=q["id"], playing=False, replay=0, phase="reading", attempted=[], speaker=None, began=None, buzzed=None)


def apply(s, op, d):
    phase, q = s["phase"], current(s)
    board = phase == "board"
    if op == "reset":
        questions = [card for card in s["questions"] if not card.get("extra")]
        fresh = initial({"questions": questions, "finals": s["finals"]})
        fresh.update(names=s["names"], motion=s["motion"])
        s.clear()
        s.update(fresh)
    elif op in ("edit", "select"):
        item = next((v for v in s["questions"] if v["id"] == d.get("id")), None)
        require(board and item and item["id"] not in s["played"], "Карточка недоступна")
        if op == "edit":
            item.update(prompt=text_field(d, "prompt"), answer=text_field(d, "answer"))
        else:
            require(item["round"] == s["round"], "Другой раунд")
            activate(s, item)
    elif op == "rename":
        name = text_field(d, "name", 64)
        require(board and name, "Введите имя на этапе выбора")
        s["names"][seat(d.get("seat"))] = name
    elif op == "adjust":
        i = seat(d.get("seat"))
        delta = d.get("delta")
        require(board and type(delta) is int and 0 < abs(delta) <= 100000, "Укажите поправку к счёту")
        s["scores"][i] += delta
    elif op == "replay":
        require(q, "Откройте карточку")
        s["replay"] = s.get("replay", 0) + 1
    elif op == "play":
        require(phase == "reveal" and clip_id(q), "Сначала раскройте видеоответ")
        s["playing"] = not s.get("playing", False)
        s["replay"] = s.get("replay", 0) + 1
    elif op == "motion":
        s["motion"] = not s["motion"]
    elif op == "assign":
        player = seat(d.get("seat"))
        require(phase in ("reading", "open", "speaking"), "Приём закрыт")
        require(player not in s["attempted"], "Этот игрок уже отвечал")
        if q.get("eligible") is not None:
            require(player in q["eligible"], "Вопрос для лидеров")
        s.update(speaker=player, phase="speaking", buzzed=time.time())
    elif op in ("correct", "wrong"):
        require(phase == "speaking", "Сначала выберите отвечающего")
        i = s["speaker"]
        s["attempted"].append(i)
        s["scores"][i] += q["value"] if op == "correct" else -q["value"]
        if op == "correct":
            s.update(phase="judged", chooser=i)
        else:
            s.update(phase="reading", speaker=None, began=None)
    elif op == "reveal":
        require(phase in ("judged", "reading", "open"), "Сначала завершите ответ")
        s.update(phase="reveal", playing=bool(q and clip_id(q)))
    elif op in ("close", "defer"):
        if op == "close":
            require(phase == "reveal", "Сначала покажите ответ")
            s["played"].append(s["active"])
        else:
            require(q and not s["attempted"] and phase in ("reading", "open", "speaking")
                    and not q.get("extra"), "После оценки сначала отмените решение")
        s.update(active=None, phase="board", speaker=None, attempted=[], began=None, buzzed=None)
    elif op in ("advance", "extra", "finish"):
        require(board and all(v["id"] in s["played"] for v in s["questions"] if v["round"] == s["round"]),
                "В раунде остались вопросы")
        later = sorted({v["round"] for v in s["questions"] if v["round"] > s["round"]})
        if op == "advance":
            require(later, "Это последний раунд")
            s["round"] = later[0]
            s["chooser"] = s["scores"].index(min(s["scores"]))
        elif op == "finish":
            require(not later and len(leaders(s)) == 1, "Нужно определить одного победителя")
            s.update(phase="finished", winner=leaders(s)[0])
        else:
            require(not later, "Сначала доиграйте основные раунды")
            price = d.get("value")
            require(type(price) is int and 0 < price <= 100000, "Укажите стоимость")
            tied = d.get("tie") is True
            require(not tied or len(leaders(s)) > 1, "Лидер уже определён")
            require(tied or not s["bonus"], "Суперигра уже сыграна")
            theme = text_field(d, "theme", 100)
            prompt = text_field(d, "prompt")
            preset = next((f for f in s["finals"] if f["theme"] == theme and f["prompt"] == prompt), {})
            item = dict(id=f'extra-{len(s["questions"])}', round=s["round"]+1, extra=True,
                        theme=theme, prompt=prompt, answer_image=preset.get("answer_image"),
                        answer=text_field(d, "answer"), value=price, image=None, note="",
                        eligible=leaders(s) if tied else None)
            require(item["theme"], "Укажите тему")
            activate(s, item)
            s["questions"].append(item)
            s.update(round=item["round"], bonus=s["bonus"] or not tied)
    else:
        raise RuleError("Неизвестная команда")
