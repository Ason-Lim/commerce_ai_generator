"""상품명에 적힌 조건 말 견주기 — 뜻이 같은 표기는 같게, 반대 표기는 다르게.

2026-12-30 실제 사이트: '무염버터 찾아줘'에 '루어팍 가염버터'가 섞였다. 조건 말 목록(explain.REQUIRED_ATTR)에 '무염'이 없었고, 있는 말도
글자가 똑같을 때만 맞다고 봐서 '무설탕'을 찾으면 '설탕 무첨가' 상품을 표기 없음으로 뒤에 두었다.
상품명만 본다. 표에 없는 말은 예전처럼 글자 그대로 견준다.
"""

from __future__ import annotations

import re

_SUGAR_NONE = r"무가당|설탕\s*무첨가"
# 찾은 말 → 같은 뜻으로 볼 상품명 표기 (예: '무설탕'에는 '무가당'도 맞지만, '무가당'에 '무설탕'은 확인이 더 필요하다. ask_frame.CONDS 와 같다)
SAME = {
    "무염": r"무염|언\s*솔[트티]|소금\s*(?:무첨가|없|안\s*넣)|un\s*-?salted|no\s*salt",
    "가염": r"(?<![가-힣])가염|(?<!언)(?<!언 )솔티드|(?<!un)(?<!un-)(?<!un )salted",
    "저염": r"저염|저나트륨|나트륨\s*(?:을\s*)?(?:줄|낮|\d+\s*%\s*(?:감|다운|저감|줄))|덜\s*짠|무염",
    "무가당": _SUGAR_NONE,
    "설탕무첨가": _SUGAR_NONE,
    "무설탕": _SUGAR_NONE + r"|무설탕|슈가\s*프리|제로\s*(?:슈[가거]|설탕)|sugar\s*-?free|zero\s*sugar",
    # 2026-12-30 사이트: '저당 젤리'에 표기 없는 젤리가 '제로 젤리'보다 앞에 왔다 — 당을 뺐다는 표기도 맞는 것으로 본다
    "저당": _SUGAR_NONE + r"|저당|무설탕|슈가\s*프리|제로(?!\s*(?:웨이스트|칼로리))|당류?\s*(?:0(?!\.)|제로)|sugar\s*-?free|zero\s*sugar",
    "무농약": r"무농약|유기농",
    "디카페인": r"디\s*카페인|디카프|카페인\s*(?:제거|없)|decaf",
    "무지방": r"무지방|탈지|지방\s*0(?!\.)|non\s*-?fat|fat\s*-?free",
    "저지방": r"저지방|로우\s*팻|low\s*-?fat",
}
_SAME = {k: re.compile(v, re.I) for k, v in SAME.items()}
_SUGARED = r"(?<![가-힣])가당(?!\s*(?:없|안|무첨가|제로))"
# 찾은 말 → 반대되는 상품명 표기. 두 표기가 다 있는 상품(고르는 상품)은 반대로 보지 않는다
_AGAINST = {
    "무염": _SAME["가염"], "가염": _SAME["무염"], "무가당": re.compile(_SUGARED), "무설탕": re.compile(_SUGARED),
    "설탕무첨가": re.compile(_SUGARED), "디카페인": re.compile(r"(?:고|하이)\s*카페인"),
}  # fmt: skip
_FLIP = {"무염": "가염", "가염": "무염"}

ASK = r"무염|(?<![가-힣])가염|저염|디카페인|무지방|저지방|설탕\s*무첨가"
# '가염버터 말고', '무염은 빼고', '유기농 아니어도 돼요' — 그 말은 찾는 조건이 아니다
_NOT = r"\s*[가-힣]{0,6}?(?:은|는|이|가|을|를|인)?\s*(?:거|것|건|걸)?\s*(?:말고|빼고|빼\s*(?:줘|주)|제외|아닌|아니(?!면)|싫|안\s*(?:돼|되))"


def refused(attr: str, text: str | None) -> bool:
    """손님이 그 조건을 싫다거나 상관없다고 했나."""
    return bool(re.search(r"\s*".join(map(re.escape, attr)) + _NOT, text or ""))


def strip(text: str | None) -> str:
    """'가염 말고 무염버터 찾아줘' → '무염버터 찾아줘'. 다른 조건 말이 뒤에 있을 때만 — '무가당 요거트 말고 …'는 그대로 둔다."""
    from app.services.chat import explain

    text = text or ""
    m = re.match(
        rf"\s*(?:{explain.REQUIRED_ATTR.pattern})\s*[가-힣]{{0,6}}?(?:은|는)?\s*(?:거|것|건|걸)?\s*(?:말고|빼고)\s+",
        text,
    )
    return text[m.end() :] if m and explain.REQUIRED_ATTR.search(text, m.end()) else text


def wanted(attrs: list[str], text: str | None) -> list[str]:
    """찾는 조건만 남긴다. 무염과 가염을 다 말했으면 어느 쪽인지 정하지 않는다."""
    left = [a for a in attrs if not refused(a, text)]
    return [a for a in left if _FLIP.get(a) not in left] if any(a in _FLIP for a in left) else left


def has(attr: str, title: str | None) -> bool:
    title = title or ""
    if rx := _SAME.get(attr):
        return bool(rx.search(title))
    return re.sub(r"\s+", "", attr) in re.sub(r"\s+", "", title)


def missing(attrs: list[str], title: str | None) -> list[str]:
    return [a for a in attrs if not has(a, title)]


def reader(query: str | None, text: str | None):
    """상품명 → 반대 표기라는 까닭(없으면 None). 반대가 있는 조건을 찾은 것이 아니면 None."""
    from app.services.chat import explain

    said = f"{query or ''} / {text or ''}"
    want = [a for a in explain.required_attrs(said) if a in _AGAINST]
    # '가염 말고 버터' — 무염이라고 적은 것만 찾은 말은 아니지만 가염은 빼야 한다
    no = [a for a in _FLIP if refused(a, said) and _FLIP[a] not in want]
    if not want and not no:
        return None

    def look(title: str) -> str | None:
        for a in want:
            if (m := _AGAINST[a].search(title)) and not has(a, title):
                return f"{a} 상품을 찾으셨는데 상품명에 '{m.group(0).strip()}' 표기가 있어요"
        for a in no:
            if (m := _SAME[a].search(title)) and not has(_FLIP[a], title):
                return f"빼 달라고 하신 '{m.group(0).strip()}' 표기가 상품명에 있어요"
        return None

    return look
