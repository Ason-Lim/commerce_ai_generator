"""'통조림 말고 복숭아' — 싫다고 한 모양을 찾는 말로 읽지 않는다 (2026-12-24 실제 서버: 1번이 병조림이었다).

손님이 가공한 것을 말하면 상품명 거르기(asked_for.fruit · as_asked.reader)를 쉬는데, '말고'가 붙은 말에도 쉬었고 '통조림'을 검색하기도 했다.
"""

from __future__ import annotations

import re

_FORM = (
    r"통조림|병조림|캔(?![가-힣]*디)|절임|조림|주스|쥬스|즙|잼|말랭이|칩|건조|말린|분말|가루|훈제|구운|다진|마른\s*안주|안주|가공\s*(?:식)?품"
)
_HEAD = r"(?:(?:다진|말린|구운|훈제|건조)\s*[가-힣]{1,5}?|" + _FORM + r")"
_LINK = r"(?:\s*(?:이나|나|이랑|랑|하고|과|와|·|,)\s*)"
_NOT = (
    r"(?:\s*(?:로|으로)?\s*(?:된|만든|한)?\s*(?:거|것|건|걸|제품|상품|종류))?(?:은|는|이|가|도|을|를)?\s*"
    r"(?:말고(?:는|요)?|빼고|빼(?:\s*(?:줘|주세요))?(?=\s|[.,!?]|$)|제외\S*|아닌(?:\s*(?:걸로|거로|것으로|거|것|걸))?|싫\S*|없이|없는)"
)
_OUT = re.compile(rf"{_HEAD}(?:{_LINK}{_HEAD})*{_NOT}")
_SAME = {"통조림": r"통조림|병조림|캔(?![가-힣])", "병조림": r"통조림|병조림|캔(?![가-힣])", "주스": r"주스|쥬스|음료|착즙"}


def strip(text: str | None) -> str:
    """싫다고 한 모양을 뗀 문장. '통조림이나 병조림 말고 생복숭아 추천해줘' → '생복숭아 추천해줘'."""
    return " ".join(_OUT.sub(" ", " ".join((text or "").split())).split())


def strip_cut(text: str | None) -> str:
    """'다진 마늘 말고'의 마늘까지 싫다는 말로 읽지 않게 — 손질 이름이 붙은 것만 뗀다."""
    return " ".join(re.sub(rf"(?:다진|말린|구운|훈제|건조)\s*[가-힣]{{1,5}}?{_NOT}", " ", text or "").split())


def names(text: str | None) -> list[str]:
    said = " ".join((text or "").split())
    return list(dict.fromkeys(w for m in _OUT.finditer(said) for w in re.findall(_FORM, m[0])))


def rx(text: str | None) -> re.Pattern | None:
    """싫다고 한 모양이 적힌 상품명."""
    said = [_SAME.get(w, r"\s*".join(map(re.escape, w.split()))) for w in names(text)]
    return re.compile("|".join(dict.fromkeys(said))) if said else None
