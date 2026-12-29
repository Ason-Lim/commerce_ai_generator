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
_NAME = re.compile(rf"^(?P<lead>[가-힣]{{1,8}}?)\s*(?P<dish>{_DISH})$")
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
    (re.compile(r"^(?:황태|북어|명태|동태|코다리)$"), r"황태|북어|명태|동태|코다리"),
    (re.compile(r"^게$"), r"게"),
)  # fmt: skip
# '고구마줄기'는 고구마가 아니다
_OTHER_PLANT = r"(?!\s*(?:줄기|순(?![가-힣])|잎|씨앗|꽃|모종))"
_SPACED = re.compile(rf"^(?P<lead>[가-힣]{{2,8}}) (?:{_DISH})$")
ENOUGH = 3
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
    if len(lead) == 1:  # '굴국밥'의 굴 — '비빔굴국밥'은 되고 '굴비'·'무료배송'은 아니다
        must = rf"{lead}\s*(?:{_DISH})|(?<![가-힣]){lead}(?![가-힣])"
    return {"lead": lead, "dish": m["dish"], "must": must}


def only(query: str | None, cards: list[dict], strict: bool = False) -> tuple[list[dict], dict | None]:
    """(이름이 맞는 카드, 하나도 없으면 못 찾은 이름). 요리 이름이 아니면 받은 그대로.

    재료가 맞아도 요리가 다르면 뺀다('소고기 미역국'에 쇠고기미역죽·소고기 맛시다). 요리 말까지 맞는 것이 없으면
    상품명이 달리 적었을 수 있어 재료가 맞는 것을 둔다 — strict(넓혀 찾은 추가 후보)면 두지 않는다."""
    got = of(query)
    if not got and cards and (m := _SPACED.match(" ".join((query or "").split()))):
        # '시래기 된장국' — 재료인지 모르는 말이면, 그 말이 적힌 상품이 넉넉할 때만 그것으로 좁힌다
        hit = [c for c in cards if m["lead"] in (c.get("title") or "")]
        return (hit if len(hit) >= ENOUGH else cards), None
    if not got or not cards:
        return cards, None
    hit = [c for c in cards if re.search(got["must"], c.get("title") or "")]
    if len(got["dish"]) >= 2 and " " not in got["dish"]:
        same_dish = [c for c in hit if got["dish"] in re.sub(r"\s", "", c.get("title") or "")]
        hit = same_dish if same_dish or strict else hit
    return hit, None if hit else {"name": query, "lead": got["lead"], "dish": got["dish"]}


_KINDS = re.compile(r"\d+\s*종(?!이|류)")
_OTHER_DISH = re.compile(
    r"[가-힣]{0,6}(?:찌개|설렁탕|곰탕|육개장|갈비탕|삼계탕|추어탕|국|탕|볶음|조림|반찬|덮밥|볶음밥)(?![가-힣])"
)


def mixed(query: str | None, title: str | None) -> bool:
    """'소고기 미역국'을 찾는데 여러 요리가 섞인 세트인가 ('국탕 6종(사골곰탕+미역국+육개장…)').
    '소고기미역국 3종'처럼 그 요리만 여러 가지인 것과 '소고기미역국 5개'는 아니다."""
    name = " ".join((query or "").split())
    got = of(name)
    dish = got["dish"] if got else name if re.fullmatch(_DISH, name) and len(name) >= 3 else ""
    if len(dish) < 2 or " " in dish:
        return False
    t = title or ""
    kinds = _KINDS.search(t)
    if kinds and not re.search(rf"{re.escape(dish)}\s*$", t[: kinds.start()]):
        return True
    parts = [p for p in re.split(r"[+＋/,&]", t) if p.strip()]
    others = [p for p in parts if dish not in re.sub(r"\s", "", p) and _OTHER_DISH.search(p)]
    # 찾는 요리도 한 조각으로 적혀 있을 때만 — '된장 시래기국, 500g, 3개'는 국 하나다 (12-29 맥)
    return bool(others) and any(dish in re.sub(r"\s", "", p) for p in parts)


def unmixed(query: str | None, cards: list[dict], strict: bool = False) -> list[dict]:
    """섞인 세트를 뺀다. 그것뿐이면 둔다 — 추가 후보(strict)면 두지 않는다. 세트를 찾는 말에는 부르지 않는다."""
    left = [c for c in cards if not mixed(query, c.get("title"))]
    return left if left or strict else cards


ASKS_SET = re.compile(r"세트|모음|여러|골고루|종류별|다양|섞")


def nothing(query: str | None) -> list[str]:
    """상품이 하나도 없을 때 갈 곳 — 재료와 요리로 된 이름일 때만."""
    got = of(query)
    return chips({"name": query, "dish": got["dish"]}) if got else []


_ASKS_IF = re.compile(r"[이가]\s*(?:있|없)\S*[?!.\s]*$")
_BATCHIM_DISH = re.compile(r"(?:국|탕|죽|전골|밥|면|전|떡|빵|찜|젓|김)이$")


# '떡국 떡'은 '떡'이 아니고 '칼국수 면'은 '칼국수'가 아니다 — 요리 이름 바로 뒤에 그 요리의 재료를 붙여 말한 것 (2026-12-29)
_DISH_THEN = re.compile(
    r"(?<![가-힣])(?P<dish>[가-힣]{1,5}?(?:국수|국|탕|찌개|전골|밥|면|죽|볶이|잡채))(?:용|에\s*(?:넣을|넣는|들어갈|들어가는|쓸))?\s+"
    r"(?P<item>[가-힣]{1,4}?)(?:을|를|이랑|랑|하고|이|가|은|는|도|으로|로)?(?=$|[\s,.!?~])(?!\s*(?:말고|빼고|대신))"
)
_DISH_BASE = {"면", "사리", "떡", "당면"}
_MADE_OF = {"쌀", "현미", "우리밀", "국내산", "유기농"}


def dish_item(query: str, text: str | None) -> str | None:
    """검색어가 요리나 재료 한쪽, 또는 그 앞의 말('설날')만 남았으면 둘을 붙인 말('떡국 떡')."""
    for m in _DISH_THEN.finditer(text or ""):
        dish, item = m["dish"], m["item"]
        if not (dish.startswith(item) or item in _DISH_BASE):
            continue
        both, before = f"{dish} {item}", (text or "")[: m.start()].split()
        if query in (dish, item):
            return f"{before[-1]} {both}" if before and before[-1] in _MADE_OF else both
        if query in before:
            return f"{query} {both}" if query in _MADE_OF else both
    return None


def without_particle(query: str, text: str | None) -> str:
    """'고구마 된장국이 있어요?'의 '고구마 된장국이', '칼국수가 있어요?'의 '칼국수가'에서 조사를 뗀다. '떡볶이·구이'는 둔다."""
    q = query or ""
    open_end = len(q) >= 3 and q.endswith("가") and (ord(q[-2]) - 0xAC00) % 28 == 0
    if (
        (open_end or _BATCHIM_DISH.search(q))
        and _ASKS_IF.search(text or "")
        and re.sub(r"\s", "", q) in re.sub(r"\s", "", text or "")
    ):
        return q[:-1]
    return query


# '고구마 된장국이 있어요?' — 말이 정해져 있는데 AI 가 읽으면 답이 매번 달랐다 (12-28 맥: 열두 번에 세 번에서 다섯 번은 상품을 찾지 않았다)
_SOLD = re.compile(
    r"^(?:혹시|여기)?\s*(?P<name>[가-힣]+(?: [가-힣]+){0,2}?)\s*"
    r"(?:있어요|있나요|있을까요|있어|있니|있습니까|있죠|파나요|팔아요|파세요|팝니까|살 수 있(?:어요|나요|을까요))\s*\?+$"
)
_WHOLE_DISH = re.compile(
    r"(?:[가-힣]{2,6} )?(?:된장국|된장찌개|고추장찌개|김치찌개|미역국|해장국|칼국수|수제비|볶음밥|덮밥|비빔밥)"
)


def asks_sold(text: str | None) -> str | None:
    """요리 상품이 있는지 묻는 말이면 그 요리 이름. '쌀 있어요?'·'이거 있어요?'는 아니다."""
    m = _SOLD.match(" ".join((text or "").split()))
    if not m:
        return None
    # '칼국수가' — 조사를 뗀 이름이 요리 이름이면 그것
    names = (m["name"], re.sub(r"[은는이가도]$", "", m["name"]))
    return next((n for n in names if of(n) or _WHOLE_DISH.fullmatch(n)), None)


def whole_name(query: str, text: str) -> str | None:
    """앞 낱말만 뽑힌 요리 이름을 되살린다: '소고기' + '소고기 미역국 추천해 줘' → '소고기 미역국'.
    '소고기 미역국용'·'사과 샐러드에 넣을 사과'·'… 재료'는 재료를 찾는 말이라 그대로 둔다."""
    if not query or " " in query:
        return None
    m = re.search(
        rf"(?<![가-힣]){re.escape(query)} (?:{_DISH})(?=(?:[을를은는이가도]|이나)?(?:[\s?!.,~]|$))(?!\S*\s*(?:재료|끓|만들|해\s*먹|할\s))",
        text or "",
    )
    if not m or not of(m[0]):
        return None
    return m[0]


def chips(miss: dict) -> list[str]:
    """못 찾았을 때 갈 수 있는 곳 — 직접 만들기와 같은 요리의 다른 상품."""
    name = miss.get("name") or ""
    if not miss.get("dish") or miss["dish"] == name:
        return []
    return [f"{name} 만드는 법", f"{miss['dish']} 추천해 줘"]
