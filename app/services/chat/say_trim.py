"""문장 머리의 대꾸를 떼고, 한 문장에 든 두 부탁을 나눈다 (2026-12-21 처음 보는 문장 두 세트).

- '아 그렇구나. 그럼 …'을 '그렇구나'로, '알겠어. … 찾아줘'를 '알겠어'로, '스테이크용 소고기로 가성비 …'를 '소고기로'로 검색했다.
  대꾸는 뜻이 없으니 떼고 나머지 말만 읽는다. 대꾸뿐인 말('알겠어요')은 건드리지 않는다.
- '홍화씨오일 쪽 볼래'는 그 식품을 보여 달라는 말이다. '단 쪽'·'다른 쪽'처럼 식품이 아닌 말은 그대로 둔다.
- '잼이랑 스프레드 차이가 뭐고, 홍화씨오일은 왜 뜨는 거야?'는 앞의 것만 답했다. 나뉜 말을 **모두** 알아들을 때만 차례로 답한다.
AI 호출 없음.
"""

from __future__ import annotations

import re

_ACK = re.compile(
    r"^(?:(?:아|오|어|음|네|응|예|아하)[\s,!~]*)?"
    r"(?:(?:그렇구나|그렇군요?|그렇네요?|그랬구나|이해했어요?|알겠어요?|알겠습니다|알았어요?|오케이|오키|정정할게요?|정정합니다|다시\s*말할게요?)(?=[\s.,!~])|잠깐만?요?(?=[.,!~]))[\s.,!~]+"
)
_SIDE = re.compile(
    r"^(?P<x>[가-힣A-Za-z ]{2,20}?)\s*쪽(?:으로|을)?\s*(?:한\s*번\s*|좀\s*)?(?:볼래|볼게|보자|보고\s*싶어|갈래|갈게|가자|가\s*볼래|가\s*볼게)요?[\s.!~]*$"
)
_AS = re.compile(
    r"^(?P<x>[가-힣A-Za-z ]{2,20}?)(?:으로|로)\s+(?P<rest>(?:가성비|괜찮은|저렴한|싼|맛있는)\S*\s.*(?:있어|있나|있을까|있니|추천|찾아).*)$"
)
# 식품 이름이 아니라 쓰임·갈래·모양
_NOT_FOOD = re.compile(
    r"^(?:간식|디저트|후식|안주|반찬|아침|점심|저녁|야식|선물|식사|과일|음식|먹을거리|다른|이|그|저|이런|그런|요즘|인기|아무)$"
    r"|(?:용|한|운|은|는|런|쪽|끼)$"
)


# '초콜릿 뺀 쿠키 찾아줘' — 빼 달라는 초콜릿을 검색했다 (2026-12-21)
_WITHOUT = re.compile(
    r"^(?P<x>[가-힣]{2,6}?)(?:이|가|은|는|을|를)?\s*(?:안\s*들어간|안\s*든|들어가지\s*않은|뺀|없는|제외한)\s+(?P<y>[가-힣A-Za-z]{2,12})\s*"
    r"(?P<rest>(?:좀\s*)?(?:추천|찾아|보여|골라).*)$"
)


def ack_only(text: str) -> bool:
    """'알겠어'·'아 그렇구나.' — 대꾸뿐인 말."""
    return not _ACK.sub("", (text or "").strip() + " ", count=1).strip()


def is_food(name: str | None) -> bool:
    """식품 이름으로 볼 수 있는 말인가 — 맛('쫀득한')·쓰임('선물용')·갈래('간식')는 아니다."""
    from app.services.chat import food_compare, search_gate, taste_pref, trend_facts

    words = (name or "").split()
    if not words:
        return False
    last = words[-1]
    if last in food_compare.CONCEPTS:
        return True
    if _NOT_FOOD.search(last) or any(re.match(a["say"], last) for a in taste_pref.ATTRS.values()):
        return False
    if any(len(f) >= 2 and last.endswith(f) and len(last) > len(f) for f in trend_facts.FORMS):
        return True  # '홍화씨오일'
    return len(last) >= 2 and search_gate.known_food(last)


def clean(text: str) -> str:
    """대꾸를 떼고 '○○ 쪽 볼래'·'○○로 가성비 …'를 찾는 말로 바꾼 문장. 바꿀 것이 없으면 그대로."""
    t = (text or "").strip()
    if "레시피" in t:  # '계란찜 레시피 간단하게 알려줘' · '된장찌개 레시피 알려줘. 재료부터' — 요리 이름이 아니다 (2026-12-23)
        t = re.sub(r"(?<=레시피)\s*(?:를|을|좀)?\s*(?:아주\s*|좀\s*)?(?:간단하게|간단히|짧게|자세하게|자세히|쉽게)\s+(?=알려|보여|가르쳐|줘)", " ", t)
        t = re.sub(r"(?<=[줘요래])[\s.,!]+(?:우선\s*|먼저\s*)?재료\s*(?:부터|먼저)\s*[.!]*$", ".", t)
    t = re.sub(r"(?:(?:이번\s*)?주말에\s*)?(?:해\s*먹을|만들어\s*먹을)\s+(?=(?:\S+\s+)?(?:밀\s*키트|키트))", "", t)  # '주말에 해먹을 밀키트' — 레시피 부탁이 아니다
    t = re.sub(r"(?<![\d가-힣])1인\s+(?=(?:\d|[일이삼사오육칠팔구]\s*[천만])[\d,.]*\s*(?:천|만)?\s*원)", "1인당 ", t)  # '1인 8천 원 안쪽'
    t = re.sub(r"관심\S{0,2}\s*(?:늘어난|많아진|커진|높아진)\s*(?:음식|식품|먹거리|메뉴)(?=\S{0,2}\s*(?:뭐|뭘|무엇|알려|추천|있))", "뜨는 식품", t)
    t = re.sub(r"배송\s*(?:과|이랑|하고)\s*(?:선물\s*)?포장(?:비)?\s*까지", "배송비와 포장비까지", t)
    if (rest := _ACK.sub("", t)) != t and len(re.sub(r"[^가-힣A-Za-z]", "", rest)) >= 4:
        t = rest.strip()
    if (m := _SIDE.match(t)) and is_food(m["x"]):
        return f"{m['x'].strip()} 추천해 줘"
    if (m := _WITHOUT.match(t)) and is_food(m["y"]):
        from app.services.chat import followup

        if followup.family(m["x"]) and not followup.mentions(m["x"], m["y"]):
            return f"{m['y']} {m['rest'].rstrip(' .!~')}. {m['x']} 빼고"
    if (m := _AS.match(t)) and is_food(m["x"]):
        return f"{m['x'].strip()} {m['rest']}"
    return t


_SPLIT = re.compile(r"(?<=[?？])\s*(?:그리고\s*)?|(?<=[가-힣]고)\s*,\s*|[.,]?\s+그리고\s+")
_FIND = re.compile(r"추천|찾아\s*(?:줘|주|봐)|골라\s*(?:줘|주|봐)")


def parts(text: str, known: dict[str, str] | None = None) -> list[str] | None:
    """두 부탁(식품 차이 · 왜 뜨는지 · 추천)이 든 문장을 나눈 것 — 모두 알아들은 것만. 하나뿐이면 None."""
    from app.services.chat import food_compare, trend_why

    t = " ".join((text or "").split())
    if not 15 <= len(t) <= 120:
        return None
    got = [p.strip() for p in _SPLIT.split(t) if p and p.strip()]
    if not 2 <= len(got) <= 3:
        return None
    kinds = []
    for i, p in enumerate(got):
        why = trend_why.read(p, known=known)
        if food_compare.read(p):
            kinds.append("compare")
        elif why and why.get("kw"):
            kinds.append("why")
        elif i and _FIND.search(p):
            kinds.append("find")
        else:
            return None
    return got if len(set(kinds)) == len(kinds) else None
