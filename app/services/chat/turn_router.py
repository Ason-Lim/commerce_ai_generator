"""차례 처리기 표 — '해석 결과 → 처리기'를 한 곳에 (2026-12-20 사용자 결정 4번 · claude/dialog_level_assessment_2026-12-20.md).

service.py 는 규칙 순서(if … return …)로 처리기를 고른다. 순서에 따라 결과가 바뀌어 앞 규칙이 말을 가로채는 일이
시험 PDF마다 나왔다. 한 번에 바꾸면 위험이 커서 **점진적으로** 표로 옮긴다.

1단계 (이번)
- TS_ACTS: AI 해석(meaning.py)의 일 → 처리기. 트렌드 간식 흐름.
- TALK_ROUTES: '보여 준 상품을 두고 한 말' 묶음 (attr_ask → shown_ask). 예전과 같은 순서·같은 조건.
- 어느 길로 갔는지 turn_metrics 에 'route' 로 남긴다 — 평가(처음 보는 문장 묶음)에서 길별 성공률을 볼 수 있게.
다음 단계: 같은 꼴(detect → handler)의 묶음을 하나씩 옮긴다.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Route:
    name: str
    detect: Callable[[str, dict], object]  # (text, state) -> 해석 결과 | None
    handler: str  # ChatService 메서드 이름 — (sid, text, got, state, revision, persist)


def _attr(text, state):
    from app.services.chat import attr_ask

    return attr_ask.detect(text, state)


def _shown(text, state):
    from app.services.chat import shown_ask

    return shown_ask.detect(text, state)


# 보여 준 상품을 두고 한 말 — 맛·식감·일반 지식(attr_ask)이 표기 질문(shown_ask)보다 먼저 (2026-12-19 순서 그대로)
TALK_ROUTES = (
    Route("attr_ask", _attr, "_attr_ask_turn"),
    Route("shown_ask", _shown, "_shown_ask_turn"),
)

# AI 해석의 일 → 처리 방법. 'ts' = 트렌드 간식 처리기(_trend_snack_turn)에 follow 형태로,
# ('card', 문장) = 카드 질문 처리기에 규칙이 아는 표준 문장으로.
TS_ACTS: dict[str, object] = {
    "taste": "ts",
    "taste_first": "ts",
    "budget": "ts",
    "strict": "ts",
    "other": "ts",
    "pick_one": "ts",
    "ready": "ts",
    "why": ("card", "왜 이걸 골랐어?"),
    "summary": ("talk", "summary"),
    "diff": ("talk", "diff"),
    "unsure": ("talk", "unsure"),
}


def first(routes, text: str, state: dict):
    """표에서 처음 받는 길 — (Route, 해석 결과) 또는 None."""
    for r in routes:
        if (got := r.detect(text, state)) is not None:
            return r, got
    return None


def run(service, routes, sid, text, state, revision, persist):
    """표의 첫 길로 처리한다. 받는 길이 없으면 None (다음 규칙으로)."""
    from app.services.chat import turn_metrics

    hit = first(routes, text, state)
    if hit is None:
        return None
    route, got = hit
    turn_metrics.note("route", route.name)
    return getattr(service, route.handler)(sid, text, got, state, revision, persist)
