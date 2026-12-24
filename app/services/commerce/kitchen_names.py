"""재료의 다른 이름과 조리 도구 가르기 (2026-12-24 사용자 PDF).

왜: 재료 '박력분'에 '박력 밀가루'를 '다른 형태(가루)'라며 뺐고, '달걀'에는 라면·계란 펀칭기·계란틀·에그쿠커가 나왔다.
상품 표기만 본다. 같은 재료를 부르는 이름만 넣고, 비슷한 재료는 넣지 않는다 (박력분과 중력분은 다르다).
"""

from __future__ import annotations

import re

_SAME = (
    (re.compile(r"박력\s*(?:밀\s*가루|1등급)|(?:과자|케이크|케익|제과)\s*용\s*밀가루"), "박력분"),
    (re.compile(r"강력\s*(?:밀\s*가루|1등급)|(?:제빵|식빵)\s*용\s*밀가루"), "강력분"),
    (re.compile(r"중력\s*(?:밀\s*가루|1등급)|다목적\s*(?:용\s*)?밀가루"), "중력분"),
    (re.compile(r"계란"), "달걀"),
)
FLOURS = ("박력분", "강력분", "중력분")
_EGG = re.compile(r"달걀")
_EGG_TITLE = re.compile(
    r"(?<![가-힣])(?:무항생제|동물복지|신선한?|1등급|국내산)?\s*(?:왕란|특란|대란|중란|유정란|초란|영양란|방사란|청란)(?![가-힣])"
)
# 달걀을 다루는 도구와 달걀이 들어간 다른 음식
_EGG_OTHER = re.compile(
    r"펀칭|쿠커|삶는|삶기|찜기|커터|슬라이서|거품기|트레이|보관(?:함|용기|케이스|통)|케이스|꽂이|깨기|껍질\s*까|까기|타이머|(?:계란|달걀|에그)\s*틀|팬(?![가-힣])|후라이팬|프라이팬"
    r"|라면|과자|스낵|쿠키|빵|샌드위치|볶음밥|만두|비누|팩(?:트|마스크)|장난감|모형"
)
_TOOL_ASK = re.compile(r"펀칭|쿠커|커터|슬라이서|거품기|트레이|케이스|보관|틀|팬|기계|도구|찜기")


def norm(text: str | None) -> str:
    """'곰표 박력 밀가루' → '곰표 박력분', '계란' → '달걀'."""
    out = text or ""
    for rx, word in _SAME:
        out = rx.sub(word, out)
    return out


def is_egg(query: str | None) -> bool:
    """날달걀을 찾는 말인가 — '달걀말이 팬'·'계란과자'·'구운 달걀'은 아니다."""
    return (
        re.fullmatch(
            r"(?:국내산|무항생제|유정란|동물복지|신선한)?\s*달걀\s*(?:\d+\s*(?:구|개|알|판))?", norm(query).strip()
        )
        is not None
    )


def egg_title(title: str | None) -> bool:
    t = title or ""
    return bool((_EGG.search(norm(t)) or _EGG_TITLE.search(t)) and not _EGG_OTHER.search(t))


def same(query: str | None, title: str | None) -> bool | None:
    """재료 이름과 상품명이 같은 재료인가. 여기서 다루지 않는 재료면 None."""
    q = re.sub(r"\s+", "", norm(query))
    if is_egg(query):
        return egg_title(title)
    if q in FLOURS:
        return q in re.sub(r"\s+", "", norm(title)) and not re.search(
            r"믹스|쿠키|과자(?!용)|빵(?!용)|세트\s*상자", title or ""
        )
    return None


def only_same(query: str | None, cards: list[dict]) -> list[dict]:
    """달걀이나 밀가루 종류를 찾으면 그 재료인 상품만. 다른 재료는 그대로 둔다.
    밀가루에서 믹스·쌀가루·완제품을 빼고 몇 개 뺐는지 알리는 일은 product_kind 가 하므로, 여기서는 다른 종류의 밀가루만 뺀다."""
    if _TOOL_ASK.search(query or "") or same(query, "") is None:
        return cards
    if is_egg(query):
        return [c for c in cards if egg_title(c.get("title"))]
    asked = re.sub(r"\s+", "", norm(query))
    named = [(c, {f for f in FLOURS if f in re.sub(r"\s+", "", norm(c.get("title")))}) for c in cards]
    return [c for c, kinds in named if not kinds or asked in kinds]


def strip_only(word: str) -> str:
    """'박력분만' → '박력분'. 조사 '만'을 떼고 남는 말이 재료일 때만 ('김치만두'는 그대로)."""
    from app.services.chat import search_gate

    base = word[:-1]
    return base if word.endswith("만") and len(base) >= 2 and (base in FLOURS or search_gate.known_food(base)) else word
