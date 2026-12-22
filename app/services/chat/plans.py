"""한 대화의 여러 계획 — 오늘 저녁 · 동호회 선물 · 회사 선물 — 을 따로 기억한다 (2026-12-22 큐레이션·선물 측정 SCOPE).

구매 조건(state['buy_conds'])이 대화에 하나뿐이라 '동호회만 32명으로'가 회사 선물의 인원을 바꿨고,
저녁 재료(면 200g)와 선물 예산이 한 줄에 섞였다. topics.py 는 간식과 요리만 나눈다.

state['plans'] = {'now': 이름, 'box': {이름: 접어 둔 기억}}
- '별개로 · 또 따로 · 섞지 마'와 함께 다른 준비를 말하면 지금 기억을 그 이름으로 접어 두고 빈 기억으로 새 계획을 연다.
- 지금 계획의 기억은 늘 하던 자리에 그대로 있다 (다른 흐름은 계획이 있는 줄 몰라도 된다).
- '동호회만 32명으로'는 그 계획만 고친다. 접힌 계획이면 잠깐 펴서 고치고 다시 접는다.
- 알레르기 확인(check_label)과 보여 준 상품 묶음(seen)은 사람과 대화의 것이라 함께 간다.
검색·AI 호출 없음.
"""

from __future__ import annotations

import re

MAX = 5
# 계획마다 따로 두는 기억
KEYS = (
    "buy_conds",
    "own",
    "wide",
    "group_names",
    "picked",
    "chosen",
    "quotes",
    "sheet",
    "followup",
    "mode",
    "season_ctx",
    "recipe_id",
    "servings",
    "last_stock_ingredient_id",
    "cup_ml",
    "dish_purchase",
    "menu_plan",
    "dish_ctx",
    "cook_tip",
    "cook_note",
    "cook_focus",
    "pair_ctx",
    "brief",
    "consult",
    "discover",
    "broad_q",
    "origin",
    "topic_now",
    "topic_conds",
    "kitchen",
    "kitchen_last",
)
_MEAL = r"저녁|점심|아침|야식|집밥|식사"
_GROUP = r"동호회|동아리|회사|직장|거래처|고객사|협력사|직원|임직원|학원|학교|모임|교회|부모님|시댁|처가|친정|친구|가족|이웃|집들이|명절|행사|답례품?|캠핑|여행"
_NAME = re.compile(rf"(?<![가-힣])(?P<n>{_MEAL}|{_GROUP})")
_APART = re.compile(
    r"별개로|별도로|(?:또|아예|이건|이거는?|그건)\s*따로|따로(?=\s*(?:\d|준비|잡|봐|보))|섞지\s*(?:마|말)|다른\s*(?:계획|건)(?:으로|인데|이야)"
)
_THING = re.compile(r"\d|선물|준비|간식|답례|파티|식사|먹")
_ASIDE = re.compile(  # 새 계획의 조건이 아닌, 다른 계획을 두고 하는 말
    rf"(?:{_MEAL}|{_GROUP})\S*\s*(?:계획|건|거|것|쪽|선물|준비)?\S{{0,2}}\s*(?:은|는|이랑|랑|하고|과|와)?\s*(?:그대로\s*)?(?:남겨|두|놔|섞지|건드리지|유지)\S*\s*(?:둬|두|마|말|줘)?\S*"
)
_BACK = re.compile(
    rf"(?P<n>{_MEAL}|{_GROUP})\s*(?:계획|선물|준비|이야기|얘기|건|쪽)?\s*(?:으로|로)\s*(?:다시\s*)?(?:돌아|가자|넘어|갈래|옮)"
)
_ONLY = re.compile(
    rf"(?:이제|이번엔|이번에는|다음은|다시|지금부터)\s*(?P<n>{_MEAL}|{_GROUP})\s*(?:계획|선물|준비|이야기|얘기|건|쪽)?\s*(?:만|부터|이야|보자|볼게)"
)
_NUM = re.compile(r"\d|열|스무|서른|마흔|쉰")
_CHANGE = re.compile(r"바꾸|바꿔|수정|고쳐|변경|늘려|늘리|줄여|줄이|올려|내려|(?:명|원)\s*(?:으로|로)")
_ALL = re.compile(
    r"(?:각|모든|전체|세|두|네|\d)\s*(?:가지\s*)?계획|계획(?:들|별)\S{0,2}|계획\S{0,2}\s*(?:다\s*|모두\s*|전부\s*)?(?:정리|나눠|요약|보여)"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _same(a: str, b: str) -> bool:
    return a == b or a[:2] == b[:2]


def names(state: dict) -> list[str]:
    p = state.get("plans") or {}
    return list(p.get("order") or [])


def _find(word: str, state: dict) -> str | None:
    return next((n for n in names(state) if _same(n, word)), None)


def snapshot(state: dict) -> dict:
    return {k: state[k] for k in KEYS if state.get(k)}


def _open(state: dict, box: dict) -> dict:
    """접어 둔 기억을 편 state — 그 계획에 없던 것은 비운다."""
    out = {**state, **{k: None for k in KEYS if k in state}, **box, "pending": None}
    out["buy_conds"] = dict(box.get("buy_conds") or {})
    return out


def switch(state: dict, name: str) -> dict:
    p = dict(state.get("plans") or {})
    if p.get("now") == name:
        return state
    box = dict(p.get("box") or {})
    box[p["now"]] = snapshot(state)
    mine = box.pop(name, None) or {}
    order = [*names(state), *([] if name in names(state) else [name])]
    return dict(_open(state, mine), plans={"now": name, "order": order, "box": box})


def _busy(state: dict) -> bool:
    """따로 둘 만한 앞 이야기가 있나."""
    from app.services.chat import group_say

    c = state.get("buy_conds") or {}
    return bool(
        state.get("own")
        or state.get("recipe_id")
        or (state.get("dish_ctx") or {}).get("dish")
        or group_say.live(c)
        or c.get("budget")
        or c.get("people")
        or state.get("wide")
    )


def _first_name(state: dict, text: str) -> str:
    """앞 이야기의 이름 — 이번 말이 부른 이름, 앞에서 한 말 속 이름, 없으면 요리 이름."""
    new = _NAME.search(text)
    said = [m["n"] for m in _NAME.finditer(text) if not new or not _same(m["n"], new["n"])]
    before = [
        m["n"]
        for t in state.get("turns") or []
        for m in _NAME.finditer(str((t or {}).get("text") or ""))
        if not new or not _same(m["n"], new["n"])
    ]
    for w in said:
        if w in before or re.fullmatch(_MEAL, w):
            return w
    if before:
        return before[-1]
    return (state.get("own") or {}).get("dish") or (state.get("dish_ctx") or {}).get("dish") or "먼저 말씀하신 것"


def _apart(t: str, name: re.Match) -> bool:
    """따로 하자는 말이 그 이름에 붙어 있나 — '회사 간식 30명, 음료는 따로 준비'는 새 계획이 아니다."""
    m = _APART.search(t)
    return bool(m) and (m.end() <= name.start() or m.start() - name.end() <= 10)


def _named_before(state: dict, name: str) -> bool:
    """계획을 나눈 적이 없는데 이미 그 이름으로 이야기하던 중이면 새 계획이 아니다."""
    said = " ".join(str((x or {}).get("text") or "") for x in state.get("turns") or [])
    return any(_same(m["n"], name) for m in _NAME.finditer(said))


def read(text: str | None, state: dict) -> dict | None:
    """{'kind': start·list·move, ...} — 계획을 나누거나 고르는 말이 아니면 None."""
    t = _t(text)
    if not 4 <= len(t) <= 120:
        return None
    have, now = names(state), (state.get("plans") or {}).get("now")
    if len(have) >= 2 and _ALL.search(t):
        return {"kind": "list"}
    first = _NAME.search(t)
    if first and _apart(t, first) and _THING.search(t) and not _find(first["n"], state) and len(have) < MAX:
        if have or (_busy(state) and not _named_before(state, first["n"])):
            rest = _ASIDE.sub(" ", t[first.start() :])
            return {"kind": "start", "name": first["n"], "rest": " ".join(rest.split())}
    if len(have) < 2:
        return None
    to = None
    if m := _BACK.search(t) or _ONLY.search(t):
        to = _find(m["n"], state)
    head = t[: m.start()] if m else t
    edits, marks = [], list(_NAME.finditer(head))
    for k, e in enumerate(marks):  # 이름마다 그다음 이름 앞까지가 그 계획의 말 — '회사는 50명, 동호회는 32명으로'
        said = head[e.end() : marks[k + 1].start() if k + 1 < len(marks) else len(head)]
        if (n := _find(e["n"], state)) and _NUM.search(said) and (_CHANGE.search(head) or to):
            edits.append({"name": n, "text": said})
    if not to and all(x["name"] == now for x in edits):
        return None  # 지금 계획을 고치는 말은 늘 하던 길이 받는다
    return {"kind": "move", "to": to, "edits": edits, "rest": _t(t[m.end() :]) if to else ""}


def asks_find(rest: str) -> bool:
    return len(rest) >= 5 and bool(re.search(r"추천|찾아|골라|보여\s*(?:줘|주)|알려\s*(?:줘|주)", rest))


def start(state: dict, got: dict, text: str) -> dict:
    if not names(state):
        first = _first_name(state, text)
        if _same(first, got["name"]):
            first = "먼저 말씀하신 것"
        state = dict(state, plans={"now": first, "order": [first], "box": {}})
    return add_conds(switch(state, got["name"]), got["rest"])


def add_conds(state: dict, text: str) -> dict:
    from app.services.chat import cond_state

    # '5만 원에서 7만 원으로 올려' — 바뀐 뒤의 값만
    text = re.sub(
        r"\d[\d,.]*\s*(?:만|천)?\s*(?:원|명|분|곳|군데|세트)\s*에서\s*(?=\d[^.]*(?:으로|로)(?:\s|$|[.!]))", " ", text
    )
    return cond_state.remember(state, text)


def edit(state: dict, name: str, text: str) -> dict:
    """그 계획만 고친다 — 지금 계획은 그대로."""
    now = state["plans"]["now"]
    s = add_conds(switch(state, name), text)
    if s.get("own"):  # 집밥의 인원은 요리 기록에 있다
        from app.services.chat import own_cook

        if (f := own_cook.follow(text, s["own"])) is not None:
            s = dict(s, own=f["o"])
    return switch(s, now)


def view(state: dict, name: str) -> dict:
    p = state["plans"]
    return snapshot(state) if p["now"] == name else dict((p.get("box") or {}).get(name) or {})


def _people(v: dict) -> int | None:
    return (v.get("own") or {}).get("people") or (v.get("buy_conds") or {}).get("people")


def _count(v: dict) -> str | None:
    c = v.get("buy_conds") or {}
    out = [f"{n}명"] if (n := _people(v)) else []
    out += [f"받는 곳 {c['places']}곳"] if int(c.get("places") or 0) >= 2 else []
    out += [f"{c['sets']}세트"] if c.get("sets") else []
    return ", ".join(out) or None


def _budget(v: dict) -> str | None:
    c = v.get("buy_conds") or {}
    if not c.get("budget"):
        return None
    return ("전체 " if c.get("budget_total") else "") + c["budget"] + (" (배송비 포함)" if c.get("with_ship") else "")


def is_meal(name: str, v: dict) -> bool:
    return bool(re.fullmatch(_MEAL, name) or v.get("own") or v.get("recipe_id"))


def unknown(name: str, v: dict) -> list[str]:
    c, out = v.get("buy_conds") or {}, []
    if not _people(v) and not c.get("sets") and not c.get("places"):
        out.append("인원")
    if not c.get("budget"):
        out.append("예산")
    elif not c.get("with_ship"):
        out.append("예산에 배송비를 넣을지")
    if not is_meal(name, v):
        if not (v.get("followup") or {}).get("query") and not v.get("group_names"):
            out.append("식품 종류")
        if not c.get("deadline"):
            out.append("받는 날")
    return out + list((v.get("own") or {}).get("unknown") or [])


def rows(name: str, v: dict) -> list[str]:
    """그 계획에서 말한 조건만."""
    from app.services.chat import group_say, own_cook

    if o := v.get("own"):
        out = [o["dish"], *own_cook.rows(o)]
        if b := _budget(v):
            out.append(f"예산 {b}")
        return out
    return group_say.summary(v.get("buy_conds") or {})


def share(v: dict) -> str | None:
    """전체 예산을 인원으로 나눈 값 — 인원을 바꾸면 달라지는 것."""
    from app.services.chat.budget import parse_budget

    c, n = v.get("buy_conds") or {}, _people(v)
    cap = (parse_budget(c.get("budget") or "") or {}).get("max") if c.get("budget_total") else None
    return f"{n}명이면 한 분당 **{cap // n:,}원**까지예요." if cap and n and n > 1 else None


def _lines(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


def start_md(state: dict, ask: bool = True) -> str:
    name = state["plans"]["now"]
    v = view(state, name)
    got = rows(name, v)
    md = f"**{name}** 계획을 따로 만들었어요.\n" + (_lines(got) if got else "- 아직 적은 조건이 없어요")
    if s := share(v):
        md += f"\n\n{s}"
    md += "\n\n**그대로 둔 계획**\n" + _lines(
        [f"{n}: {', '.join(rows(n, view(state, n))) or '적은 조건 없음'}" for n in names(state) if n != name]
    )
    return md + (
        f"\n\n{name} 계획에 맞는 식품을 정하셨으면 이름을 말씀해 주세요. 조건은 서로 섞지 않을게요." if ask else ""
    )


def move_md(state: dict, edited: list[str], to: str | None) -> str:
    out = []
    for name in dict.fromkeys(edited):
        v = view(state, name)
        md = f"**{name}** 계획만 고쳤어요. 다른 계획은 그대로예요.\n" + _lines(rows(name, v))
        if s := share(v):
            md += f"\n\n{s}"
        out.append(md)
    if to:
        v = view(state, to)
        md = f"지금은 **{to}** 계획이에요.\n" + (_lines(rows(to, v)) or "- 아직 적은 조건이 없어요")
        if not is_meal(to, v):
            if miss := unknown(to, v):
                md += "\n\n**아직 정하지 않은 것**\n" + _lines(miss)
            md += (
                "\n\n**판매처에 확인할 것**\n- 필요한 수량을 살 수 있는지\n- 배송비와 받는 날\n- 필요하시면 세금계산서"
            )
        out.append(md)
    return "\n\n".join(out)


def list_md(state: dict) -> str:
    out = []
    for n in names(state):
        v = view(state, n)
        picked = (v.get("chosen") or {}).get("title")
        out.append(
            f"**{n}**\n- 인원: {_count(v) or '정하지 않음'}\n- 예산: {_budget(v) or '정하지 않음'}\n"
            f"- 아직 모르는 것: {', '.join(unknown(n, v)) or '없음'}\n- 고른 상품: {picked or '없음'}"
        )
    return "계획마다 나눠 적었어요. 새로 찾지 않았어요.\n\n" + "\n\n".join(out) + "\n\n주문한 것은 없어요."
