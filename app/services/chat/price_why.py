"""고른 상품의 값을 따지는 말 — '왜 이리 비싸요?' · '단가도 싼 거예요?' · '너무 많네' (2026-12-24 사용자 PDF).

운영에서 '광천김 … 5g, 384개'(130,490원)를 고르고 '왜 이리 비싸요?'라고 묻자 '이 정보로는 확인하지 못해요'로 끝냈다.
바로 위 카드에 1.92kg · 100g당 6,796원 · 더 싼 후보가 다 나와 있었다. 모르는 것(원가·품질)과 셈으로 답할 수 있는 것을 나눈다.

순서는 늘 같다: 결론 한 문장 → 나눠 본 값 → 함께 보여 준 상품과 견준 값 → 모르는 것 → 다음 선택.
- 총액이 큰 것(양이 많음)과 같은 양의 값이 비싼 것은 다른 일이다. 따로 말한다.
- 숫자는 카드에 이미 계산돼 있는 값만 쓴다. 배송비를 모르면 빼고 본 값이라고 밝힌다.
- 비싼 까닭을 원가·품질·브랜드로 짐작하지 않는다. 양이 적히지 않은 상품은 싸다·비싸다를 말하지 않는다.
- 새로 검색하지 않고 상품 카드도 다시 늘어놓지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_COST = re.compile(r"원가|마진|남겨\s*먹|이윤")
_PAST = re.compile(
    r"(?:어제|지난\s*(?:주|달|번)|평소|예전|(?<![가-힣])전(?:보다|에))\S{0,2}\s*.{0,8}(?:올랐|올라|오른|내렸|내린|쌌|비쌌|싼|비싼|비싸)"
    r"|원래\S{0,2}\s*.{0,8}(?:쌌|비쌌|이\s*(?:가격|값))|(?:값|가격)\S{0,2}\s*(?:이\s*)?(?:올랐|오른|내렸|내린)"
)
_DEAR = r"(?:비싸|비싼|비쌀|비쌈|비쌉)"
_CAUSE = re.compile(
    r"(?:맛있|맛이\s*좋|고급|품질|좋은\s*(?:거|것|김|재료|원료)|재료가\s*좋|브랜드|유명|수입|프리미엄)\S*\s*.{0,8}"
    + _DEAR
    + r"|비싼\s*(?:만큼|값)\S*\s*.{0,8}(?:맛|좋|품질)"
)
_ONE_PIECE = re.compile(
    r"(?<![가-힣\d])(?:(?:한|1)\s*(?:봉지|봉|개|팩|통|캔|병|장|포|알)|하나|낱개)\S{0,2}\s*.{0,6}(?:원이|원인|원\s*\?|얼마|값|가격)"
)
_UNIT = re.compile(
    r"단가(?!요?[\s?!.~]*$)|가성비|(?:양|용량|개수)\S{0,2}\s*(?:에\s*)?(?:비해|비하면|대비|치고)|(?:100\s*(?:g|ml)|그램)\s*당"
    r"|(?<!더\s)(?<!더)(?:싼|저렴한)\s*(?:거|건|편|가격|값)\S{0,3}\s*(?:예요|에요|야|이야|인가|인가요|맞|\?|요\?)"
)
_CHEAPER = re.compile(r"(?:더|좀)\s*(?:싼|저렴한|싸게)|덜\s*비싼|싼\s*(?:거|것|건|걸)\S{0,2}\s*(?:없|있|로|보)")
_MANY = re.compile(
    r"(?:너무|좀|꽤|엄청|이렇게|훨씬)\s*많|많(?:네|은데|다|아요|지\s*않|은\s*거)|다\s*못\s*먹|"
    r"양\S{0,2}\s*(?:좀\s*)?(?:줄여|줄이|적은|작은)|(?:작은|적은)\s*(?:거|것|걸|묶음|양|구성|용량)|소포장|소용량|조금만"
)
_NOT_AMOUNT = re.compile(
    r"단백질|당류|당분|당이|설탕|나트륨|소금|칼로리|지방|첨가|후기|리뷰|종류"
)  # '설탕이 너무 많지 않아요?'
_DIFF = re.compile(
    r"(?:뭐|무엇|뭔|무슨|어떻게)\S{0,2}\s*(?:가|이)?\s*(?:달라|다른|다르|차이)|차이\S{0,2}\s*(?:뭐|뭔|있)"
)
_WHY = re.compile(
    _DEAR
    + r"|(?:값|가격|금액|총액)\S{0,2}\s*(?:(?:좀|너무|꽤|이렇게)\s*)?(?:왜|이상|세|높|많|부담|맞아|맞나|맞는)|왜\s*.{0,8}(?:값|가격|원이|원이나|원인)|부담\s*(?:돼|되|스)"
)
_TELL_ONLY = re.compile(
    r"설명만|(?:다른\s*(?:거|것|상품)\S*\s*)?찾(?:으란|으라는|아\s*달란|아\s*달라는)\s*(?:거|건|게|말)\S*\s*.{0,4}아니"
)

ORDER = (
    ("tell", _TELL_ONLY),
    ("cost", _COST),
    ("past", _PAST),
    ("cause", _CAUSE),
    ("cheaper", _CHEAPER),
    ("many", _MANY),
    ("piece", _ONE_PIECE),
    ("unit", _UNIT),
    ("diff", _DIFF),
    ("why", _WHY),
)
MUCH = 1.3  # 이만큼 더 많으면 '양이 많다' (explain 의 '넉넉한 양'과 같은 기준)
SAME = 0.03  # 3% 안쪽은 '거의 같다'
CHIPS = ["가격 낮은 순으로"]


def read(text: str | None) -> str | None:
    """고른 상품이 있을 때, 그 값·양을 물은 말이면 종류."""
    t = " ".join((text or "").split())
    if not 2 <= len(t) <= 80:
        return None
    return next((k for k, rx in ORDER if rx.search(t) and not (k == "many" and _NOT_AMOUNT.search(t))), None)


def new_words(text: str, title: str) -> str:
    """고른 상품 이름에 든 말을 뺀 나머지 — '이 김 왜 이렇게 비싸요?'의 '김'은 새로 찾을 식품이 아니다."""
    flat = re.sub(r"\s+", "", title)
    return " ".join(w for w in text.split() if re.sub(r"(?:은|는|이|가|을|를|도)?[?!.,]*$", "", w) not in flat)


def asks_why(text: str | None) -> bool:
    """'왜 이리 비싸요?' — 까닭을 물은 말. '너무 비싼데'(더 싼 것을 바라는 말)는 아니다."""
    t = " ".join((text or "").split())
    return len(t) <= 40 and bool(re.search(r"왜|이유|어째서", t) and re.search(_DEAR, t))


# ── 셈 ──────────────────────────────────────────────────────────────────────────────
def _won(v: float) -> str:
    return f"{int(round(v)):,}원"


def _size(card: dict) -> float | None:
    return card.get("weight_g") or card.get("volume_ml")


def _amount(card: dict) -> str | None:
    from app.services.chat import explain

    if card.get("weight_g"):
        return explain._wtext(card["weight_g"])
    return explain._vtext(card["volume_ml"]) if card.get("volume_ml") else None


def _per(card: dict) -> tuple[str, int] | None:
    if card.get("per100g"):
        return "100g", card["per100g"]
    return ("100ml", card["per100ml"]) if card.get("per100ml") else None


def _pack(card: dict) -> tuple[str, int] | None:
    """'5g×384' → ('5g', 384). 묶음으로 읽은 상품만."""
    m = re.fullmatch(r"(.+)×(\d+)", card.get("weight_formula") or card.get("volume_formula") or "")
    return (m[1], int(m[2])) if m and int(m[2]) > 1 else None


def _pay(card: dict) -> int:
    """100g당 값을 낸 것과 같은 금액 (배송비까지 확인된 상품만 합친 금액)."""
    return card["total"] if card.get("total") is not None else card.get("price") or 0


def _mark(card: dict) -> str:
    from app.services.chat.ref_intent import circled

    return circled(int(card["rank"])) if card.get("rank") else "다른 상품"


_SPEC = re.compile(
    r"[\s,]*(?<![\d.])\d[\d,.]*\s*(?:kg|g|ml|l|개입|개|봉지|봉|팩|매|입|캔|병|박스|세트|장|포|통)"
    r"(?:[\s,x×X*]*\d[\d,.]*\s*(?:kg|g|ml|l|개입|개|봉지|봉|팩|매|입|캔|병|박스|세트|장|포|통))*\s*$",
    re.I,
)


def short(title: str | None) -> str:
    """긴 상품명 줄이기 — 끝의 중량·개수는 남기고 이름 쪽을 줄인다. '20g, 10개'가 '20g, 1…'로 잘리면 1개로 보인다."""
    t = " ".join((title or "").split())
    if len(t) <= 26:
        return t
    m = _SPEC.search(t)
    name, spec = (t[: m.start()], t[m.start() :]) if m and m.start() and len(m[0]) <= 18 else (t, "")
    room = max(25 - len(spec), 12)
    if len(name) <= room + 4:  # 몇 글자 줄이자고 이름을 자르지 않는다
        return name + spec if spec else name
    cut = name[:room]
    if name[room] != " " and re.search(r"\d[^\s]*$", cut):  # 숫자 가운데서 자르지 않는다
        cut = re.sub(r"\S*\d\S*$", "", cut) or cut
    return cut.rstrip(" ,") + "…" + spec


def _short(card: dict) -> str:
    return short(card.get("title"))


def _name(card: dict) -> str:
    return f"{_mark(card)} {_short(card)}"


def _eun(word: str) -> str:
    c = ord((word or " ")[-1]) - 0xAC00
    return "은" if 0 <= c < 11172 and c % 28 else "는"


def _rivals(card: dict, cards: list[dict]) -> list[dict]:
    """같은 단위로 견줄 수 있는, 함께 보여 준 상품 — 냉동·업체 상품·찾은 것과 다른 상품은 섞지 않는다."""
    mine = _per(card)
    return [
        c
        for c in cards
        if mine
        and c.get("key") != card.get("key")
        and (p := _per(c))
        and p[0] == mine[0]
        and not any(c.get(k) for k in ("frozen", "partner", "more_as", "off_ask") if not card.get(k))
    ]


def _smaller(card: dict, cards: list[dict]) -> dict | None:
    """양도 적고 내는 돈도 적은 상품 가운데 가장 싼 것."""
    size = _size(card)
    got = [c for c in _rivals(card, cards) if size and _size(c) * MUCH <= size and 0 < _pay(c) < _pay(card)]
    return min(got, key=_pay, default=None)


def _ship(card: dict) -> str:
    st = card.get("shipping_status")
    if st == "confirmed" and card.get("total") is not None:
        return "배송비까지 더한 금액이에요."
    if st == "free_label" or card.get("free_shipping"):
        return "판매처에 무료배송 표시가 있어요."
    return "배송비는 확인되지 않아 빼고 셈했어요."


def _ship_all(cards: list[dict]) -> str:
    """여러 상품의 값을 함께 적을 때 — 뺀 것은 상품이 아니라 배송비다."""
    lines = {_ship(c) for c in cards}
    return lines.pop() if len(lines) == 1 else "배송비가 확인되지 않은 상품은 배송비를 빼고 셈한 값이에요."


def _split_line(card: dict) -> str:
    """'130,490원 = 5g짜리 384개(모두 1.92kg). 1개에 약 340원, 100g당 6,796원'."""
    pay, amount, pack, per = _pay(card), _amount(card), _pack(card), _per(card)
    if pack:
        head = (
            f"{_won(pay)}은 {pack[0]}짜리 **{pack[1]:,}개**, 모두 {amount}의 값이에요. 1개에 약 {_won(pay / pack[1])}"
        )
        return f"- **나눠 보면** — {head}" + (f", {per[0]}당 {_won(per[1])}이에요." if per else "이에요.")
    if amount and per:
        return f"- **나눠 보면** — {_won(pay)}에 {amount}, {per[0]}당 {_won(per[1])}이에요."
    unit = card.get("per_unit")
    if unit and (card.get("unit_count") or 0) > 1:
        return f"- **나눠 보면** — {_won(pay)}에 {card['unit_count']:,}개라 1개에 약 {_won(unit)}이에요. 1개의 중량은 적혀 있지 않아요."
    return (
        f"- **지금 값** — {_won(pay)}이에요. 상품명에 전체 양이 분명하지 않아 100g당 값은 셈하지 못했어요."
        if pay
        else "- **지금 값** — 확인하지 못했어요."
    )


def _versus(card: dict, other: dict) -> str:
    """'① …보다 100g당 878원(약 15%) 비싸요'."""
    unit, mine = _per(card)
    base = _per(other)[1]
    d = mine - base
    if abs(d) <= base * SAME:
        return f"{_name(other)} 쪽과 {unit}당 값이 거의 같아요 ({_won(base)})."
    return (
        f"{_name(other)}({_won(_pay(other))}, {_amount(other)}, {unit}당 {_won(base)})보다 {unit}당 "
        f"**{_won(abs(d))}(약 {max(1, round(abs(d) / base * 100))}%) {'비싸요' if d > 0 else '싸요'}.**"
    )


def _versus_lines(card: dict, cards: list[dict]) -> list[str]:
    rest = sorted(_rivals(card, cards), key=lambda c: _per(c)[1])
    if not rest:
        return []
    out = [f"- **견줘 보면** — {_versus(card, rest[0])}"]
    if len(rest) > 1 and _per(rest[-1])[1] > _per(card)[1] * (1 + SAME) and _per(rest[0])[1] < _per(card)[1]:
        out.append(f"- **반대로** — {_versus(card, rest[-1])}")
    return out


def _verdict(card: dict, cards: list[dict]) -> str:
    """총액과 단가를 나눈 한 문장."""
    per, rest = _per(card), _rivals(card, cards)
    if not per:
        priced = sorted(_pay(c) for c in cards if _pay(c))
        if len(priced) < 2:
            return "**비싼 편인지는 아직 말씀드리기 어려워요.** 상품명에 양이 분명하지 않아요."
        n = sum(p < _pay(card) for p in priced) + 1
        return (
            f"**비싼 편인지는 아직 말씀드리기 어려워요.** 상품가는 함께 보여 드린 {len(priced)}개 가운데 {n}번째로 낮지만, "
            "양이 분명하지 않아 같은 양으로 견줄 수 없어요."
        )
    if not rest:
        why = f"모두 {_amount(card)}의 값이에요." if _pack(card) else ""
        return f"**비싼 편인지는 아직 말씀드리기 어려워요.** 같은 양으로 견줄 상품이 함께 나온 것 중에 없어요. {why}".rstrip()
    low = min(rest, key=lambda c: _per(c)[1])
    gap = (per[1] - _per(low)[1]) / _per(low)[1]
    ref = _smaller(card, cards)
    big = ref is not None
    if big and gap <= SAME:
        return f"**한 번에 사는 양({_amount(card)})이 많아서 내는 돈이 커요.** 같은 양으로 견주면 비싼 편은 아니에요."
    if big:
        return f"**한 번에 사는 양({_amount(card)})이 많아서 내는 돈이 커요.** 그런데 같은 양으로 견줘도 " + (
            "조금 비싸요." if gap < 0.1 else "더 비싼 편이에요."
        )
    if gap <= SAME:
        return "**함께 보여 드린 상품과 같은 양으로 견주면 비싼 편은 아니에요.**"
    if _pay(card) < _pay(low):
        return (
            f"**같은 양으로 견주면 비싼 편이 맞아요.** 내는 돈은 {_mark(low)}보다 {_won(_pay(low) - _pay(card))} 적지만 "
            f"양이 더 적어요({_amount(card)})."
        )
    return "**같은 양으로 견주면 비싼 편이 맞아요.**"


def _unit_verdict(card: dict, cards: list[dict]) -> str:
    """'단가도 싼 거예요?' — 같은 양의 값부터 답한다."""
    per, rest = _per(card), _rivals(card, cards)
    if not per or not rest:
        return _verdict(card, cards)
    low = min(_per(c)[1] for c in rest)
    n = len(rest) + 1
    if per[1] <= low:
        return f"**{per[0]}당 값은 양을 견줄 수 있는 {n}개 중에 가장 싸요.**"
    if per[1] <= low * (1 + SAME):
        return f"**{per[0]}당 값은 가장 싼 것과 거의 같아요.**"
    return f"**{per[0]}당 값은 가장 싼 편이 아니에요.** 양을 견줄 수 있는 {n}개 중에 더 싼 것이 있어요."


UNKNOWN = "값이 이렇게 정해진 까닭(원가, 품질, 할인)은 저희가 받는 자료에 없어요."


def _small_cost(card: dict, small: dict) -> str:
    """작은 묶음은 내는 돈이 적어도 같은 양의 값은 더 비쌀 수 있다 — 권하면서 그 말을 빼지 않는다."""
    (unit, mine), (_, less) = _per(card), _per(small)
    if less - mine <= mine * SAME:
        return "부담이 적어요."
    return f"내는 돈은 적어요. 다만 {unit}당으로는 {_won(less)}이라 고르신 상품보다 {_won(less - mine)} 더 비싸요."


def _next(card: dict, cards: list[dict]) -> str:
    small = _smaller(card, cards)
    if small:
        chose = "양이 가장 많은 상품으로 골라 드린 거라, " if card.get("role") == "ample" else ""
        return (
            f"{chose}조금씩 드실 거면 **{_name(small)}**({_amount(small)}, {_won(_pay(small))})처럼 작은 묶음이 {_small_cost(card, small)} "
            "쓰실 금액을 말씀해 주시면 그 안에서 다시 골라 드릴게요."
        )
    return "쓰실 금액이나 필요한 양을 말씀해 주시면 그 안에서 다시 골라 드릴게요."


# ── 답 ──────────────────────────────────────────────────────────────────────────────
def answer(kind: str, card: dict, cards: list[dict]) -> list[str]:
    title = f"**{card.get('title') or ''}** 말씀이시죠."
    split, versus = _split_line(card), _versus_lines(card, cards)
    facts = "\n".join([split, *versus]) + f"\n\n{_ship(card)}"
    if not _pay(card):
        return [
            f"{title} 지금 값을 확인하지 못해 비싼 편인지 말씀드리기 어려워요. 판매처 화면의 값과 양을 알려 주시면 견줘 드릴게요."
        ]
    if kind == "cost":
        return [
            f"{title} **원가나 판매처가 남기는 돈은 저희가 알 수 없어요.** 대신 지금 값을 나눠 보면 이래요.",
            facts,
        ]
    if kind == "past":
        return [
            f"{title} **전보다 올랐는지 내렸는지는 확인하지 못해요.** 지난 가격 기록이 없어요. 지금 값으로는 이래요.",
            facts,
        ]
    if kind == "cause":
        return [
            f"{title} **그래서 비싼 건지는 확인하지 못했어요.** 맛과 품질은 저희가 받는 자료에 없어요. 값과 양으로 말씀드릴 수 있는 건 이래요.",
            facts,
            _next(card, cards),
        ]
    if kind == "piece":
        pack, pay = _pack(card), _pay(card)
        n = pack[1] if pack else card.get("unit_count") or 0
        each = pay / pack[1] if pack else card.get("per_unit")
        if n > 1 and each:
            return [
                f"{title} **한 개 값이 아니라 {n:,}개를 모두 합친 값이에요.** 1개에 약 {_won(each)}이에요.",
                facts,
                _next(card, cards),
            ]
        return [
            f"{title} {_won(pay)}은 이 상품 하나를 주문할 때의 상품가예요. 몇 개가 들어 있는지는 상품명으로 확인되지 않아요.",
            facts,
        ]
    if kind == "cheaper":
        return [
            f"{title} {_cheaper(card, cards)}",
            "새로 찾지 않고 함께 보여 드린 상품에서만 봤어요. 쓰실 금액을 말씀해 주시면 그 안에서 다시 골라 드릴게요.",
        ]
    if kind == "many":
        small, amount, pack = _smaller(card, cards), _amount(card), _pack(card)
        have = f"{pack[0]}짜리 {pack[1]:,}개, 모두 {amount}" if pack else amount
        head = f"{title} " + (f"양은 **{have}**이에요. " if have else "상품명에 전체 양이 분명하지 않아요. ")
        if small:
            return [
                head
                + f"함께 보여 드린 것 중에는 **{_name(small)}**({_amount(small)}, {_won(_pay(small))}) 쪽이 양이 적어요.",
                _small_line(card, small),
            ]
        return [
            head + "함께 보여 드린 상품 중에는 양이 더 적으면서 내는 돈도 적다고 확인되는 것이 없어요.",
            "원하시는 양(예: 300g)을 말씀해 주시면 그 크기로 다시 찾아 드릴게요.",
        ]
    if kind == "diff":
        rest = _rivals(card, cards)
        other = min(rest, key=lambda c: c.get("rank") or 99) if rest else None
        if other is None:
            return [f"{title} 같은 양으로 견줄 상품이 함께 나온 것 중에 없어요.", facts]
        form = lambda c: f"{p[0]}짜리 {p[1]:,}개" if (p := _pack(c)) else _amount(c)  # noqa: E731
        return [
            f"{title} {_name(other)}{_eun(_short(other))} **값, 양, 포장 단위**가 이렇게 달라요.",
            f"- **내는 돈** — {_won(_pay(card))} / {_mark(other)} {_won(_pay(other))}\n"
            f"- **양** — {form(card)}({_amount(card)}) / {_mark(other)} {form(other)}({_amount(other)})\n"
            f"- **{_per(card)[0]}당** — {_won(_per(card)[1])} / {_mark(other)} {_won(_per(other)[1])}\n\n{_ship(card)}",
            "맛과 원재료의 차이는 저희가 받는 자료에 없어 말씀드리지 못해요. 다른 상품과 견주시려면 번호로 말씀해 주세요.",
        ]
    if kind == "unit":
        return [f"{title} {_unit_verdict(card, cards)}", facts, _next(card, cards)]
    if kind == "tell":
        title = f"네, 새로 찾지 않고 이 상품만 설명해 드릴게요. {title}"
    return [f"{title} {_verdict(card, cards)}", facts, f"{UNKNOWN} {_next(card, cards)}"]


def _small_line(card: dict, small: dict) -> str:
    """작은 묶음은 보통 같은 양의 값이 더 비싸다 — 그것까지 말해 준다."""
    (unit, mine), (_, less) = _per(card), _per(small)
    d = less - mine
    how = "거의 같아요" if abs(d) <= mine * SAME else f"{_won(abs(d))} {'비싸요' if d > 0 else '싸요'}"
    return f"{unit}당으로는 {_won(less)}이라, 고르신 상품({_won(mine)})보다 {how}. {_ship(small)}".replace(
        "보다 거의", "과 거의"
    )


def _cheaper(card: dict, cards: list[dict]) -> str:
    rest = _rivals(card, cards)
    pays = [c for c in cards if c.get("key") != card.get("key") and 0 < _pay(c) < _pay(card)]
    unit = min((c for c in rest if _per(c)[1] < _per(card)[1] * (1 - SAME)), key=lambda c: _per(c)[1], default=None)
    pay = min(pays, key=_pay, default=None)
    if not unit and not pay:
        return "함께 보여 드린 상품 중에는 **이보다 싼 것이 없어요.**"
    lines = ["네, 더 싼 상품이 있어요.\n"]
    if unit:
        lines.append(
            f"- **같은 양으로 견줘 가장 싼 것** — {_name(unit)}, {_per(unit)[0]}당 {_won(_per(unit)[1])} ({_won(_pay(unit))}, {_amount(unit)})"
        )
    if pay and (not unit or pay.get("key") != unit.get("key")):
        lines.append(
            f"- **내는 돈이 가장 적은 것** — {_name(pay)}, {_won(_pay(pay))}"
            + (f" ({_amount(pay)})" if _amount(pay) else " (양은 상품명에 없어 실제로 더 싼지는 몰라요)")
        )
    return "\n".join(lines)


def why_picked(card: dict) -> list[str]:
    """'왜 이걸 추천했어요?' — 고른 상품 하나의 까닭만. 쓸 양을 모르고 고른 것은 그렇다고 밝힌다."""
    title = f"**{card.get('title') or ''}** 말씀이시죠."
    why = [w.get("text") for w in card.get("why") or [] if w.get("text")]
    if not card.get("role"):
        return [f"{title} 먼저 골라 드린 상품은 아니고, 함께 찾은 다른 후보예요." + (f"\n\n- {why[0]}" if why else "")]
    out = [f"{title} 이런 까닭으로 골랐어요.\n\n" + "\n".join(f"- {w}" for w in why)]
    if card.get("role") == "ample":
        out.append("얼마나 드실지 모르고 양이 많은 쪽을 하나 넣은 거예요. 조금만 필요하시면 맞지 않는 상품이에요.")
    return out


def which(cards: list[dict]) -> list[str]:
    """상품을 고르지 않고 '왜 이리 비싸요?' — 값을 나눠 보여 주고 어느 상품인지 하나만 묻는다."""
    rows, shown = [], [c for c in cards if c.get("role")][:4] or cards[:3]
    for c in shown:
        per = _per(c)
        rows.append(
            f"- **{_name(c)}** — {_won(_pay(c))}"
            + (f", {_amount(c)}, {per[0]}당 {_won(per[1])}" if per else ", 양은 상품명으로 확인되지 않아요")
        )
    return [
        "**어느 상품이 비싸게 느껴지셨어요?** 번호로 말씀해 주시면 까닭을 나눠서 말씀드릴게요. 내는 돈이 커도 양이 많아서일 수 있어, 양과 함께 적어 드려요.",
        "\n".join(rows) + f"\n\n{_ship_all(shown)}",
    ]


_ONLY_NUMBER = re.compile(
    r"\s*(?:[①-⑳]|\d{1,2}\s*번(?:\s*째)?|(?:첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번\s*째)\s*(?:거|것|상품|제품)?\s*(?:이요|이에요|예요|요|이야|야)?[\s.!?~]*"
)


_RATE_ASK = re.compile(
    r"단가(?!요?[\s?!.~]*$)|가성비\S{0,2}\s*(?:어때|어떤|괜찮)|(?:양|용량)\S{0,2}\s*(?:에\s*)?(?:비해|비하면|대비|치고)|100\s*(?:g|ml)\s*당"
)
_NOT_RATE = re.compile(
    r"추천|찾아|골라|보여|비교|견줘|순으로|낮은\s*순|싼\s*순|검색|기준|무조건|항상|좋(?:아|은|나|을)|뜻|의미|중요|믿"
)  # '100g당 싼 게 무조건 좋아?'는 방법을 묻는 말


def asks_rate(text: str | None) -> bool:
    """'단가도 싼 거예요?' — 보던 상품들의 같은 양 값을 물은 말. 찾거나 다시 놓아 달라는 말은 아니다."""
    t = " ".join((text or "").split())
    return len(t) <= 40 and bool(_RATE_ASK.search(t)) and not _NOT_RATE.search(t)


def rates(cards: list[dict]) -> list[str]:
    """상품을 고르지 않고 단가를 물었을 때 — 같은 양의 값이 싼 순서와, 셈하지 못한 상품 수."""
    units = [p[0] for c in cards if (p := _per(c))]
    unit = max(set(units), key=units.count) if units else None
    # 냉동·업체 상품은 추천 목록에서도 따로 견준다
    got = [
        c
        for c in cards
        if (p := _per(c)) and p[0] == unit and not any(c.get(k) for k in ("frozen", "partner", "off_ask"))
    ]
    got = sorted(got, key=lambda c: _per(c)[1])
    if not got:
        return [
            "**어느 것이 단가가 싼지는 아직 말씀드리기 어려워요.** 보여 드린 상품은 상품명에 양이 분명하지 않아 같은 양으로 견줄 수 없어요.",
            "판매처 화면에 적힌 양을 알려 주시면 셈해 드릴게요.",
        ]
    low = got[0]
    if len(got) == 1:
        head = f"양이 확인되는 상품은 **{_name(low)}** 하나라 싼 편인지 견줄 수 없어요. {unit}당 {_won(_per(low)[1])}이에요."
    else:
        least = min((c for c in cards if _pay(c)), key=_pay)
        head = f"**{unit}당 값은 {_name(low)} 쪽이 {_won(_per(low)[1])}으로 가장 싸요.**"
        if least.get("key") != low.get("key"):
            head += f" 내는 돈이 가장 적은 것은 {_name(least)}({_won(_pay(least))})이라 서로 달라요."
    rows = "\n".join(f"- {_name(c)} — {unit}당 {_won(_per(c)[1])} ({_won(_pay(c))}, {_amount(c)})" for c in got[:4])
    rest = len(cards) - len(got)
    note = f"나머지 {rest}개는 양이 분명하지 않거나 같은 기준으로 견주기 어려워 뺐어요. " if rest else ""
    return [head, f"{rows}\n\n{note}{_ship_all(got[:4])}"]


def list_say(text: str | None) -> bool:
    """상품을 골라 둔 채 '3만원 이하로'·'가격 낮은 순으로' — 그 상품이 아니라 보던 목록에 하는 말."""
    from app.services.chat.budget import parse_budget

    t = " ".join((text or "").split())
    if re.search(r"(?:낮은|싼|높은|적은|많은)\s*순(?:으로|서)?", t):
        return True
    b = parse_budget(t)
    return bool(b and b.get("max") and re.search(r"이하|이내|안으로|안에서|까지|미만", t) and read(t) is None)


def unpicked(text: str, cards: list[dict], asked: bool = False) -> dict | None:
    """상품을 누르지 않고 물은 말 — 번호가 있으면 그 상품, 없으면 어느 것인지 묻는다. 다른 식품을 물었으면 None.
    asked: 바로 앞에서 어느 상품인지 물었다 → '7번'만 말해도 그 답이다."""
    from app.services.chat import ref_intent, talk_more

    rate = asks_rate(text)
    if not asks_why(text) and not rate and not (asked and _ONLY_NUMBER.fullmatch(text or "")):
        return None
    if talk_more._food(new_words(text, " ".join(c.get("title") or "" for c in cards))):
        return None
    n = ref_intent.number(text)
    if n is None:
        if rate:
            return {"kind": "say", "op": "about", "md": rates(cards), "chips": list(CHIPS)}
        if len(cards) > 1:
            return {"kind": "say", "op": "price_which", "md": which(cards), "chips": list(CHIPS)}
        md = answer("why", cards[0], cards)
    else:
        card = next((c for c in cards if c.get("rank") == n), None)
        if card is None:
            return None
        md = answer("unit" if rate else "why", card, cards)
    return {"kind": "say", "op": "about", "md": md, "chips": list(CHIPS)}
