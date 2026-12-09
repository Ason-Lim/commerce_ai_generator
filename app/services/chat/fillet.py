"""'필렛' 검색엔 덩어리(필렛)로 파는 상품이 먼저 (2026-12-04 사용자).

쿠팡에서 '대방어 필렛'을 검색하면 상품명에 '필렛'이 있어도 실제로는 썰어서 파는 상품이 많았다.
판매 형태(상세 페이지 '손질여부')는 파트너스 API 로 오지 않아서, **상품명에 썰어 판다는 말이 있을 때만** 알아본다.
* 검색어에 필렛·필레가 있을 때만 — 다른 검색의 순서는 그대로.
* 썬 회 표시가 있는 상품은 뒤로(나머지 순서는 그대로) 미루고 카드에 '썬 회' 표시를 붙인다. 빼지는 않는다.
* '회 세트'·'초장 세트'는 곁들임 구성일 수 있어(필렛 + 초장) 썬 회로 보지 않는다.
"""
from __future__ import annotations

import re

FILLET_Q = re.compile(r"필렛|필레|fillet", re.I)
SLICED_RE = re.compile(r"썰어|썰은|썬\s*회|슬라이스|모[둠듬]\s*회|회\s*접시|세꼬시|한\s*입\s*크기|바로\s*먹는|회\s*뜬")
BADGE = "썬 회"


_SPELL_RE = re.compile(r"필레트|필레(?!트)|휠렛|훨렛")


def spelling(text: str) -> str:
    """'필레'·'필레트'·'휠렛' → '필렛' (쿠팡 상품명에 가장 많은 표기). 파트너스 검색 API 는 표기를 고쳐 찾지 않는다."""
    return _SPELL_RE.sub("필렛", text or "")


def _title(item: dict) -> str:
    return str(item.get("product_name") or item.get("name") or item.get("title") or "")


def is_sliced(title: str) -> bool:
    return bool(SLICED_RE.search(title or ""))


def order(query: str, result):
    """검색 결과(dict, items)를 필렛 검색이면 덩어리 먼저로. 그 밖에는 그대로 돌려준다."""
    if not isinstance(result, dict) or not result.get("items") or not FILLET_Q.search(query or ""):
        return result
    keep, back = [], []
    for it in result["items"]:
        if isinstance(it, dict) and is_sliced(_title(it)):
            back.append(dict(it, sliced=True))
        else:
            keep.append(it)
    if not back:
        return result
    return dict(result, items=keep + back)
