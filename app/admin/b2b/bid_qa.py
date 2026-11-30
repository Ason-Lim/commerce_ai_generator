"""공고 제목으로 공고 찾기 + 자유 질문에 AI 가 공고 근거로 답하기 (2026-11-27 사용자 요청).

이전에는 콘솔이 단어(제안서·견적·트렌드…)로만 도구를 골라, 공고번호·숫자 조건이 없는 질문
('2027년 한국교직원공제회 기념품 구매 제안 핵심 포인트는?')은 '분석할 공고나 조건을 찾지 못했어요'로 끝났다.
→ ① 공고 제목 낱말로 공고를 찾고 ② 어느 도구에도 맞지 않는 질문은 AI 가 공고 정보만 근거로 답한다.
AI 를 쓸 수 없으면 공고 핵심 정보만 보여 준다 (규칙 경로).
"""

from __future__ import annotations

import json
import math
import re

from app.admin.b2b.bids import BidNotice

# 질문으로 볼 표현 — 도구 단어(제안서·견적…)는 console.ROUTES 가 먼저 가져간다
QUESTION_RE = re.compile(
    r"[?？]\s*$|무엇|무언|뭐|뭔가|어떻|어떤|어떡|왜|핵심|포인트|요점|전략|알려|설명|요약|정리해|궁금|가능(?:한|할)까|할까|인가요|나요|까요"
)
# 조건 수정·조건 입력으로 볼 표현 (숫자 조건)
COND_RE = re.compile(r"\d+\s*명|1인당|\d+\s*(?:만\s*)?원|\d+\s*영업일|\d+\s*종")

_JOSA = re.compile(r"(?:에서는|에서|으로|에게|까지|부터|이랑|하고|의|에|은|는|이|가|을|를|로|와|과|도|만|용)$")
# 제목에 흔하거나 질문에만 쓰이는 말 — 공고를 가리는 데 쓰지 않는다
_STOP = {
    "공고", "입찰", "구매", "제안", "제안서", "핵심", "포인트", "분석", "해줘", "알려", "알려줘", "무엇", "무언가요", "뭔가요",
    "어떻게", "어떤", "관련", "대한", "위한", "사업", "용역", "있나요", "인가요", "주세요", "해주세요", "정리", "요약", "전략",
}


def _norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s or "").lower()


def _tokens(text: str) -> list[str]:
    out = []
    for raw in re.findall(r"[0-9A-Za-z가-힣]+", text or ""):
        t = raw
        for _ in range(2):
            t2 = _JOSA.sub("", t)
            if len(t2) < 2:
                break
            t = t2
        if len(t) >= 2 and t not in _STOP and raw not in _STOP:
            out.append(t.lower())
    return list(dict.fromkeys(out))


def match_bids(text: str, bids: list[BidNotice]) -> list[BidNotice]:
    """질문 낱말이 공고 제목·기관명에 얼마나 겹치는지로 공고를 고른다.

    드문 낱말(한국교직원공제회)일수록 무겁게, 흔한 낱말(2027년·기념품)은 가볍게 (IDF).
    가장 높은 점수와 같은(동점) 공고를 모두 돌려준다 — 둘 이상이면 호출부가 어느 공고인지 묻는다.
    """
    toks = _tokens(text)
    if not toks or not bids:
        return []
    docs = [_norm(f"{getattr(b, 'title', '')} {getattr(b, 'agency', None) or ''}") for b in bids]
    n = len(docs)
    scores = []
    for b, d in zip(bids, docs):
        s, rare = 0.0, False
        for t in toks:
            if t in d:
                df = sum(1 for x in docs if t in x)
                w = math.log((n + 1) / df) * min(len(t), 6)
                s += w
                rare = rare or (df <= max(3, n // 10) and len(t) >= 3)
        if s > 0 and rare:
            scores.append((s, b))
    if not scores:
        return []
    top = max(s for s, _ in scores)
    best = [b for s, b in scores if s >= top - 1e-9]
    # 검증 안 된 기존 시드는 다른 후보가 있으면 뺀다
    real = [b for b in best if getattr(b, "verification", "") != "legacy_unverified"]
    return real or best


def is_question(text: str) -> bool:
    return bool(QUESTION_RE.search(text or "")) and not COND_RE.search(text or "")


SYSTEM = """너는 공공기관 임직원 선물·기념품 입찰을 준비하는 B2B 공급사의 제안 담당 컨설턴트다.
사용자 질문에 한국어로 답한다. 근거는 아래 [공고 정보]·[공고에서 읽은 조건]·[공고 본문 일부]·[참고 정보]뿐이다.
- 공고에 없는 숫자(예산·인원·단가·기한)는 지어내지 말고 '[확인 필요]'라고 쓴다.
- 일반적인 입찰 실무 조언은 해도 되지만 '일반 권고'라고 밝힌다.
- 결론부터, 짧게. 소제목은 '## ', 항목은 '- ' 로 쓴다. 강조는 **굵게**. 600자~1200자.
- 담당자 이름·연락처는 쓰지 않는다.
JSON 하나만 출력: {"answer": "마크다운 답변"}"""


def build_context(bid: BidNotice | None, today, extra: dict | None = None) -> str:
    from app.services.privacy import pii

    parts = []
    if bid:
        v = bid.view(today)
        info = {
            "공고번호": bid.bid_id, "사업명": bid.title, "발주기관": bid.agency, "기관유형": bid.institution_type,
            "상태": v.get("status"), "마감": bid.deadline, "예산": bid.budget, "예산표기": bid.budget_text,
            "신뢰등급": v.get("verification_label"),
        }
        parts.append("[공고 정보]\n" + json.dumps({k: x for k, x in info.items() if x not in (None, "")}, ensure_ascii=False))
        if bid.requirement:
            r = bid.requirement.model_dump(exclude={"provenance"}, exclude_none=True)
            parts.append("[공고에서 읽은 조건]\n" + json.dumps(r, ensure_ascii=False, default=str)[:2500])
        try:                                   # 2026-11-29 첨부(제안요청서·규격서)에서 읽은 사실 — 출처와 함께 (VAT·단가·평가 기준 질문에 답하게)
            from app.admin.b2b import bid_docs

            f = bid_docs.facts(bid)
            if f:
                parts.append("[첨부·공고에서 읽은 사실 (값 ← 출처)]\n" + "\n".join(
                    f"- {k}: {json.dumps(x['value'], ensure_ascii=False)[:400]} ← {x['source']}" for k, x in f.items()))
        except Exception:  # noqa: BLE001
            pass
        if bid.summary:
            parts.append("[공고 본문 일부]\n" + pii.mask(bid.summary[:9000])[0])
    if extra:
        parts.append("[참고 정보]\n" + json.dumps(extra, ensure_ascii=False, default=str)[:2500])
    return "\n\n".join(parts) or "[공고 정보]\n(선택된 공고 없음)"


LAST_ERROR: str = ""      # 2026-11-28 AI 가 답하지 못한 이유 (콘솔 안내에 보여 준다 — 키·시간 초과·응답 형식)


def _why(e: Exception) -> str:
    t = f"{type(e).__name__}: {e}"
    if re.search(r"timeout|timed out", t, re.I):
        return "AI 응답 시간 초과"
    if re.search(r"401|403|auth|api[_ ]?key", t, re.I):
        return "AI 키 확인 필요"
    if re.search(r"429|rate", t, re.I):
        return "AI 사용량 한도"
    if re.search(r"JSON|json", t):
        return "AI 응답 형식 오류"
    return f"AI 오류 ({type(e).__name__})"


def _talk_model(system: str, user: str) -> dict | None:
    """공고 논의 AI — 2026-11-28: 관리자 공용 AI(DeepSeek) 호출이 기록상 한 번도 끝나지 않아(시간 초과로 추정),
    제안서 본문을 쓰는 Claude(B2B_TALK_MODEL → ANTHROPIC_MODEL)를 먼저 쓰고, 키가 없으면 관리자 공용 AI(90초)로."""
    import os

    if (os.environ.get("ANTHROPIC_API_KEY") or "").strip():
        from app.services.nlu.llm_client import LLMClient as Client

        model = (os.environ.get("B2B_TALK_MODEL") or "").strip() or None
        return Client(system, provider="anthropic", task="b2b_bid_talk", timeout=90.0, model=model).chat_json(user)
    from app.admin.shared.llm import LLMClient

    llm = LLMClient()
    if not llm.enabled:
        return None
    return llm.chat_json(system, user, max_tokens=2200, timeout=90)


def answer(question: str, context: str, system: str | None = None) -> str | None:
    """AI 답변 (마크다운). AI 를 못 쓰거나 실패하면 None (이유는 LAST_ERROR). system: 주제별 답 구조 (bid_talk.system_for)."""
    global LAST_ERROR
    user = f"{context}\n\n[질문]\n{question[:1500]}"
    try:
        data = _talk_model(system or SYSTEM, user)
        if data is None:
            LAST_ERROR = "AI 설정 없음 (ANTHROPIC_API_KEY 또는 LLM_PROVIDER)"
            return None
    except Exception as e:  # noqa: BLE001 — AI 실패 시 규칙 경로 (이유는 기록)
        import logging

        LAST_ERROR = _why(e)
        logging.getLogger(__name__).warning("bid_qa.answer failed: %s: %s", type(e).__name__, str(e)[:300])
        return None
    a = (data or {}).get("answer")
    if isinstance(a, str) and a.strip():
        LAST_ERROR = ""
        return a.strip()
    LAST_ERROR = "AI 응답에 답변이 없음"
    return None
