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
    (
        "undo",
        re.compile(
            r"(?:방금|아까)\s*(?:변경|바꾼\s*(?:거|것|예산)?)\S*\s*(?:취소|되돌려|무르|없던\s*걸로)|되돌려\s*줘|원래\s*예산(?:으로)?"
            # 2026-12-19 시험 PDF 8: '아니, 방금 건 취소.'를 '취소'로 찾았다
            r"|(?:방금|아까)\s*(?:건|거|것|그거|말한\s*(?:거|것))\s*(?:은|는)?\s*(?:취소|없던\s*걸로|무를게|무르자)"
        ),
    ),
    ("budget_change", re.compile(r"예산\S*\s*(?:\S+\s*){0,3}(?:올릴|내릴|바꿀|바꿔|늘릴|줄일|으로\s*할|올려도|늘려도|올려|늘려|내려|줄여)")),
    (
        "big_ok",
        re.compile(r"양(?:은|이)?\s*(?:좀\s*|조금\s*|약간\s*)?(?:많아도|넉넉해도|커도)\s*(?:괜찮|돼|상관)|대용량도\s*(?:괜찮|돼|상관)"),
    ),
    ("none_ok", re.compile(r"맞는\s*(?:게|것|거|상품)(?:이)?\s*없으면")),
    ("pay_sort", re.compile(r"결제\S*\s*금액\S*\s*(?:이\s*)?(?:낮은|싼|적은)\s*(?:순|것부터|거부터)")),
    # 2026-12-18 사용자 시험 대화 10세트 — 보여 준 목록에 이어진 말
    ("late_item", re.compile(r"(?:모레|글피|다음\s*주|늦게)\s*(?:온대|온다|와요|와|도착)\S*.*(?:바꿔|다른|빼)")),
    (
        "unconfirmed",
        re.compile(r"도착\S*\s*(?:날짜|일)?\S*\s*(?:가\s*)?(?:확인\s*(?:안|못)\s*(?:되|돼|하)|모르는|미확인)\S*"),
    ),
    ("gift_wrap", re.compile(r"선물\s*포장|포장(?:은|이)?\s*(?:필요|해\s*줘|있어야|돼야|되는\s*(?:거|걸))")),
    (
        "nosweet",
        re.compile(
            r"단\s*(?:거|건|것|게)\s*싫|단맛이?\s*(?:강한|센|많은)\s*(?:건|거|것)?\s*싫|달지\s*않은\s*(?:걸로|거로|거|것)|덜\s*단\s*(?:걸로|거)"
        ),
    ),
    ("budget_ship", re.compile(r"배송비\s*(?:까지\s*)?(?:포함|합쳐|더해)")),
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
            r"언제\s*(?:와|와요|오|도착|받|배송)|도착(?:일|은|이)?\s*(?:언제|며칠)|배송\s*(?:얼마나|며칠|기간|언제)|며칠\s*걸려|"
            r"(?:배송|도착)\s*(?:날짜|예정일?)\S*\s*(?:도\s*)?(?:확인|알고)"
        ),
    ),
    ("solo", re.compile(r"혼자\s*먹기\s*좋은\s*(?:작은\s*)?(?:구성|양)(?:부터|으로)|1인분\s*(?:구성|양)(?:부터|으로)")),
    (
        "trial",
        re.compile(
            r"(?<![가-힣])맛만|맛보기|맛\s*보고|테스트|시험\s*삼아|처음이라|조금만\s*(?:사|살|먹)|한\s*번\s*먹어\s*보|"
            r"(?:더\s*)?작은\s*(?:옵션|구성|용량)|소포장|양이\s*많지\s*않|처음\s*(?:먹어\s*보는|맛보는)"
        ),
    ),
    ("bulk", re.compile(r"다량|대량|많이\s*(?:살|사|살게|사도)|박스\s*(?:로|째)|쟁여|한꺼번에\s*많이")),
    ("discount", re.compile(r"할인|쿠폰|세일|특가|싸게\s*(?:파는|사는)")),
    ("pricey", re.compile(r"(?:너무\s*|좀\s*|생각보다\s*)?비(?:싸|싼)|부담(?:돼|되네|스러)|가격이\s*(?:세|좀)")),
    # 2026-12-24: '단가도 싼 거예요?'의 단가(100g당 값)를 단맛으로 읽었다 — '이거 단가요?'처럼 말이 거기서 끝날 때만 단맛이다
    ("sweet", re.compile(r"(?:너무\s*)?(?:달지|달아|단가(?=요?[\s?!.~]*$)|달까|달진)\s*(?:않아|않을까|않나)?|당이\s*많")),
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
    for k, rx in _RULES:
        if not rx.search(t):
            continue
        if k == "urgent" and re.search(r"급하(?:진|지는|지)\s*않|안\s*급해|천천히", t):
            continue  # '사실 내일 받아도 괜찮아. 급하진 않아.' — 급하지 않다는 말 (2026-12-18 그록 시나리오 D)
        if k == "budget_ship":
            from app.services.chat.budget import parse_budget

            if not ((b := parse_budget(t)) and b.get("max")):
                continue  # '배송비 포함이야?'는 카드 질문 — 금액을 말할 때만 예산
        return k
    return None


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
    if kind == "pay_sort":
        unknown = sum(1 for c in cards if c.get("shipping_fee") is None and not c.get("free_shipping"))
        return "**가격이 낮은 순**으로 놓았어요. 실제 결제 금액은 배송비·쿠폰까지 더해야 하는데" + (
            f" 배송비를 모르는 상품이 {unknown}개라 그 상품은 상품가로 놓았어요 — 판매처 결제 화면에서 최종 금액을 확인해 주세요."
            if unknown
            else " 쿠폰은 저희가 모르니 판매처 결제 화면에서 최종 금액을 확인해 주세요."
        )
    if kind == "nosweet":
        low = [c for c in cards if _LOW_SUGAR.search(c.get("title") or "")]
        return (
            "너무 단 건 피하고 조금만 맛보실 거라 **실제로 내는 금액이 작은 구성**부터 놓았어요. "
            "단맛은 상품명만으로 가를 수 없어서 단 상품을 빼지는 못했어요"
            + (
                f" — 상품명에 저당·무가당 표기가 있는 후보: {_list(low)}."
                if low
                else " — 지금 후보에는 저당·무가당 표기가 없어요."
            )
            + " 원재료와 당류 표시는 판매처에서 확인해 주세요."
        )
    if kind == "pricey":
        return (
            "부담되시죠. **배송비까지 낸 결제 금액**이 낮은 순으로 다시 놓았어요. "
            "처음 사실 때 쓸 총예산을 말씀해 주시면(예: 1만 원 이하) 그 안에서만 골라 드려요."
        )
    if kind == "solo":
        return (
            "혼자 드실 거라 **한 번에 내는 금액이 작은 구성**부터 놓았어요. 큰 구성은 100g당 가격이 낮아도 다 먹기 전에 "
            "남을 수 있어요. 드실 양(예: 500g)을 말씀해 주시면 그 크기로 다시 찾아 드려요."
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
    if kind == "big_ok":
        return (
            "알겠어요. 양이 많아도 괜찮으시면 **100g당 가격**이 낮은 큰 구성도 함께 견줄게요. "
            "보관할 자리와 먹는 속도도 한번 생각해 보세요."
        ), [f"대용량 {q} 추천해 줘", "100g당 가격 낮은 순으로"]
    if kind == "unconfirmed":
        rocket = [c for c in cards if c.get("rocket")]
        md = (
            "저희가 받는 상품 정보에는 **도착 날짜가 없어서**, 보여 드린 후보는 모두 '도착일 미확인'이에요 — 확인된 후보와 나눌 수가 없어요. "
            + (
                f"배송 방식 표시만 보면 로켓배송 표시가 있는 건 {_list(rocket)}이에요 (도착일 확정은 아니에요). "
                if rocket
                else ""
            )
            + "판매처 상품 페이지에서 주소 기준 도착 예정일을 확인해 주세요."
        )
        return md, (["로켓배송만 보여줘"] if rocket else [])
    if kind == "late_item":
        md = (
            "그 상품은 기한에 맞지 않는군요. 어느 상품인지 **번호**로 알려 주시면(예: '2번 빼고') 빼고 다시 놓아 드릴게요. "
            "다른 후보도 도착일은 저희가 확인하지 못하니, 판매처에서 주소 기준 도착 예정일을 꼭 확인해 주세요."
        )
        return md, (["로켓배송만 보여줘"] if any(c.get("rocket") for c in cards) else [])
    if kind == "gift_wrap":
        md = "지금 후보의 상품명에는 선물·포장 표기가 있는 상품이 없어요. 포장 여부는 판매처 상세 사진과 옵션에서 확인해 주세요."
        return md, [f"{q} 선물세트 추천해 줘"]
    if kind == "budget_ship":
        md = (
            "배송비까지 합친 총액으로 보려면 배송비를 알아야 하는데, 지금 후보는 배송비가 확인되지 않은 상품이 있어요. "
            "예산 금액(예: '1만 원 이하')을 말씀해 주시면 상품가로 거르고, 배송비를 모르는 상품은 따로 표시해 드려요."
        )
        return md, ["1만 원 이하"]
    if kind == "label":
        return label_answer(cards, query, asked)
    # where
    md = (
        "상품 카드의 **판매처에서 보기** 버튼을 누르면 그 상품 페이지로 가요. 가격·배송·옵션은 판매처 화면이 최종이에요. "
        "하나만 고르기 어려우시면 '하나만 골라줘'라고 말씀해 주세요."
    )
    return md, ["하나만 골라줘"]


SORT_KINDS = {"pricey", "trial", "discount", "solo", "nosweet", "pay_sort"}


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
    head = "상품명 표기로만 볼 수 있어요. 인증서까지 확인한 것은 아니에요."
    if "HACCP" in names:  # 2026-12-23: 인증원 기록 (같은 제품으로 확인된 상품만)
        from app.services.commerce import haccp

        if got := haccp.for_cards(cards):
            head = "인증원 기록에서 찾은 상품과 상품명 표기를 나눠서 말씀드릴게요."
            lines += [
                f"- **{c.get('title')}** — 한국식품안전관리인증원 기록에 **HACCP 인증번호 {r['no']}**"
                + (f"({r['company']})" if r["company"] else "")
                + "로 올라 있어요."
                for c, r in got
            ]
            lines.append("- 나머지 상품은 인증 기록을 확인하지 못했어요. 인증이 없다는 뜻은 아니에요.")
    md = (
        head
        + "\n\n"
        + "\n".join(lines)
        + "\n\n판매처 상세에서 **인증 번호**(예: 친환경·유기농 인증 번호, HACCP 지정 번호)를 꼭 확인해 주세요."
    )
    chips = [f"{n}만 보여줘" for n in names if fu.include_view(cards, fu.LABELS[n]) and n != "국산"][:2]
    return md, chips
