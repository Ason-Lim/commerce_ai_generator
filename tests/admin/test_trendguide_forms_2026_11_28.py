"""trendguide 제안서 템플릿 6종 융합 (2026-11-28 사용자 자료 trendguide 01~06).

색 템플릿 6종 · 유형별 양식 6종 · 자료에만 있던 장(조직·증빙·정산·역산 공정표 등) · 분기도 도형."""

from __future__ import annotations

import re
from datetime import date

import pytest

from app.admin.b2b import design_assets, proposal, proposal_chapters, proposal_deck, proposal_forms
from app.admin.b2b import proposal_templates as T
from app.admin.b2b.models import BidRequirement, CategoryNeed
from app.admin.b2b.proposal import Element

TG = ["tg_eval", "tg_budget", "tg_choice", "tg_delivery", "tg_quality", "tg_package"]
REQ = BidRequirement(bid_id="G2B-TEST", title="테스트 기념품 구매", agency="테스트기관", headcount=500,
                     budget_per_person=50000, vat_included=True, delivery_business_days=3,
                     categories=[CategoryNeed(name="식품", count=2), CategoryNeed(name="생활용품", count=1)])  # fmt: skip


def build(form, mode="external", profile=None):
    return proposal.build(REQ, [], profile=profile or {}, mode=mode, today=date(2026, 11, 28), form=form)


def test_six_color_templates_from_trendguide_decks():
    ts = {t.id: t for t in T.list_all()}
    assert all(i in ts for i in TG)
    t = ts["tg_delivery"]
    assert t.builtin and t.cover == "minimal" and not t.motion
    assert t.palette.primary == "#2D4F69" and t.palette.ink == "#182C29" and t.palette.bg == "#FAFBFD"
    assert T.find_in_text("trendguide 와인으로 제안서").id == "tg_package"


@pytest.mark.parametrize("fid", TG)
def test_each_trendguide_form_builds_in_its_order(fid):
    f = proposal_forms.get(fid)
    assert f.group == "trendguide" and f.template == fid
    for mode in ("external", "internal"):
        p = build(fid, mode)
        body = [s for s in p.sections if not s.internal_only]
        expected = [i for i in f.order if i not in ("evaluation", "strategy", "operations", "schedule", "questions")]
        assert [s.id for s in body] == expected
        assert [int(s.title.split(".")[0]) for s in body] == list(range(1, len(body) + 1))
        assert not any(c.startswith("@") for s in p.sections for e in s.elements for r in e.rows for c in r)
        if mode == "internal":
            assert p.sections[-1].internal_only


def test_doc_map_points_to_final_chapter_titles():
    p = build("tg_eval")
    doc = next(s for s in p.sections if s.id == "docmap")
    names = {re.sub(r"^\d+\.\s*", "", s.title) for s in p.sections}
    assert all(r[1] in names for r in doc.elements[0].rows)
    assert any(r[1] == "요구사항·규격 대응표" for r in doc.elements[0].rows)


def test_new_chapters_do_not_invent_facts():
    p = build("tg_eval", profile={})
    ev = next(s for s in p.sections if s.id == "evidence").elements[0]
    assert "[확인 필요: 실제 실적만 기재]" in ev.rows[0][1]
    org = next(s for s in p.sections if s.id == "org").elements[0]
    assert all("[확인 필요" in r[3] for r in org.rows)
    req = REQ.model_copy(update={"delivery_business_days": None})
    back = proposal_chapters.build(["backward"], req, [], profile={}, mode="external")[0]
    assert back.elements[0].rows[0][0].startswith("[확인 필요")


def test_backward_schedule_counts_from_delivery_days():
    back = proposal_chapters.build(["backward"], REQ, [], profile={}, mode="external")[0].elements[0]
    assert [r[0] for r in back.rows] == ["D-6", "D-4", "D-3", "D-1", "D"]
    assert proposal_deck.layout_of(back, "backward") in ("path", "path_long")


def test_branch_figure_in_html_and_pptx(tmp_path):
    e = Element(kind="table", headers=proposal_chapters.BRANCH_HEAD,
                rows=[["지연 감지", "회복 가능", "추가 출고"], ["지연 감지", "회복 곤란", "승인 후 대체"]])
    assert proposal_deck.layout_of(e, "late_risk") == "branch"
    g = proposal_deck.branch_geom(e)
    assert g["n"] == 2 and 160 < g["h"] < 458
    p = proposal_deck.sample(form="tg_delivery")
    html = proposal_deck.render(p, T.get("tg_delivery"))
    assert 'class="branch"' in html and "DELAY RESPONSE" in html
    from app.admin.b2b import proposal_export as X

    out = X.to_pptx(p, tmp_path / "d.pptx", T.get("tg_delivery"))
    assert out.exists() and out.stat().st_size > 10_000


def test_new_chapters_have_icon_words_and_kickers():
    for sid in proposal_chapters.CHAPTERS:
        assert design_assets.section_words(sid), sid
        assert proposal_deck.KICKER.get(sid), sid


def test_outline_and_text_detection():
    o = proposal_forms.outline(proposal_forms.get("tg_delivery"))
    assert [c["title"] for c in o][:3] == ["제안 요약", "도착 기한과 물류 조건", "도착일 역산 공정표"]
    assert proposal_forms.find_in_text("납기·배송 관리형으로 제안서 만들어줘").id == "tg_delivery"
    assert proposal_forms.find_in_text("기념품형 제안서").id == "tg_package"


def test_icards_never_mix_icons_and_numbers():
    assert proposal_deck.all_or_none([{"a": 1}, None, {"b": 2}]) == [None, None, None]
