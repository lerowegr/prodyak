"""Rules for a single live episode. SQLite serializes commands in store.py."""
import re
import secrets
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
                phase="game_intro", active=None, played=[], attempted=[], speaker=None,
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


def modifier_for(q):
    prompt = q["prompt"].strip().casefold()
    answer = q["answer"].strip().casefold()
    if prompt == "дай другу":
        return {"kind": "pass", "title": "Дай другу"}
    if prompt == "модификатор":
        penalty = re.fullmatch(r'["«]?[-−]\s*([1-9]\d{0,4})\s+баллов["»]?', answer)
        if penalty:
            points = int(penalty[1])
            return {"kind": "penalty", "title": f"−{points} баллов", "points": points}
        if answer == "поменяйся баллами с другим участником":
            return {"kind": "swap", "title": "Обмен счётом"}
    return None


def penalty_pending(modifier):
    return (modifier["kind"] == "penalty" and bool(modifier["targets"])
            and not modifier.get("scored", True))


def apply_modifier(s, op, d):
    require(s["phase"] == "modifier", "Модификатор уже закрыт")
    modifier = s["modifier"]
    kind = modifier["kind"]
    if op == "modifier_apply":
        require(not modifier["targets"], "Модификатор уже применён")
        target = seat(d.get("seat"))
        targets = [target]
        if kind == "penalty":
            modifier["scored"] = False
        else:
            source = seat(d.get("source", modifier["source"]))
            require(source != target, "Выберите другого участника")
            modifier["source"] = source
            if kind == "swap":
                s["scores"][source], s["scores"][target] = s["scores"][target], s["scores"][source]
                targets.append(source)
        modifier["targets"] = targets
    elif op == "modifier_score" or (op == "modifier_continue" and penalty_pending(modifier)):
        require(kind == "penalty" and modifier["targets"], "Сначала выберите участника для списания")
        require(penalty_pending(modifier), "Штраф уже списан")
        s["scores"][modifier["targets"][0]] -= modifier["points"]
        modifier["scored"] = True
    elif op == "modifier_continue":
        require(modifier["targets"], "Сначала примените модификатор")
        if kind == "pass":
            s.update(phase="speaking", speaker=modifier["targets"][0], buzzed=time.time())
        else:
            s["played"].append(s["active"])
            s.update(phase="board", active=None, modifier=None)


def supergame(s, op, d):
    final = s["supergame"]
    stage = final["stage"]
    if op == "final_open":
        require(stage == "intro", "Темы уже показаны")
        final["stage"] = "topics"
    elif op == "final_exclude":
        topic = d.get("topic")
        require(stage == "topics" and type(topic) is int and topic in final["remaining"], "Тема уже исключена")
        final["remaining"].remove(topic)
        if len(final["remaining"]) == 1:
            final["stage"] = "topic"
    elif op == "final_topic":
        require(stage == "topic", "Сначала исключите четыре темы")
        prompt = text_field(d, "prompt")
        answer = text_field(d, "answer")
        require(prompt and answer, "Заполните финальный вопрос и ответ")
        theme = final["topics"][final["remaining"][0]]
        preset = next((card for card in s["finals"] if card["theme"] == theme), {})
        final.update(stage="bets", prompt=prompt, answer=answer,
                     answer_image=preset.get("answer_image") if preset.get("answer") == answer else None)
    elif op == "final_bet":
        require(stage == "bets" and d.get("session") == final["session"], "Приём ставок закрыт")
        i = seat(d.get("seat"))
        bet = d.get("bet")
        require(type(bet) is int and 0 <= bet <= max(s["scores"][i], 0), "Ставка должна быть от нуля до текущего счёта")
        locks = final.setdefault("bet_locked", [False] * 3)
        require(not locks[i], "Ведущая уже зафиксировала эту ставку")
        final["bets"][i] = bet
        locks[i] = d.get("lock") is True
    elif op == "final_confirm":
        require(stage == "bets" and None not in final["bets"], "Нужны ставки всех троих")
        final["stage"] = "question"
    elif op == "final_judge":
        require(stage == "question" and type(d.get("correct")) is bool, "Идёт другой этап")
        final["correct"][seat(d.get("seat"))] = d["correct"]
    elif op == "final_reveal":
        require(stage == "question" and None not in final["correct"], "Оцените ответы всех троих")
        for i, bet in enumerate(final["bets"]):
            s["scores"][i] += bet if final["correct"][i] else -bet
        final["stage"] = "reveal"
    elif op == "final_win":
        require(stage == "reveal", "Сначала покажите ответ и итоговые очки")
        winner = seat(d.get("seat"))
        require(winner in leaders(s), "Выберите игрока с наибольшим счётом")
        s.update(phase="finished", winner=winner)
    else:
        raise RuleError("Неизвестная команда")


def public_supergame(s, role):
    final = s.get("supergame")
    if s["phase"] != "supergame" or not final:
        return None
    if role == "host":
        return final
    stage, remaining = final["stage"], final["remaining"]
    info = {"stage": stage}
    if stage == "topics":
        info.update(topics=final["topics"], remaining=remaining, turn=(5-len(remaining)) % 3)
    if stage in ("bets", "question", "reveal"):
        info["theme"] = final["topics"][remaining[0]]
    if stage == "bets" and type(role) is int:
        info.update(session=final["session"], own_bet=final["bets"][role],
                    bet_locked=final.get("bet_locked", [False] * 3)[role])
    if stage in ("question", "reveal"):
        info["prompt"] = final["prompt"]
    if stage == "reveal":
        info.update(answer=final["answer"], answer_image=final["answer_image"])
    return info


def apply(s, op, d):
    phase, q = s["phase"], current(s)
    board = phase == "board"
    setup = board or phase == "game_intro"
    if op == "reset":
        questions = [card for card in s["questions"] if not card.get("extra")]
        fresh = initial({"questions": questions, "finals": s["finals"]})
        fresh.update(names=s["names"], motion=s["motion"])
        s.clear()
        s.update(fresh)
    elif op == "game_start":
        require(phase == "game_intro", "Игра уже началась")
        s["phase"] = "board"
    elif op == "round_open":
        require(phase == "round_intro", "Раунд уже открыт")
        s["phase"] = "board"
    elif op in ("modifier_apply", "modifier_score", "modifier_continue"):
        apply_modifier(s, op, d)
    elif op.startswith("final_") and op != "final_start":
        require(phase == "supergame", "Суперигра ещё не открыта")
        supergame(s, op, d)
    elif op in ("edit", "select"):
        item = next((v for v in s["questions"] if v["id"] == d.get("id")), None)
        require(setup and item and item["id"] not in s["played"], "Карточка недоступна")
        if op == "edit":
            item.update(prompt=text_field(d, "prompt"), answer=text_field(d, "answer"))
        else:
            require(board, "Сначала начните игру")
            require(item["round"] == s["round"], "Другой раунд")
            activate(s, item)
            modifier = modifier_for(item)
            s["modifier"] = None
            if modifier:
                s.update(phase="modifier", modifier={**modifier, "source": s["chooser"], "targets": []})
    elif op == "rename":
        name = text_field(d, "name", 64)
        require(setup and name, "Введите имя на этапе выбора")
        s["names"][seat(d.get("seat"))] = name
    elif op == "adjust":
        i = seat(d.get("seat"))
        delta = d.get("delta")
        require(setup and type(delta) is int and 0 < abs(delta) <= 100000, "Укажите поправку к счёту")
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
        if s.get("modifier"):
            require(player in s["modifier"]["targets"], "Вопрос передан другому участнику")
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
            require(q and not s["attempted"] and not s.get("modifier") and phase in ("reading", "open", "speaking")
                    and not q.get("extra"), "После оценки сначала отмените решение")
        s.update(active=None, phase="board", speaker=None, attempted=[], began=None, buzzed=None, modifier=None)
    elif op in ("advance", "extra", "finish", "final_start"):
        require(board and all(v["id"] in s["played"] for v in s["questions"] if v["round"] == s["round"]),
                "В раунде остались вопросы")
        later = sorted({v["round"] for v in s["questions"] if v["round"] > s["round"]})
        if op == "advance":
            require(later, "Это последний раунд")
            s["round"] = later[0]
            s["chooser"] = s["scores"].index(min(s["scores"]))
            s["phase"] = "round_intro"
        elif op == "final_start":
            require(not later and not s["bonus"], "Сначала доиграйте основные раунды")
            topics = [card["theme"] for card in s["finals"]]
            require(len(topics) == len(set(topics)) == 5 and all(topics), "Нужны пять разных тем суперигры")
            s.update(phase="supergame", bonus=True, supergame={
                "stage": "intro", "topics": topics, "remaining": list(range(5)),
                "session": secrets.token_hex(8), "bets": [None] * 3,
                "bet_locked": [False] * 3, "correct": [None] * 3,
            })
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
