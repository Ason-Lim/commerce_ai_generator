"""상품을 보여 준 뒤의 망설임 → 다음 선택 (2026-12-18, 사용자 의견 문서 4개에서 우리 시스템에 맞는 것만).

공통 로직 — 고객의 망설임을 아래 일곱 가지로 나누고, **이미 보여 준 후보 안에서** 비교 기준만 바꾼다 (새로 검색하지 않음):

    sweet    '너무 달지 않아?'          맛은 확인할 수 없다 → 상품명의 저당·무가당 표기만 짚고 원재료·당류 확인 안내
    pricey   '너무 비싼데'              결제 금액(배송비 포함) 낮은 순 + 예산을 물음
    trial    '맛만 테스트해 볼래'        100g당 가격보다 실제 결제 금액이 작은 구성 먼저
    bulk     '다량 구매 가능해?'·'괜찮으면 많이 살게'   100g당 가격 기준 + 대용량 찾기 칩, 수량 할인·재고는 판매처 확인
    discount '할인되는 건 뭐야?'         쿠폰·할인 자료는 받지 않는다고 밝히고 표시 가격 낮은 순
    when     '언제 와?'                 도착일은 주소·주문 시각마다 달라 확인 못 함 → 로켓배송 표시만 짚음
    urgent   '당장 필요해'·'가장 빨리'   로켓배송 표시 상품만 남김 (도착 보장은 하지 않음)
    where    '어디서 사?'               상품 카드의 판매처 버튼 안내

받아들이지 않은 의견: 판매량·재구매율·리뷰 비율·할인율·'오늘 도착' 같은 숫자와 약속(근거 자료가 없다),
'오늘 마감'처럼 놓칠까 봐 서두르게 하는 말, 단맛을 낮췄다는 단정.
"""

from __future__ import annotations

import re

_RULES: list[tuple[str, re.Pattern]] = [
    # 2026-12-18 사용자 결정: '유기농 맞아?'·'인증 확인돼?' — 상품명 표기만 짚고 인증 번호는 판매처에서 확인
    (
        "label",
        re.compile(
            r"(?:유기농|무농약|저농약|친환경|국산|국내산|HACCP|해썹|동물복지|무항생제|GAP)\S*\s*(?:맞아|맞나요|맞지|맞죠|인가요|이야|확실해|진짜야)"
            r"|인증\S*\s*(?:확인|받은|있어|있나|맞아|된|돼)|(?:유기농|무농약)\s*인증"
        ),
    ),
    (
        "urgent",
        re.compile(
            r"당장|급해|급하게|너무\s*늦|빨리\s*(?:받|와|오|필요)|가장\s*빨리|제일\s*빨리|오늘\s*(?:받|와|오|도착)|내일\s*(?:받|와|오|도착|먹)"
        ),
    ),
    (
        "when",
        re.compile(
            r"언제\s*(?:와|와요|오|도착|받|배송)|도착(?:일|은|이)?\s*(?:언제|며칠)|배송\s*(?:얼마나|며칠|기간|언제)|며칠\s*걸려"
        ),
    ),
    ("trial", re.compile(r"맛만|맛보기|맛\s*보고|테스트|시험\s*삼아|처음이라|조금만\s*(?:사|살)|한\s*번\s*먹어\s*보")),
    ("bulk", re.compile(r"다량|대량|많이\s*(?:살|사|살게|사도)|박스\s*(?:로|째)|쟁여|한꺼번에\s*많이")),
    ("discount", re.compile(r"할인|쿠폰|세일|특가|싸게\s*(?:파는|사는)")),
    ("pricey", re.compile(r"(?:너무\s*|좀\s*|생각보다\s*)?비(?:싸|싼)|부담(?:돼|되네|스러)|가격이\s*(?:세|좀)")),
    ("sweet", re.compile(r"(?:너무\s*)?(?:달지|달아|단가|달까|달진)\s*(?:않아|않을까|않나)?|당이\s*많")),
    # 2026-12-18: '어떤 맛이 제일 맛있어?' — 맛은 판단하지 않고 상품명의 맛 이름만 보여 준다
    (
        "taste",
        re.compile(r"(?:어떤|무슨)\s*맛|맛(?:이|은)?\s*(?:어때|좋아|괜찮아)|(?:제일|가장|뭐가)\s*(?:더\s*)?맛있"),
    ),
    ("where", re.compile(r"어디서\s*(?:사|살|팔|구매)|어디서\s*파|구매\s*링크|사는\s*곳|살\s*수\s*있는\s*곳")),
]
_FOOD_REQ = re.compile(r"추천|찾아|레시피|만드|만들")


def read(text: str) -> str | None:
    """보여 준 상품에 대한 망설임이면 그 종류. 상품을 새로 찾는 말이면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or _FOOD_REQ.search(t):
        return None
    return next((k for k, rx in _RULES if rx.search(t)), None)


def _name(c: dict) -> str:
    t = re.sub(r"\s+", " ", c.get("title") or "").strip()
    return t if len(t) <= 26 else t[:25] + "…"


def _pay(c: dict) -> int | None:
    p = c.get("total") or c.get("price")
    return int(p) if p else None


def _list(cards: list[dict], n: int = 3) -> str:
    return ", ".join(f"**{_name(c)}**" for c in cards[:n])


_LOW_SUGAR = re.compile(r"저당|무가당|무설탕|설탕\s*무첨가|당\s*\d+(?:\.\d+)?\s*g|제로|슈가\s*프리|슈가프리", re.I)


def lead(kind: str, cards: list[dict], query: str) -> str:
    """비교 기준을 바꾼 이유 한두 문장 (목록 위에 붙음)."""
    if kind == "pricey":
        return (
            "부담되시죠. **배송비까지 낸 결제 금액**이 낮은 순으로 다시 놓았어요. "
            "처음 사실 때 쓸 총예산을 말씀해 주시면(예: 1만 원 이하) 그 안에서만 골라 드려요."
        )
    if kind == "trial":
        return (
            "맛만 보실 거라 **100g당 가격보다 실제로 내는 금액**이 작은 구성부터 놓았어요. "
            "큰 구성은 단가가 낮아도 처음엔 남을 수 있어요. 드셔 보고 괜찮으면 그때 대용량으로 견줘 드릴게요."
        )
    if kind == "discount":
        return (
            "쿠폰·할인·회원 혜택은 저희가 받는 상품 정보에 없어서 어떤 게 할인 중인지는 알려 드리지 못해요. "
            "대신 **지금 표시된 가격이 낮은 순**으로 놓았어요. 쿠폰을 적용한 최종 금액은 판매처에서 확인해 주세요."
        )
    if kind == "urgent":
        return (
            "급하시군요. 도착 날짜는 주소와 주문 시각에 따라 달라서 제가 약속드릴 수는 없어요. "
            "**로켓배송 표시**가 있는 상품만 남겼어요 — 판매처에서 주소 기준 도착 예정일을 꼭 확인해 주세요. "
            "오늘 바로 필요하시면 가까운 마트에서 사시는 게 더 확실할 수 있어요."
        )
    return ""


def answer(kind: str, cards: list[dict], query: str, asked: str = "") -> tuple[str, list[str]]:
    """목록을 다시 놓지 않는 답 (sweet·when·bulk·where)."""
    q = query or "이 식품"
    if kind == "sweet":
        low = [c for c in cards if _LOW_SUGAR.search(c.get("title") or "")]
        md = "단맛은 상품마다, 곁들여 먹는 것에 따라 달라서 제가 확인해 드리지 못해요. 상품 상세의 **원재료와 당류 표시**를 봐 주세요."
        if low:
            md += f"\n\n상품명에 저당·무가당 같은 표기가 있는 후보: {_list(low)}"
        else:
            md += "\n\n지금 후보에는 상품명에 저당·무가당 표기가 있는 상품이 없어요."
        return md, ([f"저당 {q} 추천해 줘"] if q else [])
    if kind == "when":
        rocket = [c for c in cards if c.get("rocket")]
        md = "도착일은 주소와 주문 시각에 따라 달라서 제가 확인하지 못해요. 상품 카드의 판매처 버튼을 눌러 **주소 기준 도착 예정일**을 확인해 주세요."
        md += (
            f"\n\n지금 후보 중 로켓배송 표시가 있는 상품: {_list(rocket)}"
            if rocket
            else "\n\n지금 후보에는 로켓배송 표시가 있는 상품이 없어요."
        )
        return md, (["로켓배송만 보여줘"] if rocket else [])
    if kind == "bulk":
        priced = sorted((c for c in cards if c.get("per100g")), key=lambda c: c["per100g"])
        md = "많이 사실 때는 **100g당 가격**이 더 중요해요. "
        if priced:
            c = priced[0]
            md += f"지금 후보 중 100g당 가장 싼 건 **{_name(c)}**(100g당 약 {int(c['per100g']):,}원)이에요. "
        md += (
            "수량 할인·재고·한 번에 살 수 있는 개수는 판매처마다 달라서 판매처에서 확인해 주세요. "
            "처음이라면 작은 구성으로 맛을 보고 늘리셔도 돼요."
        )
        return md, [f"대용량 {q} 추천해 줘", "맛만 볼래"]
    if kind == "taste":
        from app.services.chat import brand_compare

        flavors = brand_compare._found(cards, brand_compare.FLAVORS, 8)
        md = (
            "어떤 게 더 맛있는지는 저희가 확인할 수 있는 자료(시식·리뷰)가 없어서 말씀드리지 못해요. "
            + (
                f"지금 후보의 상품명에 보이는 맛은 **{', '.join(flavors)}**이에요. "
                if flavors
                else "지금 후보의 상품명에는 맛 이름이 없어요. "
            )
            + "처음이시면 작은 구성으로 맛을 보고 고르세요."
        )
        return md, ["맛만 볼래"]
    if kind == "label":
        return label_answer(cards, query, asked)
    # where
    md = (
        "상품 카드의 **판매처에서 보기** 버튼을 누르면 그 상품 페이지로 가요. 가격·배송·옵션은 판매처 화면이 최종이에요. "
        "하나만 고르기 어려우시면 '하나만 골라줘'라고 말씀해 주세요."
    )
    return md, ["하나만 골라줘"]


SORT_KINDS = {"pricey", "trial", "discount"}


def label_answer(cards: list[dict], query: str, asked: str) -> tuple[str, list[str]]:
    """'유기농 맞아?' — 상품명 표기만 짚는다. 인증서·원산지는 확인한 것이 아니다."""
    from app.services.chat import followup as fu

    names = (
        fu.labels_in(asked) or fu.labels_in(query) or [n for n in fu.LABELS if fu.include_view(cards, fu.LABELS[n])][:2]
    )
    if not names:
        return (
            "지금 후보의 상품명에는 유기농·무농약·HACCP 같은 인증 표기가 없어요. 인증 여부는 판매처 상세의 "
            "**인증 번호·인증 마크**로 확인해 주세요. 저희는 인증 기관 자료를 따로 확인하지 않아요."
        ), []
    lines = []
    for n in names:
        has = fu.include_view(cards, fu.LABELS[n])
        lines.append(
            f"- 상품명에 **{n}** 표기가 있는 후보: {_list(has)}"
            if has
            else f"- 상품명에 **{n}** 표기가 있는 후보는 없어요."
        )
    md = (
        "상품명 표기로만 볼 수 있어요. 인증서까지 확인한 것은 아니에요.\n\n"
        + "\n".join(lines)
        + "\n\n판매처 상세에서 **인증 번호**(예: 친환경·유기농 인증 번호, HACCP 지정 번호)를 꼭 확인해 주세요."
    )
    chips = [f"{n}만 보여줘" for n in names if fu.include_view(cards, fu.LABELS[n]) and n != "국산"][:2]
    return md, chips
