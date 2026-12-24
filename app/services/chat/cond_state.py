"""상담 조건을 한 곳에서 — 읽기·고치기·요약을 하나로 (2026-12-18 GPT 평가 '조건을 일부 기억하는 검색 도우미 → 판단의 일관성').

조건은 그동안 세 곳에 따로 있었다.
    state['buy_conds']        구매 조건 (talk_gate.remember · price_talk.remember): 예산·혼자·맛보기·안 맵게·큰 묶음 …
    state['followup']['conds'] 보던 목록에 건 조건 (followup): '○○ 빼고' · '○○만' · 정렬
    state['brief']             긴 부탁을 읽은 요청서 (brief): 꼭 지킬 것·되도록·판매처
같은 말이 곳마다 다르게 요약되거나('혼자'→'처음 맛보기'), 한 곳의 조건이 다른 곳 답에서 빠졌다(예산을 바꾸니 '매운 것 빼고'가 사라짐).

이 모듈이 하는 일
- remember(state, text): 이번 말에서 바뀐 조건만 고친다. 고친 말의 원문을 최근 6개까지 남긴다 (손님 말 그대로).
- view(state): 세 곳을 한 모양으로 합친다 — {'food','must','prefer','context','said'} (각 항목 {'key','text'}).
  같은 조건이 두 곳에 있으면 한 번만 쓴다. 요청서가 살아 있으면 요청서의 예산이 먼저다.
- lines(state): 요약 한 줄씩. 조건 정리·비교·가격 상담·요리 요약이 모두 이것을 쓴다.
- excludes(state): 상품을 거를 때 쓸 '빼기' 말 (매운 것 포함).
저장 위치는 그대로 둔다 (화면·기존 흐름을 흔들지 않음). 읽고 쓰는 길만 하나로 모은다.
"""

from __future__ import annotations

SAID_MAX = 6

_MUST_KEYS = ("budget", "solo", "no_big", "not_hot")
_PREFER_KEYS = ("trial", "not_sweet", "big_ok", "pay_first", "ship_split")


def remember(state: dict, text: str) -> dict:
    """이번 말에서 바뀐 구매 조건만 고쳐서 새 state 를 돌려준다."""
    from app.services.chat import out_say, price_talk, shop_hold, talk_gate

    old = dict(state.get("buy_conds") or {})
    new = shop_hold.remember(text, price_talk.remember(text, talk_gate.remember(text, old)))
    if not ((state.get("dish_ctx") or {}).get("dish") or state.get("recipe_id")):      # 요리에서 뺄 재료는 요리 상담이 적는다
        new = out_say.remember(text, new)
    if {k: v for k, v in new.items() if k != "said" and not k.startswith("_")} != {
        k: v for k, v in old.items() if k != "said" and not k.startswith("_")
    }:
        t = " ".join((text or "").split())
        new["said"] = ([s for s in old.get("said") or [] if s != t] + [t])[-SAID_MAX:]
    return dict(state, buy_conds=new)


def excludes(state: dict) -> list[str]:
    fu = (state or {}).get("followup") or {}
    out = [c["word"] for c in fu.get("conds") or [] if c.get("kind") == "exclude" and c.get("word")]
    b = _brief(state)
    for w in (b or {}).get("avoid") or []:
        if w not in out:
            out.append(w)
    for w in ((state or {}).get("buy_conds") or {}).get("avoid") or []:   # 2026-12-19 '생지는 빼 줘' (snack_open)
        if w not in out:
            out.append(w)
    for w in ((state or {}).get("buy_conds") or {}).get("out") or []:     # 2026-12-22 '떡은 일단 빼고' (out_say)
        if w not in out:
            out.append(w)
    if ((state or {}).get("buy_conds") or {}).get("not_hot") and "매운 것" not in out:
        out.append("매운 것")
    return out


def _brief(state: dict) -> dict | None:
    from app.services.chat import brief

    try:
        return brief.active(state or {})
    except Exception:  # noqa: BLE001 — 요청서가 깨져 있어도 다른 조건 요약은 한다
        return None


def food(state: dict) -> str | None:
    b = _brief(state)
    if b:
        from app.services.chat import brief

        return brief.label(b)
    from app.services.chat import cond_change

    return cond_change.food_of(state) or None  # 상품이 없었어도 찾던 식품 (2026-12-24)


def view(state: dict) -> dict:
    from app.services.chat import followup, talk_gate

    c = dict((state or {}).get("buy_conds") or {})
    b = _brief(state)
    must, prefer, context = [], [], []

    def add(bucket: list, key: str, text: str) -> None:
        if text and not any(x["text"] == text for x in must + prefer + context):
            bucket.append({"key": key, "text": text})

    if b:
        from app.services.chat import brief

        for t in brief.conds(b):
            add(must, "brief", t)
        c.pop("budget", None)  # 요청서가 살아 있으면 예산은 요청서 것
    brief_avoid = set((b or {}).get("avoid") or [])
    for w in [x for x in excludes(state) if x not in brief_avoid]:
        add(
            must,
            "exclude",
            "너무 맵지 않게 (상품명의 매운 메뉴 표기로 뺌)" if w == "매운 것" and c.get("not_hot") else f"'{w}' 빼기",
        )
    fu = (state or {}).get("followup") or {}
    for x in fu.get("conds") or []:
        if x.get("kind") != "exclude":
            add(
                must if x.get("kind") in ("include", "label") else prefer,
                x.get("kind") or "follow",
                followup.describe(x),
            )
    for line in talk_gate.cond_lines(
        {k: v for k, v in c.items() if k != "not_hot" or "매운 것" not in excludes(state)}
    ):
        key = next((k for k in _MUST_KEYS + _PREFER_KEYS if c.get(k) and _match(k, line)), "context")
        add(must if key in _MUST_KEYS else prefer if key in _PREFER_KEYS else context, key, line)
    if not b:  # 간식 말고 다른 식품의 맛·'없으면 없다고' (item_talk) — 요청서가 살아 있으면 요청서 것
        from app.services.chat import item_talk, taste_pref

        if "too_sweet" in (item_talk.conds(state).get("avoid") or []):
            prefer = [x for x in prefer if x["key"] != "not_sweet"]  # 같은 말을 두 번 적지 않는다
        rows = item_talk.lines(state)
        for t in rows:
            add(must, "item", t)
        want = (state or {}).get("want_food") or {}
        taste = dict(want.get("taste") or {})
        if want.get("food") and not rows:  # 찾던 식품에 말한 맛·표기·드릴 분도 함께 (2026-12-24 cond_change)
            twice = {"too_sweet": c.get("not_sweet"), "spicy": "매운 것" in excludes(state)}
            for k in ("avoid", "strong"):
                taste[k] = [x for x in taste.get(k) or [] if not twice.get(x)]
            if lab := taste_pref.label(taste):
                add(must, "item", f"맛·식감: {lab}")
            for m in want.get("marks") or []:
                add(must, "mark", f"{m} 표기")
        if who := ((state or {}).get("cond_who") or {}).get("who"):
            add(context, "who", f"드릴 분: {who}")
        from app.services.chat import first_read

        for t in first_read.rows(state):  # 첫 문장 읽기 시험판이 적은 상황·인원·지킬 것 (2026-12-24)
            add(context, "talk", t)
    if c.get("pay_first"):
        add(prefer, "pay_first", "이번에 낼 돈(배송비 포함 총액) 먼저")
    if c.get("ship_split"):
        add(prefer, "ship_split", "배송비 미확인 상품은 따로")
    return {"food": food(state), "must": must, "prefer": prefer, "context": context, "said": list(c.get("said") or [])}


_KEY_WORDS = {
    "budget": "예산",
    "solo": "혼자",
    "no_big": "큰 묶음",
    "not_hot": "맵지",
    "trial": "맛보기",
    "not_sweet": "단",
    "big_ok": "양은 많아도",
}


def _match(key: str, line: str) -> bool:
    w = _KEY_WORDS.get(key)
    return bool(w and w in line)


def lines(state: dict, with_food: bool = True) -> list[str]:
    v = view(state)
    out = [f"찾는 것: '{v['food']}'"] if with_food and v["food"] else []
    return out + [x["text"] for x in v["must"] + v["prefer"] + v["context"]]


def checkable(state: dict) -> dict:
    """상품 판정(consult.verdicts)에 넘길 조건 — 예산·혼자·큰 묶음·맛보기·안 맵게·배송비 포함."""
    c = dict((state or {}).get("buy_conds") or {})
    b = _brief(state)
    if b:
        from app.services.chat import brief

        if (lim := brief.limit(b)) and lim.get("label"):
            c["budget"] = lim["label"].replace("(가정)", "")
            c["with_ship"] = bool(b.get("ship"))
    return {k: c[k] for k in ("budget", "with_ship", "solo", "no_big", "trial", "not_hot") if c.get(k)}
