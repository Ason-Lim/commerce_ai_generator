"""② 기억 갱신 — apply(memory, reading) → (memory', changes[]). 순수 함수(입력을 바꾸지 않는다).

kitchen = {active: 요리, person: {avoid[]}, sessions: {요리: {stage, symptoms[], answers{}, tried[{action, result}],
unknown[], declined[], asked_last, cond{}, history{}, when, pace, servings, goals[], inventory{have, none, exclude, enough,
amount{}}, said: 차례 수}}}
changes = [{slot, before, after, kind: new|fix|same}] — 답 만들기에서 '아, …군요' / '앞서 …라고 하셨는데' 문장 재료.
2026-12-14 1단계: 지금 경로(dish_ctx·cook_tip·cook_note)는 그대로 두고, 같은 말로 이 기억도 함께 쌓아 시험 표로 비교한다.
"""

from __future__ import annotations

import copy
from typing import Any

_MAX_SESSIONS = 4


def _change(changes: list, slot: str, before: Any, after: Any) -> None:
    if before == after:
        changes.append({"slot": slot, "before": before, "after": after, "kind": "same"})
    else:
        changes.append(
            {"slot": slot, "before": before, "after": after, "kind": "new" if before in (None, [], {}) else "fix"}
        )


def _inventory(sess: dict, items: list, changes: list) -> None:
    inv = sess.setdefault("inventory", {})
    for kind, names, extra in items:
        for n in names:
            if kind in ("have", "enough"):
                before = "none" if n in inv.get("none", []) else ("have" if n in inv.get("have", []) else None)
                inv["none"] = [x for x in inv.get("none", []) if x != n]
                if n not in inv.setdefault("have", []):
                    inv["have"].append(n)
                if kind == "enough" and n not in inv.setdefault("enough", []):
                    inv["enough"].append(n)
                if isinstance(extra, dict) and extra.get("amount"):
                    amt = inv.setdefault("amount", {})
                    _change(changes, f"amount:{n}", amt.get(n), extra["amount"])
                    amt[n] = extra["amount"]
                _change(changes, f"inventory:{n}", before, "have")
            elif kind == "unhave":
                before = "have" if n in inv.get("have", []) else ("none" if n in inv.get("none", []) else None)
                inv["have"] = [x for x in inv.get("have", []) if x != n]
                if n not in inv.setdefault("none", []):
                    inv["none"].append(n)
                _change(changes, f"inventory:{n}", before, "none")
            elif kind == "exclude":
                before = n in inv.get("exclude", [])
                if not before:
                    inv.setdefault("exclude", []).append(n)
                _change(changes, f"exclude:{n}", before or None, True)


def _clear_unknown(sess: dict, slots: tuple[str, ...]) -> None:
    """'모름'은 지금 모르는 상태일 뿐 — 그 칸의 새 정보가 오면 푼다 (GPT 검토 12-14)."""
    sess["unknown"] = [u for u in sess.get("unknown") or [] if u not in slots]
    if not sess["unknown"]:
        sess.pop("unknown")


def _answered(sess: dict, slot: str) -> None:
    """질문 이력 — 물음(asked) · 답받음(answered) · 모름(unknown) · 거절(declined)을 칸마다 따로."""
    sess.setdefault("q", {})[slot] = "answered"
    if slot in ("stage", "servings"):
        _clear_unknown(sess, (slot,))
    if slot in (sess.get("declined") or []):
        sess["declined"] = [d for d in sess["declined"] if d != slot]


def apply(memory: dict | None, reading: dict) -> tuple[dict, list[dict]]:
    mem = copy.deepcopy(memory or {})
    mem.setdefault("sessions", {})
    changes: list[dict] = []
    dish = reading.get("dish")
    for a in reading.get("avoid_always") or []:
        # 손님이 늘 피하는 재료는 요리 기억이 아니라 대화 전체 범위 (요리를 바꿔도 유지 · 대화를 닫으면 함께 닫힘)
        person = mem.setdefault("person", {})
        before = a if a in person.get("avoid", []) else None
        if not before:
            person.setdefault("avoid", []).append(a)
        _change(changes, f"avoid:{a}", before, a)
    if not dish:
        return mem, changes
    if mem.get("active") != dish:
        _change(changes, "dish", mem.get("active"), dish)
        mem["active"] = dish
    sess = mem["sessions"].setdefault(dish, {})
    sess["said"] = sess.get("said", 0) + 1
    if st := reading.get("stage"):
        _change(changes, "stage", sess.get("stage"), st)
        sess["stage"] = st
        _answered(sess, "stage")
    for s in reading.get("symptoms") or []:
        before = s if s in sess.get("symptoms", []) else None
        if not before:
            sess.setdefault("symptoms", []).append(s)
        _change(changes, f"symptom:{s}", before, s)
    for k, v in (reading.get("cond") or {}).items():
        cond = sess.setdefault("cond", {})
        _change(changes, f"cond:{k}", cond.get(k), v)
        cond[k] = v
    for k in ("when", "pace", "servings"):  # 계획 — 시점·여유·인분 (말한 그대로, 날짜로 바꾸지 않는다)
        if reading.get(k):
            _change(changes, k, sess.get(k), reading[k])
            sess[k] = reading[k]
            if k == "servings":
                _answered(sess, "servings")
    for g in [x for x in reading.get("requests") or [] if x in ("recipe", "buy_list")]:
        before = g if g in sess.get("goals", []) else None
        if not before:
            sess.setdefault("goals", []).append(g)
        _change(changes, f"goal:{g}", before, g)
    for k, v in (reading.get("answers") or {}).items():  # 원인 답 — 다른 값이면 fix(앞 판단을 다시)
        ans = sess.setdefault("answers", {})
        _change(changes, f"answer:{k}", ans.get(k), v)
        ans[k] = v
        _answered(sess, f"answer:{k}")
    for k in reading.get("tried") or []:
        # 국의 'salt' 같은 이름만 있는 조치와 {action, result}(결과가 붙은 조치)를 같은 꼴로 — 같은 조치의 새 결과는 fix
        item = k if isinstance(k, dict) else {"action": k}
        tried = sess.setdefault("tried", [])
        old = next((x for x in tried if x["action"] == item["action"]), None)
        _change(
            changes, f"tried:{item['action']}", (old or {}).get("result", old and "tried"), item.get("result", "tried")
        )
        # GPT 검토(12-14): 조치 이름만이 아니라 그때 상황(단계·증상)과 결과를 함께 — 같은 상황에서 다시 권하지 않게
        at = {k: v for k, v in (("stage", sess.get("stage")), ("symptoms", list(sess.get("symptoms") or []))) if v}
        if old is None:
            tried.append(dict(item, at=at) if at else item)
        elif item.get("result"):
            old["result"] = item["result"]
    for k in reading.get("unknown") or []:  # 손님이 모른다고 한 정보 — 다시 묻지 않는다
        before = k if k in sess.get("unknown", []) else None
        if not before:
            sess.setdefault("unknown", []).append(k)
        _change(changes, f"unknown:{k}", before, k)
        sess.setdefault("q", {})[k] = "unknown"
    if reading.get("declined") and (asked := sess.get("asked_last")):
        # '모른다'와 '묻지 말아 달라'는 다르다 — 거절은 그 질문 칸에만 (다른 질문까지 막지 않는다)
        if asked not in sess.setdefault("declined", []):
            sess["declined"].append(asked)
            _change(changes, f"declined:{asked}", None, asked)
        sess.setdefault("q", {})[asked] = "declined"
    if h := reading.get("history"):
        hist = sess.setdefault("history", {})
        used = list(hist.get("used", []))
        for u in h.get("used") or []:
            if u not in used:
                used.append(u)
        if used != hist.get("used", []):
            _change(changes, "history:used", hist.get("used") or None, used)
            hist["used"] = used
        if h.get("oil"):
            _change(changes, "history:oil", hist.get("oil"), h["oil"])
            hist["oil"] = h["oil"]
    if reading.get("inventory"):
        _inventory(sess, reading["inventory"], changes)
        if any(isinstance(e, dict) and e.get("amount") for _, _, e in reading["inventory"]):
            _clear_unknown(sess, ("amount", "weight"))  # 양을 새로 말했으면 '양 모름'은 풀린다
    if len(mem["sessions"]) > _MAX_SESSIONS:
        for old in [d for d in mem["sessions"] if d != dish][: len(mem["sessions"]) - _MAX_SESSIONS]:
            mem["sessions"].pop(old, None)
    return mem, changes


# ── ③ 질문 고르기 재료 (2026-12-14 GPT 설계: 모르는 정보 AND 답에 따라 다음 조치가 달라짐 AND 이미 답하지 않음
#     AND 손님이 모른다고 하거나 답을 거절하지 않음). '답에 따라 달라지는가'는 계획 단계가 판단한다 — 여기서는 나머지 셋.


def known(mem: dict | None, slot: str, dish: str | None = None) -> bool:
    sess = ((mem or {}).get("sessions") or {}).get(dish or (mem or {}).get("active") or "", {})
    if slot.startswith("answer:"):
        return slot.split(":", 1)[1] in (sess.get("answers") or {})
    return bool(sess.get(slot))


def may_ask(mem: dict | None, slot: str, dish: str | None = None) -> bool:
    """이 칸을 물어도 되는가 — 이미 알거나, 모른다고 했거나, 답을 거절한 칸이면 False."""
    sess = ((mem or {}).get("sessions") or {}).get(dish or (mem or {}).get("active") or "", {})
    name = slot.split(":", 1)[-1]
    if known(mem, slot, dish):
        return False
    return name not in (sess.get("unknown") or []) and slot not in (sess.get("declined") or [])


def mark_asked(mem: dict | None, slot: str, dish: str | None = None) -> dict:
    """이번 답에서 물은 칸 — 다음 말이 '그건 패스'면 이 칸을 거절로 적는다."""
    mem = copy.deepcopy(mem or {})
    d = dish or mem.get("active")
    if d:
        sess = mem.setdefault("sessions", {}).setdefault(d, {})
        sess["asked_last"] = slot
        if (sess.get("q") or {}).get(slot) not in ("answered", "unknown", "declined"):
            sess.setdefault("q", {})[slot] = "asked"
    return mem
