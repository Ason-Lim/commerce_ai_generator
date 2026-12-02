"""2026-11-29 소싱 대화 — '프롬프트에서 공급사·상품을 AI 와 대화하며 찾고 제안서에 넣기'."""
from datetime import date

import pytest

from app.admin.b2b import bid_qa, sourcing_chat as S
from app.admin.b2b.models import BidRequirement, Candidate, CategoryNeed

TODAY = date(2026, 11, 29)


def _c(cid, name, price, **kw):
    return Candidate(candidate_id=cid, supplier=kw.pop("supplier", "공급사"), name=name, observed_price=price,
                     observed_date=TODAY, **kw)


@pytest.mark.parametrize("text", ["홍삼 선물세트 3만원대로 추천해줘", "건강식품 공급사 추천해줘", "공급사·상품 추천해줘",
                                  "어떤 기념품이 좋을까?", "국산 수건 세트 공급업체 찾아줘", "최적의 공급사 골라줘"])
def test_sourcing_intent(text):
    assert S.is_sourcing(text, False)


@pytest.mark.parametrize("text", ["상품 추가: 식품 / 한우 / 공급사 ○○축산", "도매꾹에서 홍삼 찾아줘", "상품 구성은 어떻게?",
                                  "핵심 포인트는?", "목록에서 상품 고르기", "공급사·상품 고르기", "입찰중 공고 보여줘"])
def test_not_sourcing(text):
    assert not S.is_sourcing(text, False)


def test_shortlist_commands():
    assert S.numbers("1번, 3번 넣어줘") == [1, 3]
    assert S.numbers("2번이랑 4번 비교해줘") == [2, 4]
    assert S.command("1,3번 제안서에 넣어줘") == "add"
    assert S.command("2번 빼줘") == "remove"
    assert S.command("1번 3번 비교해줘") == "compare"
    assert S.command("2번 자세히") == "detail"
    assert S.command("넣은 상품 보기") == "chosen"
    assert S.is_sourcing("더 저렴한 것도 찾아줘", True) and S.is_sourcing("1번 넣어줘", True)
    assert not S.is_sourcing("1번 넣어줘", False)


def test_price_range_and_keywords():
    assert S.price_range("3만원대로")[:2] == (30000, 39999)
    assert S.price_range("2~3만원")[:2] == (20000, 30000)
    assert S.price_range("5만원 이하")[:2] == (None, 50000)
    assert S.price_range("아무거나", budget=30000)[:2] == (18000, 30000)
    assert S.keywords("홍삼 선물세트 3만원대로 공급사 추천해줘") == ["홍삼", "선물세트"]
    assert S.keywords("공급사·상품 추천해줘") == []
    assert "국산" in S.prefs("국산으로 다시 찾아줘")


def test_generic_word_does_not_pull_other_items():
    hansam = _c("a", "6년근 홍삼정 선물세트", 30000)
    beef = _c("b", "한우 선물세트", 50000)
    pool, _ = S.gather(["홍삼", "선물세트"], None, stored=[hansam, beef], search=False)
    assert [c.candidate_id for c in pool] == ["a"]


def test_score_prefers_quote_and_budget_fit():
    quote = _c("q", "홍삼 세트", 30000, price_kind="supplier_quote", source="evidence_bundle")
    retail = _c("r", "홍삼 세트", 30000, price_kind="public_retail", source="market_search")
    over = _c("o", "홍삼 세트", 90000, price_kind="public_retail", source="market_search")
    sq, _ = S.score(quote, ["홍삼"], 25000, 35000)
    sr, tags = S.score(retail, ["홍삼"], 25000, 35000)
    so, tags_o = S.score(over, ["홍삼"], 25000, 35000)
    assert sq > sr > so and "가격대 맞음" in tags and "가격대 벗어남" in tags_o
    _, t = S.score(retail, [], None, None, headcount=100, decision="EXCLUDED")
    assert "공고 조건 탈락" in t


def test_ai_pick_drops_invented_ids():
    ranked = [(_c("a", "A", 1000), 1, [], None), (_c("b", "B", 2000), 1, [], None)]
    res = S.ai_pick("추천", "ctx", ranked, call=lambda s, u: {"summary": "s", "picks": [{"id": "P9"}, {"id": "P2", "why": "w"}]})
    assert [p["i"] for p in res["picks"]] == [1]
    assert S.ai_pick("추천", "ctx", ranked, call=lambda s, u: {"picks": [{"id": "P7"}]}) is None
    assert S.rule_pick(ranked)["picks"]


@pytest.fixture
def con(monkeypatch, tmp_path):
    from app.admin.b2b import console as C
    from app.admin.b2b import bids as bidstore

    monkeypatch.setattr(C, "DOCS", tmp_path)
    monkeypatch.setattr(S, "_wholesale", lambda q, today: [
        _c("dmg-dome-t1", "6년근 홍삼정 스틱 30포", 24000, supplier="한삼농원 (도매꾹)", category="건강기능식품",
           price_kind="wholesale", min_order_qty=10, source="domeggook")])
    monkeypatch.setattr(S, "_market", lambda q, req: [
        _c("mkt-t1", "홍삼 선물세트 프리미엄", 39000, supplier="네이버쇼핑", category="건강기능식품",
           price_kind="public_retail", source="market_search")])
    monkeypatch.setattr(bid_qa, "_talk_model", lambda s, u: {"summary": "예산 안 · 근거 순", "picks": [{"id": "P1", "why": "도매가", "check": "MOQ"},
                                                                                                    {"id": "P2", "why": "브랜드", "check": "견적"}],
                                                          "next": ["1번 넣어줘"]})
    c = C.Console()
    return c, bidstore


def test_conversation_add_and_remove(con):
    c, bidstore = con
    w = c.workspace(None)
    w.req = BidRequirement(title="임직원 건강 선물", headcount=100, budget_per_person=40000,
                           categories=[CategoryNeed(name="건강기능식품", count=1)])
    r = c.run(w.id, "홍삼 선물세트 3만원대로 추천해줘", today=TODAY)
    assert r["action"] == "source"
    src = next(b for b in r["blocks"] if b["type"] == "sourcing")
    assert src["rows"] and src["rows"][0]["n"] == 1 and w.shortlist
    r = c.run(w.id, "1번 2번 비교해줘", today=TODAY)
    assert any(b.get("compare") for b in r["blocks"] if b["type"] == "sourcing")
    r = c.run(w.id, "1번 9번 비교해줘", today=TODAY)          # 목록에 없는 번호 — 오류 없이 알려 준다
    assert any("9번은 지금 후보 목록에 없어요" in b.get("md", "") for b in r["blocks"])
    r = c.run(w.id, "1번 넣어줘", today=TODAY)
    first = w.shortlist[0]["cand"]["candidate_id"]
    assert w.picked == [first]
    r = c.run(w.id, "넣은 상품 보기", today=TODAY)
    assert next(b for b in r["blocks"] if b["type"] == "sourcing")["chosen_view"]
    r = c.run(w.id, "2번 빼줘", today=TODAY)                  # 넣지 않은 상품을 빼라고 하면 그렇다고 말한다
    assert any("넣지 않은 상품" in b.get("md", "") for b in r["blocks"])
    r = c.run(w.id, "1번 빼줘", today=TODAY)
    assert w.picked == []


def test_add_needs_bid(con):
    c, _ = con
    w = c.workspace(None)
    c.run(w.id, "홍삼 선물세트 추천해줘", today=TODAY)
    r = c.run(w.id, "1번 넣어줘", today=TODAY)
    assert w.picked == [] and any("공고" in b.get("md", "") for b in r["blocks"] if b["type"] == "notice")


def test_chosen_products_fill_products_chapter_without_categories():
    """공고에 품목 구성이 없어도 고른 상품이 상품 구성안 표에 들어간다."""
    from app.admin.b2b import evidence, proposal

    req = BidRequirement(title="복지몰 위탁운영")
    c1 = _c("t-1", "지역 꿀 선물세트", 30000, category="식품", source="manual", supplier="○○양봉")
    evs = evidence.evaluate_all(req, [c1], today=TODAY)
    p = proposal.build(req, evs, mode="internal", today=TODAY, chosen=True)
    prod = next(s for s in p.sections if s.id == "products")
    assert any("지역 꿀 선물세트" in str(e) for e in prod.elements)
    p2 = proposal.build(req, evs, mode="internal", today=TODAY)
    assert not any("지역 꿀 선물세트" in str(e) for e in next(s for s in p2.sections if s.id == "products").elements)


def test_proposal_uses_current_bid_without_asking(con, monkeypatch):
    """PDF: 현재 작업 공고가 있는데 '제안서 작성해줘'가 공고를 다시 고르라고 했다."""
    c, bidstore = con
    bid = bidstore.list_bids()[0]
    w = c.workspace(None)
    w.bid_id = bid.bid_id
    seen = {}
    monkeypatch.setattr(type(c), "_analyze", lambda self, w_, p, today, draft=False: seen.setdefault("p", p) and [])
    c.run(w.id, "제안서 작성해줘", today=TODAY)
    assert seen["p"].startswith(bid.bid_id)
