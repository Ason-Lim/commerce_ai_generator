"""B2B 콘솔 내부 검토 단계 (2026-11-28 사용자).

제안서 만들기 → 내부 검토본만 → (공급사·상품 고르기 · 직접 추가 · [확인 필요] 채우기) → 검토 완료 → 제출본 초안."""

from __future__ import annotations

from datetime import date

import pytest

from app.admin.b2b import console as C
from app.admin.b2b import proposal, proposal_review
from app.admin.b2b.models import BidRequirement, CategoryNeed

TODAY = date(2026, 11, 28)
REQ = BidRequirement(bid_id="T-1", title="테스트 선물", agency="테스트기관", headcount=100, budget_per_person=50000,
                     vat_included=True, delivery_business_days=3, min_online_price=40000,
                     categories=[CategoryNeed(name="식품", count=1)])  # fmt: skip


def test_parse_manual_command():
    d = proposal_review.parse_manual("상품 추가: 식품 / 한우 선물세트 1호 / 공급사 ○○축산 / 판매가 55,000 / 매입가 3만8천원 / 배송 3일", REQ)
    assert d["category"] == "식품" and d["name"] == "한우 선물세트 1호" and d["supplier"] == "○○축산"
    assert d["price"] == 55000 and d["quote"] == 38000 and d["delivery"] == 3
    assert proposal_review._won("5.5만") == 55000 and proposal_review._won("38000원") == 38000
    d2 = proposal_review.parse_manual("상품 추가: 식품 / 홍삼정 / 공급사 A상사 / 매입가 3만원", REQ)
    assert d2["quote"] == 30000
    with pytest.raises(ValueError):
        proposal_review.manual_candidate({"name": "공급사 없음"})


def test_fills_replace_markers_and_recount():
    p = proposal.build(REQ, [], profile={}, mode="internal", today=TODAY)
    keys = [t["key"] for t in proposal_review.todos(p)]
    assert "제안사명" in keys
    q = proposal_review.apply_fills(p, {"제안사명": "트렌드가이드"})
    assert q.company == "트렌드가이드" and q.todo_count < p.todo_count
    assert "제안사명" not in [t["key"] for t in proposal_review.todos(q)]


@pytest.fixture
def con(monkeypatch):
    monkeypatch.setattr(C.evidence, "all_candidates", lambda: [])
    monkeypatch.setattr(C.proposal_ai, "enabled", lambda: False)
    monkeypatch.setattr(C.trends, "analyze", lambda today=None: None)
    monkeypatch.setattr(C.proposal_export, "to_pdfs", lambda jobs, fb=None: {})
    monkeypatch.setattr(C.proposal, "load_profile", lambda: {})
    c = C.Console.__new__(C.Console)
    c.ws = {}
    w = c.workspace(None)
    w.req = REQ
    w.evals = c._evaluate(w, REQ, TODAY)
    w.cost = c._calc_cost(w)
    return c, w


def kinds(out):
    return [b["type"] for b in out["blocks"]]


def test_proposal_makes_internal_only_then_submit_makes_external(con):
    c, w = con
    out = c.run(w.id, "제안서 작성해줘", today=TODAY)
    docs = next(b for b in out["blocks"] if b["type"] == "docs")
    assert {i["mode"] for i in docs["items"]} == {"internal"} and docs["stage"] == "internal"
    assert "review" in kinds(out) and w.stage == "internal"
    out2 = c.run(w.id, "검토 완료", today=TODAY)
    docs2 = next(b for b in out2["blocks"] if b["type"] == "docs")
    assert {i["mode"] for i in docs2["items"]} == {"internal", "external"} and w.stage == "submitted"


def test_submit_before_internal_asks_to_make_it_first(con):
    c, w = con
    out = c.run(w.id, "검토 완료", today=TODAY)
    assert "docs" not in kinds(out) and w.stage == "none"


def test_manual_product_goes_into_internal_but_quote_not_external(con, tmp_path):
    c, w = con
    c.run(w.id, "제안서 작성해줘", today=TODAY)
    out = c.run(w.id, "상품 추가: 식품 / 한우 선물세트 1호 / 공급사 ○○축산 / 판매가 55,000 / 매입가 38,000 / 배송 3일", today=TODAY)
    assert w.manual and w.manual[0].source == "manual"
    rows = next(b for b in out["blocks"] if b["type"] == "review")["rows"]
    mine = next(r for r in rows if r["manual"])
    assert mine["name"] == "한우 선물세트 1호" and mine["quote"] == 38000
    ext = proposal.build(REQ, c._prop_evals(w), profile={}, mode="external", today=TODAY)
    prods = next(s for s in ext.sections if s.id == "products")
    text = " ".join(" ".join(r) for e in prods.elements for r in e.rows)
    assert "한우 선물세트 1호" in text and "38,000" not in text and "○○축산" not in text   # 매입가·공급사는 제출본에 없음
    it = proposal.build(REQ, c._prop_evals(w), profile={}, mode="internal", today=TODAY)
    itext = " ".join(" ".join(r) for s in it.sections if s.id == "products" for e in s.elements for r in e.rows)
    assert "○○축산" in itext
    c.run(w.id, "상품 빼기: 한우", today=TODAY)
    assert not w.manual


def test_review_api_pick_fill_and_submit(con):
    c, w = con
    c.run(w.id, "상품 추가: 식품 / 홍삼정 / 공급사 A상사 / 판매가 52,000", today=TODAY)
    c.run(w.id, "상품 추가: 식품 / 곶감 세트 / 공급사 B농원 / 판매가 45,000", today=TODAY)
    ids = [x.candidate_id for x in w.manual]
    out = c.review(w.id, picked=[ids[1]], build=True, today=TODAY)       # 고른 상품으로 첫 내부 검토본
    assert w.picked == [ids[1]] and w.stage == "internal"
    assert [e.candidate.candidate_id for e in c._prop_evals(w)] == [ids[1]]
    todo = next(b for b in out["blocks"] if b["type"] == "review")["todos"]
    assert any(t["key"] == "제안사명" for t in todo)
    c.review(w.id, fills={"제안사명": "트렌드가이드"}, today=TODAY)
    assert w.fills["제안사명"] == "트렌드가이드"
    c.run(w.id, "채우기: 담당자 = 홍길동", today=TODAY)
    assert w.fills["담당자"] == "홍길동"
    out = c.review(w.id, submit=True, today=TODAY)
    assert w.stage == "submitted" and {i["mode"] for i in next(b for b in out["blocks"] if b["type"] == "docs")["items"]} == {"internal", "external"}


def test_pick_command_and_auto(con):
    c, w = con
    out = c.run(w.id, "공급사·상품 고르기", today=TODAY)
    assert out["action"] == "pick" and "review" in kinds(out)
    w.picked = ["x"]
    c.run(w.id, "자동 선택", today=TODAY)
    assert w.picked == []


# ── 저장 (2026-11-28) ─────────────────────────────────────────
@pytest.fixture
def store(monkeypatch, tmp_path):
    """후보 저장소 + 작업 저장 폴더를 임시로."""
    saved: dict = {}
    from app.admin.b2b import evidence

    monkeypatch.setattr(evidence, "upsert_candidate", lambda c: saved.__setitem__(c.candidate_id, c))
    monkeypatch.setattr(evidence, "delete_candidate",
                        lambda cid: saved.pop(cid, None) is not None if saved.get(cid) and saved[cid].source == "manual" else False)
    monkeypatch.setattr(evidence, "all_candidates", lambda: list(saved.values()))
    monkeypatch.setattr(proposal_review, "ws_dir", lambda: tmp_path)
    monkeypatch.setattr(C.proposal_ai, "enabled", lambda: False)
    monkeypatch.setattr(C.trends, "analyze", lambda today=None: None)
    monkeypatch.setattr(C.proposal_export, "to_pdfs", lambda jobs, fb=None: {})
    monkeypatch.setattr(C.proposal, "load_profile", lambda: {})
    return saved


def fresh():
    c = C.Console.__new__(C.Console)
    c.ws = {}
    return c


def test_manual_product_is_saved_and_seen_by_other_workspaces(store):
    c = fresh()
    w = c.workspace(None)
    w.req = REQ
    w.evals = c._evaluate(w, REQ, TODAY)
    c.run(w.id, "상품 추가: 식품 / 곶감 세트 / 공급사 B농원 / 판매가 45,000", today=TODAY)
    assert len(store) == 1 and next(iter(store.values())).source == "manual"
    w2 = c.workspace(None)                                  # 다른 작업
    w2.req = REQ
    w2.evals = c._evaluate(w2, REQ, TODAY)
    rows = c._pick_block(w2)["rows"]
    assert any(r["name"] == "곶감 세트" and r["manual"] for r in rows)
    c.run(w.id, "상품 빼기: 곶감", today=TODAY)              # 이 제안서에서만 빼기 → 저장 자료는 그대로
    assert len(store) == 1
    c.run(w.id, "상품 삭제: 곶감", today=TODAY)              # 저장 자료 삭제
    assert store == {}


def test_workspace_survives_restart(store):
    c = fresh()
    w = c.workspace(None)
    w.req, w.bid_id = REQ, "T-1"
    w.evals = c._evaluate(w, REQ, TODAY)
    c.run(w.id, "상품 추가: 식품 / 한우 세트 / 공급사 A축산 / 판매가 55,000 / 매입가 38,000", today=TODAY)
    cid = next(iter(store))
    c.review(w.id, picked=[cid], fills={"담당자": "홍길동"}, build=True, today=TODAY)
    assert w.stage == "internal"
    listed = proposal_review.list_ws()
    assert listed[0]["id"] == w.id and listed[0]["stage"] == "internal" and listed[0]["picked"] == 1
    c2 = fresh()                                            # 서버 재시작
    w2 = c2.workspace(w.id)
    assert w2.req.title == REQ.title and w2.picked == [cid] and w2.fills == {"담당자": "홍길동"} and w2.stage == "internal"
    assert [x.name for x in w2.manual] == ["한우 세트"]
    out = c2.run(w.id, "작업 이어서 하기", today=TODAY)
    assert out["action"] == "resume" and any(b["type"] == "review" for b in out["blocks"])


def test_bad_workspace_ids_are_not_loaded(store):
    assert proposal_review.load_ws("../etc/passwd") is None
