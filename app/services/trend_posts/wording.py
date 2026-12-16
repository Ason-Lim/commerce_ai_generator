"""글에서 비교 기간을 말하지 않기 (2026-12-16 사용자 결정 — 계산 방법은 영업 노하우).

'최근 3일 네이버 검색량이 평소(약 한 달 전)의 약 22배' → '네이버 검색량이 평소의 약 22배'.
새 글은 만들 때부터, 이미 게시된 글은 읽을 때 같은 함수로 바꾼다 (저장 파일은 건드리지 않는다).
시세 문장('한 달 전보다 5% 올랐어요')은 공공 자료의 비교라 그대로 둔다.
"""

from __future__ import annotations

import re

_RULES: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"평소\s*\(\s*약?\s*한\s*달\s*전\s*\)"), "평소"),
    (re.compile(r"최근\s*3일\s*(?:동안\s*|간\s*)?(?=['‘\"]|네이버|검색)"), ""),
    (re.compile(r"\s*\(최근\s*7일\s*최고\s*약\s*[\d.]+배(?:,\s*[\d-]+)?\)"), ""),
    (re.compile(r"한\s*달\s*전(?:에는|엔)\s*(?=거의\s*(?:검색|찾))"), "전에는 "),
    (re.compile(r"최근\s*7일\s*(?=이\s*단어)"), "최근 "),
    (re.compile(r"최근\s*글\s*\d+건\s*중\s*최근\s*7일\s*(\d+)건"), r"최근 글 \1건"),
)


def plain(text: str) -> str:
    for rx, to in _RULES:
        text = rx.sub(to, text)
    return text


def plain_all(value):
    """글 자료(dict·list·str)의 모든 문장에."""
    if isinstance(value, str):
        return plain(value)
    if isinstance(value, list):
        return [plain_all(v) for v in value]
    if isinstance(value, dict):
        return {k: plain_all(v) for k, v in value.items()}
    return value
