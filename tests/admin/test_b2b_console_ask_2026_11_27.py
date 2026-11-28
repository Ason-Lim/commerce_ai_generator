"""B2B 콘솔 — 공고 제목으로 찾기 · 자유 질문 AI 답변 (2026-11-27 사용자).

'2027년 한국교직원공제회 기념품 구매 제안 핵심 포인트는 무언가요?'가 '분석할 공고나 조건을 찾지 못했어요'와
정해진 버튼만 보여 주던 문제."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.admin.b2b import bid_qa
from app.admin.b2b import console as C


def bid(bid_id, title, status="입찰중", agency=None):
    return SimpleNamespace(bid_id=bid_id, title=title, agency=agency, verification="verified", requirement=None,
                           summary="", deadline="2026-12-01", institution_type="공공기관", budget=None, budget_text=None,
                           view=lambda today=None, s=status, t=title: {"status": s, "title": t, "verification_label": "원천 확인"})  # fmt: skip


BIDS = [
    bid("G2B-1", "2027년 한국교직원공제회 기념품 구매(제급여용)"),
    bid("G2B-2", "2027년 한국교직원공제회 기념품 구매(신규임용교원 및 대형분회 홍보용)"),
    bid("G2B-3", "인천국제공항보안㈜ 27-29년도 복지몰 위탁운영 사업사 선정 공고"),
    bid("G2B-4", "[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(천일염 3종 세트)"),
    bid("G2B-5", "[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(차량용 무선청소기)"),
]


def test_match_by_title_rare_words_win():
    assert [b.bid_id for b in bid_qa.match_bids("교직원공제회 제급여용 기념품 핵심 포인트는?", BIDS)] == ["G2B-1"]
    assert [b.bid_id for b in bid_qa.match_bids("인천국제공항보안 복지몰 제안서", BIDS)] == ["G2B-3"]
    assert {b.bid_id for b in bid_qa.match_bids("2027년 한국교직원공제회 기념품 구매", BIDS)} == {"G2B-1", "G2B-2"}
    assert bid_qa.match_bids("2027년 기념품 구매 제안서", BIDS) == []          # 흔한 낱말만으로는 고르지 않는다
    assert bid_qa.match_bids("배송 3영업일로 바꿔", BIDS) == []


def test_question_detection():
    assert bid_qa.is_question("제안 핵심 포인트는 무언가요?")
    assert not bid_qa.is_question("직원 300명 1인당 3만원 어떻게 돼?")      # 숫자 조건이면 분석
    assert not bid_qa.is_question("공고 분석해줘")


@pytest.fixture
def con(monkeypatch):
    monkeypatch.setattr(C.bidstore, "list_bids", lambda: BIDS)
    monkeypatch.setattr(C.bidstore, "get", lambda i: next((b for b in BIDS if b.bid_id == i), None))
    monkeypatch.setattr(C.checkpoints, "checkpoints", lambda t, s: {"items": []})
    c = C.Console.__new__(C.Console)
    c.ws = {}
    c.analyzed = []
    monkeypatch.setattr(c, "_analyze", lambda w, p, today, draft=False: c.analyzed.append(p) or [], raising=False)
    return c


def test_ambiguous_title_asks_which_bid(con, monkeypatch):
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: pytest.fail("공고가 정해지기 전에 AI 를 부르지 않는다"))
    out = con.run(None, "2027년 한국교직원공제회 기념품 구매 제안 핵심 포인트는 무언가요?")
    items = next(b["items"] for b in out["blocks"] if b["type"] == "actions")
    assert [x.split()[0] for x in items] == ["G2B-1", "G2B-2"]
    assert all("찾지 못했어요" not in b.get("md", "") for b in out["blocks"])


def test_question_about_bid_gets_ai_answer(con, monkeypatch):
    seen = {}
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: seen.update(q=q, ctx=ctx, **k) or "## 핵심\n- 단가 기준 확인")
    out = con.run(None, "G2B-1 2027년 한국교직원공제회 기념품 구매 제안 핵심 포인트는 무언가요?")
    assert out["action"] == "ask" and out["bid_id"] == "G2B-1"
    types = [b["type"] for b in out["blocks"]]
    assert types[0] == "bid_card" and "answer" in types and "G2B-1" in seen["ctx"]
    assert "핵심 포인트" in seen["system"]                       # 2026-11-28 주제별 답 구조
    assert con.analyzed == []


def test_ai_unavailable_falls_back_to_checkpoints(con, monkeypatch):
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: None)
    out = con.run(None, "교직원공제회 제급여용 기념품 핵심 포인트는?")
    types = [b["type"] for b in out["blocks"]]
    assert "checkpoints" in types                                         # AI 없이 공고 확인 포인트
    assert any(b["type"] == "notice" and "AI 답변을 지금 쓸 수 없어" in b["md"] for b in out["blocks"])


def test_general_question_without_bid_is_answered(con, monkeypatch):
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: "일반 권고: 납품 기한을 먼저 확인하세요.")
    out = con.run(None, "공공기관 선물 입찰에서 가장 중요한 건 뭔가요?")
    assert out["action"] == "ask" and any(b["type"] == "answer" for b in out["blocks"])


def test_title_only_command_targets_that_bid(con):
    con.run(None, "인천국제공항보안 복지몰 공고 분석해줘")
    assert con.analyzed == ["G2B-3 인천국제공항보안 복지몰 공고 분석해줘"]
