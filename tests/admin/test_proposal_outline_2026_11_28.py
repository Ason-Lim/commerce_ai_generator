"""2026-11-28 공고 성격별 목차(12종) · 제안 특징(여러 개) · 목차 편집 · 템플릿에 맞춘 본문 색 · 마지막 장."""

from __future__ import annotations

from datetime import date

import pytest

from app.admin.b2b import proposal, proposal_deck as D, proposal_forms as F, proposal_outline as PO
from app.admin.b2b import proposal_templates as T
from app.admin.b2b.models import BidRequirement, CategoryNeed

REQ = BidRequirement(bid_id="G2B-T", agency="예시기관", title="예시기관 임직원 선물", headcount=300, budget_per_person=50000,
                     categories=[CategoryNeed(name="식품", count=1)], delivery_business_days=5)
TWELVE = ["seollal", "chuseok", "general", "anniversary", "retirement", "birthday", "newcomer", "promo",
          "longservice", "award", "client", "sustainable"]


def _build(occ, form=None, outline=None):
    return proposal.build(REQ, [], profile={}, mode="external", today=date(2026, 11, 28), form=form, occasion=occ,
                          outline=outline)


@pytest.mark.parametrize("oid", TWELVE)
def test_each_template_uses_its_own_toc(oid):
    p = _build(oid, "summary")                                   # 요약형: 더하는 장 없음 → 템플릿 목차 그대로
    want = [t for t, _, _ in PO.TOC[oid]["chapters"]]
    got = [s.title.split(". ", 1)[1] for s in p.sections if not s.internal_only]
    assert got == want
    assert all(s.desc for s in p.sections if not s.internal_only)
    assert p.facts["toc_head"]["subtitle"] == PO.TOC[oid]["subtitle"]


def test_features_add_characteristic_chapters():
    p = _build("seollal", "unit_price,tg_delivery")
    t = [s.title.split(". ", 1)[1] for s in p.sections if not s.internal_only]
    assert t[0] == "사업 이해와 제안 개요" and t[1] == "단가 제안"            # 조달 단가형: 단가가 2번째
    for name in ("도착일 역산 공정표", "출고 전후의 확인 단계", "기한 내 도착 위험 대응", "배송 예외 보고서 견본", "규격·납품 조건 대응"):
        assert name in t
    assert t[-1] == "수행 계획과 가격"                                        # 마지막은 템플릿 목차의 마지막 장
    assert len(t) == len(set(t))
    fm = F.get("unit_price,tg_delivery")
    assert fm.id == "unit_price,tg_delivery" and fm.extra and not fm.market


def test_feature_pulls_chapter_out_of_template_toc():
    p = _build("chuseok", "tg_delivery")
    secs = {s.id: s for s in p.sections}
    assert secs["backward"].title.endswith("도착일 역산 공정표")
    assert not any(e.text == "■ 도착일 역산 공정표" for s in p.sections for e in s.elements if e.text)


def test_editable_outline_rename_reorder_remove_add():
    base = PO.default_outline("birthday", [])
    ed = [dict(base[1], title="생일 선물 라인업"), base[0], *base[2:-2], base[-1],
          {"title": "축하 카드 문구", "desc": "카드·메시지", "ids": [], "kind": "custom"}]
    p = _build("birthday", None, ed)
    t = [s.title for s in p.sections if not s.internal_only]
    assert t[0] == "1. 생일 선물 라인업" and t[1].endswith("사업 이해와 운영 기준") and t[-1] == f"{len(ed)}. 축하 카드 문구"
    custom = p.sections[len(ed) - 1]
    assert any("[확인 필요" in (e.text or "") for e in custom.elements)
    assert PO.clean_outline([{"title": "", "ids": []}, {"title": "x" * 99, "ids": ["bad id!", "price"]}]) == \
        [{"title": "x" * 40, "desc": "", "ids": ["price"], "body": "claude", "kind": "occasion"}]   # 2026-11-29 장마다 본문 종류를 항상 적음


def test_no_occasion_keeps_old_forms():
    p = _build(None, "tg_eval")
    assert p.sections[2].title == "3. 평가항목별 제안과 증빙" and p.facts["outline"] is None


def test_template_color_and_kicker_and_closing(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    t = T.for_occasion("chuseok")
    assert t.palette.primary == "#24365B" and t.palette.bg == "#FAFBFE" and T.get("occ_chuseok").palette.primary == "#24365B"
    p = D.sample(occasion="chuseok", form="tg_delivery", cover_style="claude")
    html = D.render(p, t)
    assert "추석 명절" in html and "감사합니다." in html and "좋은 상품으로 보답하겠습니다." in html and 'class="cover gcv ccv"' in html
    from pptx import Presentation

    from app.admin.b2b import proposal_export as X

    prs = Presentation(X.to_pptx(p, tmp_path / "c.pptx", t))
    last = prs.slides[len(prs.slides) - 1]
    txt = " ".join(sh.text_frame.text for sh in last.shapes if sh.has_text_frame)
    assert "감사합니다." in txt and sum(sh.shape_type == 13 for sh in last.shapes) == 2


def test_console_review_outline_edit(monkeypatch):
    from app.admin.b2b import console as C

    c = C.Console.__new__(C.Console)
    c.ws = {}
    monkeypatch.setattr(C.proposal_review, "save_ws", lambda w: None)
    w = c.workspace(None)
    w.req, w.occasion_id = REQ, "award"
    info = c._outline_info(w)
    assert [x["title"] for x in info["outline"]][0] == "포상 목적과 사업 이해" and not info["outline_edited"]
    assert any(x["id"] == "packaging" for x in info["outline_lib"])
    monkeypatch.setattr(c, "_after_review_change", lambda w, today, note: [{"type": "notice", "md": note}])
    out = c.review(w.id, outline=[{"title": "새 1장", "ids": ["summary"]}], _blocks_only=True)
    assert "목차를 고쳤어요" in out[0]["md"] and w.outline[0]["title"] == "새 1장"
    out = c.review(w.id, reset_outline=True, _blocks_only=True)
    assert w.outline is None and "기본 목차" in out[0]["md"]


# 2026-11-28 본문 선택 (사용자: '목차에 따라 본문마다 지피티와 클로드가 제공한 본문을 선택')
def test_body_mode_of_reads_token():
    from app.admin.b2b import proposal_outline as O

    assert O.body_mode_of("presentation,unit_price,body:gpt") == "gpt"
    assert O.body_mode_of("presentation,body:both") == "both"
    assert O.body_mode_of("presentation") == "claude"
    assert O.body_mode_of("body:nope") == "claude"


def test_gpt_body_keeps_every_chapter_filled():
    """본문 모드를 바꿔도 2장 이후 장이 비지 않는다 (compose 변수 겹침 회귀)."""
    from app.admin.b2b import proposal_deck as D

    for mode in ("claude", "gpt", "both"):
        p = D.sample(occasion="seollal", form=f"presentation,unit_price,body:{mode}")
        secs = [s for s in p.sections if not s.internal_only]
        assert len(secs) >= 6, mode
        assert all(s.elements or s.gpt for s in secs), [(s.id, mode) for s in secs if not (s.elements or s.gpt)]
        if mode == "claude":
            assert not any(s.gpt for s in secs)
        else:
            assert any(s.gpt and s.body == mode for s in secs)


def test_per_chapter_body_choice_survives_clean_outline():
    from app.admin.b2b import proposal_outline as O

    ol = O.default_outline("birthday", [], "claude")
    with_refs = [c for c in ol if c.get("gpt")]
    assert with_refs, "생일 템플릿에 GPT 본문이 있는 장"
    with_refs[0]["body"] = "gpt"
    cleaned = O.clean_outline(ol)
    hit = next(c for c in cleaned if c["title"] == with_refs[0]["title"])
    assert hit["body"] == "gpt" and hit["gpt"] == with_refs[0]["gpt"]


def test_tgbody_fill_marks_unknown_numbers():
    from app.admin.b2b import proposal_tgbody as T

    out = T.fill("[대상 인원] · [모르는 값]", {"headcount": 1200})
    assert "1,200명" in out and "[확인 필요: 모르는 값]" in out
    assert "[확인 필요" in T.fill("가상 예시 수치", {})
    assert T.refs_for("birthday", 1)


def test_gpt_body_slides_in_deck_and_pptx(tmp_path):
    from app.admin.b2b import proposal_deck as D
    from app.admin.b2b import proposal_export as X
    from app.admin.b2b import proposal_templates as T

    p = D.sample(occasion="birthday", form="presentation,body:gpt")
    html = D.render(p, T.for_occasion("birthday"), D.SAMPLE_MARKET)
    assert 'class="slide' in html and "tg" in html
    out = tmp_path / "b.pptx"
    X.to_pptx(p, out, T.for_occasion("birthday"), D.SAMPLE_MARKET)
    assert out.stat().st_size > 50_000
