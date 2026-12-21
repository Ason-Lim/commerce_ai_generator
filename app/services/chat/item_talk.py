"""간식 말고 다른 식품(잼·스프레드·오일 …)의 후보를 볼 때도 맛·예산·'없으면 없다고'를 이어 간다 (2026-12-21).

무엇이 잘못됐나: 취향을 기억하는 곳이 간식 흐름(tsnack)뿐이라 '스프레드 중에서 고소하고 안 단 걸로'의 취향이 다음 말에서 사라졌다.
'용량 큰 거 위주로'는 '용량'을 검색했고, '조건에 안 맞으면 억지로 하지 마'는 못 알아들었다.

- 취향은 state['buy_conds']['item'] = {'food','want','avoid','strict'} 한 곳. 그 식품을 보는 동안만 쓴다 — 다른 식품으로 옮기면 쓰지 않는다.
- 판정은 상품명 표기로만. '무가당·저당'은 덜 단 표기, 표기가 없으면 '확인 못 함'이다.
- 보던 후보 안에서만 다시 놓는다. 새로 찾지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import taste_pref

_BEST = re.compile(r"(?:용량|양|중량)\s*대비|가성비")
_ONE = re.compile(r"(?:하나|한\s*개|1개)\s*만|딱\s*하나|제일|가장")
_BIG = re.compile(
    r"(?:용량|양)\S?\s*(?:이\s*)?(?:큰|많은|넉넉한)\s*(?:거|것|걸|순|쪽|상품|제품)|대용량\S{0,2}\s*(?:위주|쪽|순)"
)
_NOT_BIG = re.compile(r"말고|빼|싫|제외|부담|아니")
OIL = re.compile(r"고?\s*올레산|하이\s*올레|고?\s*리놀레산|하이\s*리놀")
_HEAT = re.compile(r"가열|볶|튀기|튀김|부침|굽|요리")
_ASKING = re.compile(r"[?？]\s*$|어때|뭐야|있어|있나|일까|인가|왜|어디|언제|얼마")
_REF = re.compile(r"\d\s*번|[①-⑩]|첫\s*(?:번)?째|두\s*번째|세\s*번째|마지막|이거|그거|저거")
_NAMED = re.compile(
    r"^(?:그럼\s*|아니\s*)?(?P<food>[가-힣A-Za-z ]{1,16}?)\s*(?:쪽으로\s*(?:가자|갈래|볼래|볼게|가\s*볼래)|중에서|중에|중)[\s.,!~]+(?P<rest>.+)$"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _flat(s: str | None) -> str:
    return re.sub(r"\s+", "", s or "")


def base(state: dict) -> dict | None:
    """보던 간식 아닌 후보 목록 — 요청서(brief)가 맡은 목록은 요청서가 받는다."""
    from app.services.chat import brief, followup

    b = followup.base_set(state)
    return b if b and b.get("cards") and not brief.active(state) else None


def conds(state: dict) -> dict:
    """지금 보는 식품의 취향 — 다른 식품을 보고 있으면 빈 것."""
    item = ((state or {}).get("buy_conds") or {}).get("item") or {}
    seen = (state or {}).get("seen") or []
    q = _flat((seen[-1] or {}).get("query")) if seen else ""
    food = _flat(item.get("food"))
    return dict(item) if food and q and (food in q or q in food) else {}


def with_conds(state: dict, food: str, got: dict) -> dict:
    """취향을 더한 새 state — 같은 식품이면 앞의 취향에 더하고, 다른 식품이면 새로 시작한다."""
    was = ((state or {}).get("buy_conds") or {}).get("item") or {}
    same = _flat(was.get("food")) and (_flat(was["food"]) in _flat(food) or _flat(food) in _flat(was["food"]))
    new = taste_pref.merge({k: v for k, v in was.items() if k != "food"} if same else {}, got)
    return dict(state, buy_conds=dict((state or {}).get("buy_conds") or {}, item=dict(new, food=food)))


def lines(state: dict) -> list[str]:
    c = conds(state)
    out = [f"맛·식감: {lab}"] if (lab := taste_pref.label(c)) else []
    return out + (["조건에 맞는 것이 없으면 없다고 말하기"] if c.get("strict") else [])


def _taste(t: str) -> dict:
    tp = taste_pref.read(t) or {}
    got = {k: [x for x in tp.get(k) or [] if x != "spicy"] for k in ("want", "avoid", "strong", "prefer", "weak")}
    out = {k: v for k, v in got.items() if v}
    return dict(out, strict=True) if tp.get("strict") else out


def _other_food(t: str, food: str) -> bool:
    from app.services.chat import food_compare, search_gate

    if any(_flat(k) not in _flat(food) for k in food_compare.concepts_in(t)):
        return True
    return any(
        (w in search_gate._known_words() or search_gate._JOSA.sub("", w) in search_gate._known_words())
        and _flat(search_gate._JOSA.sub("", w)) not in _flat(food)
        for w in re.findall(r"[가-힣]{2,}", t)
    )


def read(text: str, food: str) -> dict | None:
    """보던 후보(food)에 대한 말 — {'kind': taste|strict|best|big|oil, …}. 다른 식품·카드 질문이면 None."""
    from app.services.chat import buy_help

    t = _t(text)
    if not 3 <= len(t) <= 80 or _REF.search(t):
        return None
    if OIL.search(t) and re.search(r"오일|기름|유$", _flat(food)):
        return {"kind": "oil", "heat": bool(_HEAT.search(t))}
    if _other_food(t, food) or re.search(r"간식|주전부리|디저트|안주|군것질", t):
        return None  # 새 부탁이다 — 보던 식품의 예산·취향을 붙이지 않는다
    if _BEST.search(t) and _ONE.search(t):
        return {"kind": "best"}
    if _BIG.search(t) and not _NOT_BIG.search(t):
        return {"kind": "big"}
    got = _taste(t)
    if got.get("strict") and not (got.get("want") or got.get("avoid")):
        return {"kind": "strict", "got": got}
    if not (got.get("want") or got.get("avoid")) or _ASKING.search(t):
        return None
    if not got.get("want") and got.get("avoid") == ["too_sweet"] and buy_help.read(t) == "nosweet":
        return None  # '단 건 싫어' 하나는 예전 구매 상담이 받는다
    return {"kind": "taste", "got": got}


def named(text: str) -> dict | None:
    """'스프레드 중에서 고소하고 안 단 걸로' — 식품 하나와 취향. {'food','got','query'}"""
    from app.services.chat import say_trim, trend_snack

    m = _NAMED.match(_t(text))
    if not m or not say_trim.is_food(m["food"]) or trend_snack.is_snack(m["food"]):
        return None
    food, got = m["food"].strip(), _taste(m["rest"])
    if not (got.get("want") or got.get("avoid")) or _other_food(m["rest"], food):
        return None
    adj = [trend_snack._ADJ[k] for k in got.get("want") or [] if k in trend_snack._ADJ][:1]
    return {"food": food, "got": got, "query": " ".join([*(f"{a}한" for a in adj), food])}


# ── 판정·답 ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _marks(nums: list[int]) -> str:
    from app.services.chat.ref_intent import circled

    return " ".join(circled(n) for n in nums)


def arrange(cards: list[dict], c: dict) -> list[dict]:
    """취향 표기가 확인된 것 → 모르는 것 → 피하고 싶은 표기가 있는 것 (같은 자리에서는 원래 순서)."""
    rank = {"ok": 0, "unknown": 1, "avoid": 2}

    def key(card):
        v, hits, _bad = taste_pref.verdict(card.get("title") or "", c)
        return rank[v], -len(hits) - bool(less_sweet(card, c)), -taste_pref.fit(card.get("title") or "", c)

    return sorted(cards, key=key)


def less_sweet(card: dict, c: dict) -> str | None:
    m = taste_pref.LESS_SWEET.search(card.get("title") or "") if "too_sweet" in (c.get("avoid") or []) else None
    return m[0] if m else None


def note_md(cards: list[dict], c: dict) -> str:
    """목록의 번호별로 무엇이 상품명에서 확인됐나 — 맛을 단정하지 않는다."""
    ok, less, bad, unk = [], [], [], []
    for i, card in enumerate(cards, 1):
        _v, hits, marks = taste_pref.verdict(card.get("title") or "", c)
        low = less_sweet(card, c)
        if hits:
            ok.append(i)
        if low:
            less.append(i)
        if marks:
            bad.append((i, "·".join(marks)))
        if not (hits or low or marks):
            unk.append(i)
    want = "·".join(taste_pref.ATTRS[k]["label"] for k in c.get("want") or [])
    rows = []
    if ok:
        rows.append(f"- 상품명에 **{want}** 쪽 표기(재료 이름 포함)가 있는 것: {_marks(ok)}")
    if less:
        rows.append(f"- 무가당·저당처럼 **덜 단 표기**가 있는 것: {_marks(less)}")
    rows += [f"- {_marks([i])} 피하고 싶다고 하신 쪽의 표기({m})가 있어요" for i, m in bad]
    if unk:
        rows.append(f"- 이름만으로 확인하지 못한 것: {_marks(unk)}")
    return "\n".join(rows) + "\n\n실제 맛은 상품명만으로 알 수 없으니 판매처의 원재료·영양정보를 확인해 주세요."


def money(card: dict, cap: int | None, with_ship: bool) -> str:
    """'ok' · 'ship'(배송비를 몰라 총액 미확인) · 'over'."""
    from app.services.chat import trend_snack

    if cap is None:
        return "ok"
    if with_ship:
        j = trend_snack.judge(card, cap)
        return "ok" if j == "label" else j
    return "ok" if (card.get("price") or 0) <= cap else "over"


def confirmed(card: dict, c: dict, cap: int | None, with_ship: bool) -> bool:
    """말한 조건이 상품명·판매처 표시로 모두 확인됐나."""
    title = card.get("title") or ""
    v, _hits, _bad = taste_pref.verdict(title, c)
    if v == "avoid" or (c.get("want") and v != "ok") or money(card, cap, with_ship) != "ok":
        return False
    return "too_sweet" not in (c.get("avoid") or []) or bool(less_sweet(card, c))


def missing(card: dict, c: dict, cap: int | None, with_ship: bool) -> str:
    title, out = card.get("title") or "", []
    _v, hits, bad = taste_pref.verdict(title, c)
    miss = [taste_pref.ATTRS[k]["label"] for k in c.get("want") or [] if taste_pref.ATTRS[k]["label"] not in hits]
    if miss:
        out.append(f"{'·'.join(miss)} 표기 없음")
    if bad:
        out.append(f"{'·'.join(bad)} 표기 있음")
    if "too_sweet" in (c.get("avoid") or []) and not less_sweet(card, c):
        out.append("덜 단지 표기로 확인 안 됨")
    out += {"ship": ["배송비를 몰라 총액 미확인"], "over": ["예산을 넘음"]}.get(money(card, cap, with_ship), [])
    return " · ".join(out) or "조건 확인됨"


def unit(card: dict) -> tuple[int, str] | None:
    if card.get("per100ml"):
        return card["per100ml"], "100ml"
    return (card["per100g"], "100g") if card.get("per100g") else None


def size(card: dict) -> float | None:
    return card.get("volume_ml") or card.get("weight_g")


def oil_md(food: str | None, heat: bool, cards: list[dict] | None = None) -> str:
    """고올레산·고리놀레산 — 지방산 구성의 이름이다. 건강에 어느 쪽이 낫다고 말하지 않는다."""
    md = (
        "두 이름은 **기름을 이루는 지방산이 다르다**는 뜻이에요.\n"
        "- **고올레산**: 올레산이 많은 종류. 산화(기름이 변하는 것)에 더 강한 편이라 **가열 요리용**으로 고르는 경우가 많아요.\n"
        "- **고리놀레산**: 리놀레산이 많은 종류. 산화가 더 빠른 편이라 **가열하지 않는 용도**에 쓰는 경우가 많아요.\n\n"
        + (
            "가열해서 쓰실 거면 고올레산이라고 적힌 쪽이 맞아요. "
            if heat
            else "어느 쪽이 더 좋다기보다 **어디에 쓰는지**로 골라요. "
        )
        + "몸에 어느 쪽이 나은지는 말씀드리지 않을게요."
    )
    if cards is not None:
        said = [i for i, c in enumerate(cards, 1) if OIL.search(c.get("title") or "")]
        md += (
            f"\n\n보던 **{food}** 후보 중 상품명에 이 표기가 있는 것은 {_marks(said)}예요."
            if said
            else f"\n\n보던 **{food}** 후보는 상품명에 어느 쪽인지 적혀 있지 않아요. 판매처 상세의 **지방산 표시와 '가열용·볶음용' 안내**를 확인해 주세요."
        )
    else:
        md += " 제품 라벨의 **지방산 표시와 사용법(가열용인지)**을 확인해 주세요."
    return md
