"""'고구마 된장국'을 찾으면 고구마가 든 된장국만 — 요리 이름의 주재료로 상품명을 확인한다 (2026-12-28 사용자 PDF).

무엇이 잘못됐나: '고구마 된장국이 있어요?'에 시래기 된장국을 '조건에 맞는 후보'로 보여 줬다. 검색어와 상품명이 뒷말(된장국)만
같아도 관련 상품으로 봤기 때문이다. 한 식품의 문제가 아니라 '재료 + 요리'로 된 이름이면 모두 같았다.
규칙: 이름이 '아는 재료 + 요리'이면 상품명에 그 재료(또는 같은 뜻의 말)가 있어야 한다. 없으면 못 찾았다고 말한다
(2026-12-24 사용자 결정 '이름이 맞는 상품이 없으면 다른 상품을 권하지 않는다'와 같은 기준). 식품마다 예외를 두지 않는다.
"""

from __future__ import annotations

import re

# 재료 이름 뒤에 붙어 요리가 되는 말. 긴 것부터 본다
_DISH = (
    "된장국|된장찌개|고추장찌개|김치찌개|미역국|맑은국|뭇국|무국|해장국|국밥|국수|칼국수|수제비|찌개|전골|탕|국|죽|수프|스프|볶음밥|덮밥|비빔밥|"
    "맛탕|튀김|조림|장조림|부침|부침개|전|샐러드|그라탕|라떼|카레|만두"
)
_NAME = re.compile(rf"^(?P<lead>[가-힣]{{2,8}}?)\s*(?P<dish>{_DISH})$")
# 여러 식품을 아우르는 말 — 상품명에는 낱낱의 이름이 적힌다 ('버섯전골' ↔ '능이전골')
_WIDE = re.compile(r"^(?:버섯|고기|해물|해산물|야채|채소|과일|생선|나물|콩|치즈|조개|김치|고추)$")
# 상품명이 달리 부르는 말
_SAME = (
    (re.compile(r"^(?:소고기|쇠고기|한우)$"), r"소고기|쇠고기|한우|우육|소\s*(?:불고기|갈비)|양지|사태|차돌|비프"),
    (re.compile(r"^(?:돼지고기|한돈)$"), r"돼지|한돈|돈육|제육|삼겹|목살|앞다리|뒷다리|등갈비|포크"),
    (re.compile(r"^(?:닭고기|닭가슴살)$"), r"닭|치킨|계육"),
    (re.compile(r"^오리고기$"), r"오리"),
    (re.compile(r"^(?:계란|달걀)$"), r"계란|달걀|에그"),
    (re.compile(r"^새우$"), r"새우|쉬림프|하새우"),
    (re.compile(r"^(?:단호박|호박)$"), r"호박"),
    (re.compile(r"^(?:황태|북어|명태|동태)$"), r"황태|북어|명태|동태"),
    (re.compile(r"^게$"), r"게"),
)  # fmt: skip
# '고구마줄기'는 고구마가 아니다
_OTHER_PLANT = r"(?!\s*(?:줄기|순(?![가-힣])|잎|씨앗|꽃|모종))"
_PART = re.compile(r"^(?P<lead>[가-힣]{2,8}?)\s+(?P<part>내장|머리|껍질|껍데기|꼬리|뼈)$")


def same(lead: str) -> str:
    """그 재료를 부르는 말들(정규식) — '소고기' ↔ 한우·쇠고기."""
    return next((want for rx, want in _SAME if rx.match(lead)), re.escape(lead))


def of(query: str | None) -> dict | None:
    """'고구마 된장국' → {'lead': '고구마', 'dish': '된장국', 'must': 정규식}. 재료를 모르면 None."""
    from app.services.chat import carry_dish

    q = " ".join((query or "").split())
    if m := _PART.match(q):  # '전복 내장'에 통전복이 나오지 않게
        return {"lead": m["part"], "dish": q, "must": m["part"]} if carry_dish.raw(m["lead"]) else None
    # 띄어 쓴 이름은 낱말로, 붙여 쓴 이름은 뒤에서부터 요리 말을 뗀다
    m = _NAME.match(q)
    # '된장찌개'·'미역국'은 그 자체가 요리 이름이다 — 재료와 요리로 쪼개지 않는다
    if not m or re.fullmatch(_DISH, q) or not carry_dish.raw(m["lead"]) or _WIDE.match(m["lead"]):
        return None
    lead = m["lead"]
    must = rf"(?:{same(lead)}){_OTHER_PLANT}"
    return {"lead": lead, "dish": m["dish"], "must": must}


def only(query: str | None, cards: list[dict]) -> tuple[list[dict], dict | None]:
    """(이름이 맞는 카드, 하나도 없으면 못 찾은 이름). 요리 이름이 아니면 받은 그대로."""
    got = of(query)
    if not got or not cards:
        return cards, None
    hit = [c for c in cards if re.search(got["must"], c.get("title") or "")]
    return hit, None if hit else {"name": query, "lead": got["lead"], "dish": got["dish"]}


_ASKS_IF = re.compile(r"이\s*(?:있|없)\S*[?!.\s]*$")
_BATCHIM_DISH = re.compile(r"(?:국|탕|죽|전골|밥|면|전|떡|빵|찜|젓|김)이$")


def without_particle(query: str, text: str | None) -> str:
    """'고구마 된장국이 있어요?'의 '고구마 된장국이' → '고구마 된장국'. 이름 끝의 '이'(떡볶이·구이)는 둔다."""
    if (
        _BATCHIM_DISH.search(query or "")
        and _ASKS_IF.search(text or "")
        and re.sub(r"\s", "", query) in re.sub(r"\s", "", text or "")
    ):
        return query[:-1]
    return query


def chips(miss: dict) -> list[str]:
    """못 찾았을 때 갈 수 있는 곳 — 직접 만들기와 같은 요리의 다른 상품."""
    name = miss.get("name") or ""
    if not miss.get("dish") or miss["dish"] == name:
        return []
    return [f"{name} 만드는 법", f"{miss['dish']} 추천해 줘"]
