"""대화 상태를 고친 기록 — 무엇을(주제·칸) 어디서(손님 말·우리 추정) 바꿨나 (2026-12-21 사용자 PDF 5개 분석).

'첫 문장은 이해하지만 뒤에서 상태가 틀린다'를 찾으려면 답 문장이 아니라 바뀐 값을 봐야 한다. 그래서 한 줄씩 남긴다.
    {context_id, field, old, new, source_text, source_type}
source_type: 'customer' = 손님이 그 문장에서 말한 것 · 'inferred' = 우리가 해석해 고른 것 (구매 조건·보유량을 정하는 데 쓰지 않는다).
손님 말은 대화 상태(이 대화 안)에만 남고 다른 곳으로 보내지 않는다.
"""

from __future__ import annotations

KEEP = 30


def record(state: dict, context_id: str, field: str, old, new, text: str, source_type: str = "customer") -> dict:
    """바뀐 것이 있을 때만 한 줄 더한 새 state."""
    if old == new:
        return state
    row = {
        "context_id": context_id,
        "field": field,
        "old": old,
        "new": new,
        "source_text": " ".join((text or "").split())[:120],
        "source_type": source_type,
    }
    return dict(state, state_log=[*(state.get("state_log") or []), row][-KEEP:])


def of(state: dict, context_id: str) -> list[dict]:
    return [r for r in (state or {}).get("state_log") or [] if r.get("context_id") == context_id]
