"""② 기억 갱신 — apply(memory, reading) → (memory', changes[]). 순수 함수(입력을 바꾸지 않는다).

kitchen = {active: 요리, sessions: {요리: {stage, symptoms[], answers{}, tried[], cond{}, history{}, inventory{have, none, exclude, enough,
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


def apply(memory: dict | None, reading: dict) -> tuple[dict, list[dict]]:
    mem = copy.deepcopy(memory or {})
    mem.setdefault("sessions", {})
    changes: list[dict] = []
    dish = reading.get("dish")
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
    for g in [x for x in reading.get("requests") or [] if x in ("recipe", "buy_list")]:
        before = g if g in sess.get("goals", []) else None
        if not before:
            sess.setdefault("goals", []).append(g)
        _change(changes, f"goal:{g}", before, g)
    for k, v in (reading.get("answers") or {}).items():  # 원인 답 — 다른 값이면 fix(앞 판단을 다시)
        ans = sess.setdefault("answers", {})
        _change(changes, f"answer:{k}", ans.get(k), v)
        ans[k] = v
    for k in reading.get("tried") or []:
        before = k if k in sess.get("tried", []) else None
        if not before:
            sess.setdefault("tried", []).append(k)
        _change(changes, f"tried:{k}", before, k)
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
    if len(mem["sessions"]) > _MAX_SESSIONS:
        for old in [d for d in mem["sessions"] if d != dish][: len(mem["sessions"]) - _MAX_SESSIONS]:
            mem["sessions"].pop(old, None)
    return mem, changes
