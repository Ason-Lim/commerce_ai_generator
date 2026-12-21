"""두 개만 비교 → 둘 중 하나 → 왜 다른 하나는 덜? → 다른 하나로 (2026-12-19 시험 PDF 12 '둘만 비교').

시험: '조건에 맞는 간식 두 개만 비교해 줘'를 알아듣지 못했고, '둘 중 하나만 고르면?'에 7개 중 최저가를 골랐으며,
'왜 다른 하나는 덜 추천해?'에 '걸어 둔 조건이 없어요', '그럼 다른 하나로 할게'에 같은 최저가를 다시 보였다.

원칙
- 비교 쌍(state['pair'])을 고정하고, 고르기·이유·바꾸기는 **그 두 상품 안에서만** 한다. 쌍이 없으면 '다른 하나'를 짐작하지 않는다.
- 단체 준비(인원 × 1인당)가 있으면 **가격보다 배분 수량**: 상품명 개수 표기로 몇 묶음·합계·남는 개수를 계산하고,
  표기가 없으면 '배분 수량 확인 필요'로 둔다 ('10종'은 종류 수라 개수로 보지 않는다 — talk_gate.pack_count).
- 추천한 상품과 손님이 고른 상품을 따로 적는다. 맛·후기가 더 낫다고 말하지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import math
import re

_KINDS = (
    (
        # 2026-12-22: '둘 중 덜 추천한 쪽이 왜 밀린 거야? 난 그쪽이 더 깔끔해 보이는데 그걸로 할게' — 이유를 말하고 그쪽을 고른다
        "why_switch",
        re.compile(
            r"(?:덜\s*추천(?:한|하는|해\s*준)?|안\s*고른|밀린|2순위(?:인|로\s*둔)?)\s*(?:쪽|거|것|상품|게|건).{0,60}?"
            r"(?:그쪽|그걸|그거|그\s*상품|그게|그건)\S{0,2}\s*(?:으로|로)?\s*(?:할게|할래|갈게|정할게|고를게|살게)"
        ),
    ),
    ("pair", re.compile(r"(?:두\s*개|2\s*개|둘|두\s*가지)\s*만\s*(?:\S+\s*)?(?:비교|견줘|견주|골라\s*비교)")),
    ("pick", re.compile(r"둘\s*중(?:에)?\s*(?:에서\s*)?(?:하나|뭐|어느|어떤)")),
    (
        "why_other",
        re.compile(r"왜\s*(?:다른|나머지)\s*(?:하나|거|것|쪽|상품)\S*\s*(?:은|는)?\s*(?:덜|안)\s*(?:추천|권|골라)"),
    ),
    (
        "switch",
        re.compile(
            r"^(?:그럼\s*|그러면\s*|아니\s*)?(?:다른|나머지)\s*(?:하나|거|것|걸|쪽|상품)\S*\s*(?:으로|로)?\s*(?:할게|할래|갈게|정할게|바꿀게|해\s*줘)"
        ),
    ),
)


def read(text: str) -> str | None:
    t = " ".join((text or "").split())
    if 50 < len(t) <= 100 and _KINDS[0][1].search(t):
        return _KINDS[0][0]
    if not t or len(t) > 50:
        return None
    return next((k for k, rx in _KINDS if rx.search(t)), None)


def _budget_max(conds: dict) -> int | None:
    from app.services.chat.budget import parse_budget

    b = parse_budget(conds.get("budget") or "") if conds.get("budget") else None
    return (b or {}).get("max")


def facts(card: dict, conds: dict) -> dict:
    from app.services.chat import talk_gate

    need = talk_gate.need_count(conds)
    n = talk_gate.pack_count(card.get("title") or "")
    price = card.get("price")
    out = {"need": need, "n": n, "price": price, "packs": None, "total": None, "left": None}
    if need and n and price:
        k = math.ceil(need / n)
        out.update(packs=k, total=k * price, left=k * n - need)
    return out


def _score(card: dict, conds: dict, excludes: list[str]) -> tuple:
    from app.services.chat import consult

    v = consult.verdicts(card, conds, excludes)
    f = facts(card, conds)
    cap = _budget_max(conds)
    cost = f["total"] if f["need"] else card.get("price")
    over = bool(cap and cost and (f["total"] if f["need"] else cost) and cost > cap)
    return (
        sum(1 for x in v if x[1] == "no"),
        bool(f["need"]) and f["total"] is None,  # 배분 수량을 모르면 뒤로
        over,
        cost or 10**9,
        sum(1 for x in v if x[1] != "ok"),
    )


def choose_pair(cards: list[dict], conds: dict, excludes: list[str]) -> list[int]:
    idx = [i for i, c in enumerate(cards) if c.get("price") and c.get("key") not in (conds.get("drop_keys") or [])]
    idx.sort(key=lambda i: _score(cards[i], conds, excludes))
    return idx[:2]


def _line(mark: str, card: dict, conds: dict) -> str:
    f = facts(card, conds)
    cap = _budget_max(conds)
    s = f"- **{mark}** {(card.get('title') or '')[:34]} — 상품가 {card['price']:,}원"
    if f["total"] is not None:
        s += f" · {f['n']}개 표기 → **{f['packs']}묶음, 합계 {f['total']:,}원**, {f['left']}개 남음"
        if cap:
            s += " · 예산 안" if f["total"] <= cap else f" · **예산보다 {f['total'] - cap:,}원 많음**"
    elif f["need"]:
        s += f" · 상품명에 개수 표기가 없어 **총 {f['need']}개를 채우려면 몇 묶음인지 확인 필요**"
    elif cap:
        s += " · 예산 안" if card["price"] <= cap else f" · 예산보다 {card['price'] - cap:,}원 많음"
    return s


def pair_md(cards: list[dict], pair: list[int], conds: dict) -> str:
    from app.services.chat import list_talk

    if len(pair) < 2:
        return "견줄 후보가 두 개가 안 돼요. 다른 상품도 찾아볼까요?"
    need = facts(cards[pair[0]], conds)["need"]
    head = (
        f"**{conds['people']}명 · 1인당 {conds['per']}개 → 총 {need}개** 기준으로 두 개만 견줬어요."
        if need
        else "말씀하신 조건으로 두 개만 견줬어요."
    )
    rows = [_line(list_talk.mark(i), cards[i], conds) for i in pair]
    unknown = need and all(facts(cards[i], conds)["total"] is None for i in pair)
    tail = (
        "두 상품 모두 상품명에 개수 표기가 없어 **조건에 맞는다고 확정하지 못했어요** — 가격·상품명 기준 참고 비교예요. "
        "'10종'·'12종'은 종류 수라 나눠 줄 개수로 보지 않았어요."
        if unknown
        else "개수는 상품명 표기 기준이고, 배송비는 넣지 않았어요."
    )
    return head + "\n\n" + "\n".join(rows) + "\n\n" + tail


def _why(a: dict, b: dict, conds: dict) -> str:
    """a 를 b 보다 앞에 둔 이유 — 확인된 차이로만."""
    fa, fb = facts(a, conds), facts(b, conds)
    if fa["need"] and fa["total"] is not None and fb["total"] is None:
        return f"상품명에 개수가 적혀 있어 총 {fa['need']}개를 채울 수 있는지 계산되기 때문이에요"
    if fa["total"] is not None and fb["total"] is not None and fa["total"] != fb["total"]:
        diff = fb["total"] - fa["total"]
        extra = f", 남는 개수도 {fb['left'] - fa['left']}개 적어요" if fb["left"] > fa["left"] else ""
        return f"총 {fa['need']}개를 채우는 상품가 합계가 {diff:,}원 적기 때문이에요{extra}"
    if a.get("price") and b.get("price") and a["price"] != b["price"]:
        return f"상품가가 {b['price'] - a['price']:,}원 낮기 때문이에요"
    return "확인된 조건에서 큰 차이가 없어 앞쪽에 둔 것뿐이에요"


def answer(
    kind: str, state: dict, cards: list[dict], conds: dict, excludes: list[str]
) -> tuple[str, dict | None, int | None]:
    """(답, 새 pair 상태, 보여 줄 카드 번호)."""
    from app.services.chat import list_talk

    pair = dict(state.get("pair") or {})
    keys = [c.get("key") for c in cards]
    idx = [keys.index(k) for k in pair.get("keys") or [] if k in keys]
    if kind == "pair" or (kind == "pick" and len(idx) < 2):
        idx = choose_pair(cards, conds, excludes)
        pair = {"keys": [keys[i] for i in idx], "rec": None, "chosen": None}
        if kind == "pair":
            return pair_md(cards, idx, conds), pair, None
    if kind == "why_switch" and len(idx) < 2 and len(cards) >= 2:  # 견준 쌍이 없으면 보여 준 순서의 앞 두 개
        idx = [0, 1]
        pair = {"keys": [keys[0], keys[1]], "rec": keys[0], "chosen": None}
    if len(idx) < 2:
        return (
            "아직 견준 두 상품이 없어요. **'두 개만 비교해 줘'**라고 하시면 먼저 두 개로 좁힐게요.",
            pair or None,
            None,
        )
    if kind == "pick":
        a, b = sorted(idx, key=lambda i: _score(cards[i], conds, excludes))
        pair["rec"] = keys[a]
        lead = "" if state.get("pair") else pair_md(cards, idx, conds) + "\n\n"
        return (
            lead
            + f"둘 중 하나만 고르면 **{list_talk.mark(a)}**예요. {list_talk.mark(b)}보다 {_why(cards[a], cards[b], conds)}. "
            "맛이나 후기까지 더 낫다는 뜻은 아니에요.",
            pair,
            a,
        )
    rec = keys.index(pair["rec"]) if pair.get("rec") in keys else None
    if kind == "why_switch":
        rec = rec if rec is not None else min(idx, key=lambda i: _score(cards[i], conds, excludes))
        other = next(i for i in idx if i != rec)
        pair.update(rec=keys[rec], chosen=keys[other])
        return (
            f"{list_talk.mark(other)}를 뒤에 둔 이유는, {list_talk.mark(rec)}가 {_why(cards[rec], cards[other], conds)}. "
            f"{list_talk.mark(other)}가 나쁘다는 뜻은 아니에요. 말씀대로 **{list_talk.mark(other)}**로 정할게요. "
            "배송비와 구성은 판매처에서 확인해 주세요.",
            pair,
            other,
        )
    if kind == "why_other":
        if rec is None:
            return (
                "아직 둘 중 하나를 고르지 않았어요. **'둘 중 하나만 골라 줘'**라고 하시면 이유와 함께 고를게요.",
                pair,
                None,
            )
        other = next(i for i in idx if i != rec)
        return (
            f"{list_talk.mark(other)}가 나쁜 상품이라서가 아니라, {list_talk.mark(rec)}가 {_why(cards[rec], cards[other], conds)}. "
            f"{list_talk.mark(other)}가 더 마음에 드시면 그쪽으로 하셔도 돼요.",
            pair,
            None,
        )
    # switch — 추천(또는 지금 고른) 쪽의 반대편으로
    base = keys.index(pair["chosen"]) if pair.get("chosen") in keys else rec
    if base is None:
        return "어느 쪽으로 바꿀지 정해지지 않았어요. 견준 두 상품 중 **번호로** 알려 주세요.", pair, None
    other = next(i for i in idx if i != base)
    pair["chosen"] = keys[other]
    f = facts(cards[other], conds)
    detail = (
        f" {f['packs']}묶음이면 총 {f['packs'] * f['n']}개, 상품가 {f['total']:,}원이고 {f['left']}개가 남아요."
        if f["total"] is not None
        else (" 상품명에 개수 표기가 없어서, 몇 묶음이 필요한지는 판매처에서 확인해 주세요." if f["need"] else "")
    )
    return f"네, **{list_talk.mark(other)}**로 바꿀게요.{detail} 배송비는 아직 확인이 필요해요.", pair, other
