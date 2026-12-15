"""4단계 ② AI 다듬기 — 서버가 고른 안내 문장을 AI 가 **말투만** 다듬는다 (2026-12-15). 켜기: KITCHEN_AI_POLISH=on.

서버 대조(하나라도 어긋나면 원문 그대로):
- 숫자·단위(2시간·5℃·1.5cm·300g …)가 원문과 같은 묶음
- **굵게** 표시한 말이 모두 그대로 남음 (핵심 조치 · 조건)
- 원문에 없던 단정·효능 말(반드시·무조건·보장·완벽·100%·치료·효능·면역 …)이 새로 생기지 않음
- 원문에 없던 식재료·도구 낱말이 새로 생기지 않음 (원문 낱말 사전 밖의 명사 후보가 3개 이상이면 버림)
- 목록 줄 수 같음 · 길이 0.6~1.3배
고객 문장은 보내지 않는다 — 서버가 만든 안내 문장만. 그래도 요리 이름 등이 섞일 수 있어 customer_route 를 쓴다.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from typing import Any, Callable

TASK = "kitchen_polish"
SYSTEM = """아래 요리 안내 문장을 더 자연스러운 한국어 존댓말로 다듬어. 규칙:
- 뜻·순서·숫자·단위·**굵게** 표시는 그대로 둔다. 새 사실·새 재료·새 숫자·효능을 더하지 않는다.
- 목록(- 로 시작하는 줄)은 줄 수를 그대로 둔다. 문장을 줄이거나 바꿔 말하기만 한다.
JSON 으로: {"md": "다듬은 문장"}"""
CLIENT_FACTORY: Callable[[], Any] | None = None

_NUM = re.compile(r"\d+(?:[.,]\d+)?\s*(?:℃|°C|도|g|kg|mL|ml|L|cm|mm|분|초|시간|일|개|장|큰술|작은술|컵|인분|%|배)?")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ASSERT = re.compile(r"반드시|무조건|보장|완벽|100\s*%|치료|효능|면역|특효|절대로")
_WORD = re.compile(r"[가-힣]{2,}")
# 말투만 바꿀 때 흔히 새로 생기는 말 — 사실을 더하지 않는다
_TONE = {
    "알려",
    "드릴게요",
    "드릴게",
    "드려요",
    "잠깐",
    "잠시",
    "살짝",
    "조금",
    "먼저",
    "그다음",
    "그다음엔",
    "한번",
    "좋아요",
    "보세요",
    "주세요",
    "드세요",
    "해보세요",
    "괜찮아요",
    "그러면",
    "그럼",
    "우선",
    "이렇게",
    "편하게",
    "말씀드릴게요",
}
_FUNCTION = re.compile(
    r"(?:해요|세요|어요|아요|이에요|예요|군요|네요|습니다|니다|면|고|서|도|은|는|이|가|을|를|에|의|로|으로|와|과|까지|부터|보다|처럼|만)$"
)


def enabled(env: dict | None = None) -> bool:
    return ((env or os.environ).get("KITCHEN_AI_POLISH") or "").strip().lower() in ("1", "on", "true", "yes")


def _stems(md: str) -> set[str]:
    out = set()
    for w in _WORD.findall(md):
        out.add(w)
        for n in range(2, len(w)):
            out.add(w[:n])
    return out


def check(original: str, polished: str) -> list[str]:
    """어긋난 이유 목록 — 빈 목록이면 통과."""
    bad = []
    norm = lambda xs: Counter(re.sub(r"\s+", "", x) for x in xs)  # noqa: E731
    if norm(_NUM.findall(original)) != norm(_NUM.findall(polished)):
        bad.append("숫자·단위가 달라짐")
    if set(_BOLD.findall(original)) - set(_BOLD.findall(polished)):
        bad.append("굵게 표시한 말이 빠짐")
    if set(_ASSERT.findall(polished)) - set(_ASSERT.findall(original)):
        bad.append("단정·효능 말이 새로 생김")
    if sum(1 for ln in original.splitlines() if ln.lstrip().startswith("- ")) != sum(
        1 for ln in polished.splitlines() if ln.lstrip().startswith("- ")
    ):
        bad.append("목록 줄 수가 달라짐")
    if not (0.6 <= len(polished) / max(1, len(original)) <= 1.3):
        bad.append("길이가 크게 달라짐")
    known = _stems(original)
    new = {
        w
        for w in _WORD.findall(polished)
        if not any(w.startswith(k) or k.startswith(w) for k in known) and not _FUNCTION.search(w) and w not in _TONE
    }
    if len(new) >= 3:
        bad.append(f"원문에 없던 낱말: {', '.join(sorted(new)[:5])}")
    return bad


def polish(md: str, client=None) -> tuple[str, list[str]]:
    """(내보낼 문장, 버린 이유). 실패·검사 탈락이면 원문."""
    if not md or len(md) < 20:
        return md, []
    try:
        if client is None:
            if CLIENT_FACTORY is not None:
                client = CLIENT_FACTORY()
            else:
                from app.services.nlu.llm_client import LLMClient

                client = LLMClient(SYSTEM, provider="deepseek", task=TASK, timeout=8.0)
        raw = client.chat_json(md)
    except Exception:  # noqa: BLE001
        return md, ["AI 호출 실패"]
    new = raw.get("md") if isinstance(raw, dict) else None
    if not isinstance(new, str) or not new.strip():
        return md, ["빈 답"]
    bad = check(md, new.strip())
    return (md, bad) if bad else (new.strip(), [])
