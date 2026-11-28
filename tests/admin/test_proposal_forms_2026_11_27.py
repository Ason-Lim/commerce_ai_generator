"""제안서 양식 (발표형·공공 제출형·조달 단가형·요약형) — 색 템플릿과 따로 고르는 장 구성 (2026-11-27 사용자)."""

from __future__ import annotations

from datetime import date

import pytest

from app.admin.b2b import proposal, proposal_deck, proposal_forms
from app.admin.b2b.bids import BidNotice
from app.admin.b2b.models import BidRequirement, CategoryNeed

REQ = BidRequirement(bid_id="G2B-TEST", title="테스트 기념품 구매", agency="테스트기관", headcount=500,
                     budget_per_person=50000, vat_included=True,
                     categories=[CategoryNeed(name="식품", count=2), CategoryNeed(name="생활용품", count=1)],
                     delivery_business_days=3)  # fmt: skip


def build(form, mode="external"):
    return proposal.build(REQ, [], profile={}, mode=mode, today=date(2026, 11, 27), form=form)


def ids(p):
    return [s.id for s in p.sections]


def test_presentation_keeps_current_order():
    assert ids(build("presentation")) == ids(build(None))


def test_public_order_and_titles():
    p = build("public")
    assert ids(p)[:3] == ["summary", "understanding", "compliance"]
    assert ids(p).index("risk") < ids(p).index("price") < ids(p).index("company")
    assert p.sections[0].title == "1. 제안 개요" and p.form == "public"
    assert [int(s.title.split(".")[0]) for s in p.sections] == list(range(1, len(p.sections) + 1))


def test_unit_price_puts_price_first_and_drops_mall():
    p = build("unit_price")
    assert ids(p)[:3] == ["summary", "price", "products"] and "mall" not in ids(p)
    assert p.sections[1].title == "2. 단가 제안"


def test_summary_is_short_and_one_page_per_section():
    p = build("summary")
    assert ids(p) == ["summary", "understanding", "products", "price", "delivery", "company"]
    slides = proposal_deck.plan(p)
    assert not any(s.cont for s in slides) and not any(s.kind in ("toc", "market") for s in slides)


def test_internal_appendices_stay_last():
    p = build("summary", mode="internal")
    assert p.sections[-1].internal_only and not any(s.internal_only for s in p.sections[:6])


def test_public_deck_has_no_glance_or_market_and_no_motion():
    p = build("public")
    kinds = [s.kind for s in proposal_deck.plan(p, {"total": 10})]
    assert "numbers" not in kinds and "market" not in kinds and "toc" in kinds
    assert 'class="deck still"' in proposal_deck.render(p)


@pytest.mark.parametrize("text, fid", [("공공 제출형으로 제안서 만들어줘", "public"), ("단가형 제안서", "unit_price"),
                                       ("요약형 제안서 작성해줘", "summary"), ("발표형으로", "presentation"),
                                       ("제안서 작성해줘", None)])
def test_find_in_text(text, fid):
    f = proposal_forms.find_in_text(text)
    assert (f.id if f else None) == fid


def test_placeholder_budget_is_not_a_total():
    """나라장터 예산 '1'원 → '예정 총액 1 원'이 제안서에 들어가던 문제."""
    assert BidRequirement(total_budget=1).total_budget is None
    assert BidNotice(bid_id="x", budget=1).budget is None
    assert BidRequirement(total_budget=91_960_000).total_budget == 91_960_000


def test_outline_lists_chapters_in_form_order():
    pub = proposal_forms.outline(proposal_forms.get("public"))
    assert [c["id"] for c in pub][:3] == ["summary", "understanding", "evaluation"] and pub[2]["ai_only"]
    assert pub[0]["title"] == "제안 개요"
    summ = proposal_forms.outline(proposal_forms.get("summary"))
    assert len(summ) == 6 and not any(c["ai_only"] for c in summ)
    pres = proposal_forms.outline(proposal_forms.get("presentation"))
    assert len(pres) == 14 and pres[-1]["id"] == "company"
