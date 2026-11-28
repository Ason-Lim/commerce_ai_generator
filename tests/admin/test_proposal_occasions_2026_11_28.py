"""공고 성격별 표지 12종·목차 (2026-11-28 사용자 — 설·추석·임직원 기념품·창립·퇴직·생일·신규 입사·홍보용 등)."""

from __future__ import annotations

from datetime import date

import pytest

from app.admin.b2b import proposal, proposal_deck, proposal_forms
from app.admin.b2b import proposal_occasions as O
from app.admin.b2b import proposal_templates as T
from app.admin.b2b.models import BidRequirement, CategoryNeed

REQ = BidRequirement(bid_id="T-1", title="2027년 설 명절 임직원 선물 구매", agency="테스트기관", headcount=500,
                     budget_per_person=50000, vat_included=True, delivery_business_days=3,
                     categories=[CategoryNeed(name="식품", count=2)])  # fmt: skip


def test_twelve_occasions_with_distinct_designs_and_gpt_types():
    assert len(O.CLAUDE_IDS) == 12 and len(O.GPT) == 12 and len(O.OCCASIONS) == 14     # Claude 12 + GPT 12 (성격 14)
    claude = [O.BY_ID[i] for i in O.CLAUDE_IDS]
    assert len({(o.layout, o.base) for o in claude}) == 12                 # 배치·색 조합이 모두 다름
    assert {o.layout for o in O.OCCASIONS} == {"full", "panel", "frame", "band"}
    tg = {f.id for f in proposal_forms.list_all() if f.group == "trendguide"}
    assert all(o.form in tg for o in O.OCCASIONS if o.id != "general")    # 추천 양식은 trendguide 유형
    assert O.BY_ID["general"].form == "presentation"                      # 2026-11-28 2차: 평가 공고 여부는 공고 종류가 정한다
    for o in O.OCCASIONS:
        assert len(o.concept) == 4 and all(":" in x for x in o.concept)
        hi = O.highlight(o)
        assert o.layout != "full" or O.contrast(hi, o.base) >= 3.0         # 전면 색 표지의 강조 글자가 보이게


@pytest.mark.parametrize("title, oid", [
    ("2027년 설 명절 임직원 선물 구매", "seollal"), ("추석 맞이 직원 선물", "chuseok"), ("창립 50주년 기념품 제작", "anniversary"),
    ("정년퇴직자 기념품 구매", "retirement"), ("임직원 생일 선물 연간 단가계약", "birthday"),
    ("2027년 신규임용교원 기념품", "newcomer"), ("기관 홍보용 기념품 제작", "promo"), ("장기근속 기념 순금 메달", "longservice"),
    ("연말 송년 선물", "yearend"), ("가정의 달 가족 선물", "family"), ("우수직원 포상 기념품", "award"),
    ("임직원 기념품 구매", "general"), ("설치 공사 용역", "general"), ("설계 용역 기념품", "general"),
    ("VIP 고객 감사 선물", "client"), ("지역 특산물 친환경 선물", "sustainable"),
])
def test_detect(title, oid):
    assert O.detect(title).id == oid


def test_find_in_text_needs_cover_word():
    assert O.find_in_text("추석 표지로 제안서 다시 만들어줘").id == "chuseok"
    assert O.find_in_text("표지 창립기념일") .id == "anniversary"
    assert O.find_in_text("추석 선물 분석해줘") is None


def test_art_is_drawn_once(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    p = O.art_path("seollal")
    assert p and p.exists() and p.stat().st_size > 2_000
    from PIL import Image

    with Image.open(p) as im:
        assert im.mode == "RGBA" and im.size == (O.SIZE, O.SIZE) and im.getpixel((2, 2))[3] == 0   # 투명 바탕


def test_concept_chapter_after_summary_in_any_form():
    for fid in ("presentation", "tg_delivery", "summary", "unit_price"):
        p = proposal.build(REQ, [], profile={}, mode="external", today=date(2026, 11, 28), form=fid, occasion="seollal")
        ids = [s.id for s in p.sections]
        # 2026-11-28 공고 성격별 목차: 1장은 템플릿 목차 첫 장, 선물 콘셉트는 '선물세트 구성' 장 안에
        assert ids[0] == "summary" and p.sections[0].title == "1. 사업 이해와 제안 개요", fid
        gift = next(s for s in p.sections if s.title.endswith("선물세트 구성"))
        assert any("설 명절" in " ".join(e.items) for e in gift.elements if e.items), fid
        assert p.subtitle.startswith("설 명절 임직원 선물 공급 제안서")
        assert p.facts["occasion"]["layout"] == "full"


def test_auto_form_resolves_to_occasion_type():
    assert proposal_forms.resolve("auto", "seollal").id == "tg_delivery"
    assert proposal_forms.resolve(None, "birthday").id == "tg_choice"
    assert proposal_forms.resolve("public", "seollal").id == "public"
    assert proposal_forms.resolve("auto", None).id == "presentation"
    assert O.occasion_outline(O.BY_ID["seollal"])[:3] == ["제안 요약", "설 명절 선물 콘셉트", "도착 기한과 물류 조건"]


def test_cover_renders_in_html_and_pptx(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    for oid in ("seollal", "anniversary", "birthday", "general"):
        p = proposal_deck.sample(occasion=oid)
        html = proposal_deck.render(p, T.get("modern_magenta"))
        lay = O.BY_ID[oid].layout
        assert f"oc-{lay}" in html and O.BY_ID[oid].eyebrow in html and O.BY_ID[oid].tagline in html
        assert O.BY_ID[oid].name in html                                    # 장 머리 '1 — 설 명절' (2026-11-28 템플릿 본문)
    from app.admin.b2b import proposal_export as X

    out = X.to_pptx(proposal_deck.sample(occasion="award"), tmp_path / "a.pptx", T.get("modern_magenta"))
    from pptx import Presentation

    texts = " ".join(sh.text_frame.text for sh in Presentation(out).slides[0].shapes if sh.has_text_frame)
    assert "EXCELLENCE AWARD" in texts and "우수직원 포상" in texts


def test_console_detects_occasion(monkeypatch):
    from app.admin.b2b import console as C

    c = C.Console.__new__(C.Console)
    c.ws = {}
    w = c.workspace(None)
    w.req = REQ
    assert c._occasion(w).id == "seollal"
    w.occasion_id = "award"
    assert c._occasion(w).id == "award"



# ── 24종 (Claude 12 · GPT 12) · 로고 (2026-11-28) ─────────────────────────
@pytest.fixture
def gpt_dir(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    d = tmp_path / "proposal_assets" / "_occasion_gpt"
    d.mkdir(parents=True)
    for oid in O.GPT:
        Image.new("RGB", (320, 180), (20, 30, 60) if oid in O.DARK_LOGO_BG else (230, 225, 215)).save(d / f"{oid}.jpg")
    return d


def test_parse_choice_and_styles(gpt_dir):
    assert O.parse_choice("seollal@gpt") == ("seollal", "gpt")
    assert O.parse_choice("@gpt") == (None, "gpt") and O.parse_choice("") == (None, None)
    assert O.parse_choice("없는@gpt") == (None, "gpt")
    assert O.styles("seollal") == ["claude", "gpt"] and O.styles("yearend") == ["claude"] and O.styles("client") == ["claude", "gpt"]
    assert O.pick_style("yearend", "gpt") == "claude" and O.pick_style("client", None) == "claude"
    assert O.pick_style("client", "gpt") == "gpt"


def test_gpt_cover_html_and_pptx(gpt_dir, tmp_path):
    p = proposal_deck.sample(occasion="chuseok", cover_style="gpt")
    g = p.facts["occasion"]["gpt"]
    assert g["align"] == "right" and g["dark_logo_bg"] and g["bg"].endswith("chuseok.jpg")
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="cover gcv"' in html and "CHUSEOK GIFT" in html and 'class="glogo"' in html
    from app.admin.b2b import proposal_export as X
    from pptx import Presentation

    out = X.to_pptx(p, tmp_path / "g.pptx", T.get("modern_magenta"))
    pics = [sh for sh in Presentation(out).slides[0].shapes if sh.shape_type == 13]
    assert len(pics) == 2                                                  # 배경 + 로고 (흰 상자 없음)
    light = T.DEFAULT_LOGO_LIGHT.read_bytes()
    assert any(sh.image.blob == light for sh in pics)                      # 어두운 배경 → 밝은 로고


def test_logo_follows_background():
    t = T.get("modern_magenta")
    assert T.logo_for(t, dark_bg=True) == T.DEFAULT_LOGO_LIGHT and T.logo_for(t) == T.DEFAULT_LOGO
    assert T.DEFAULT_LOGO_LIGHT.exists()


def test_claude_full_cover_uses_light_logo_without_box(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    p = proposal_deck.sample(occasion="yearend", cover_style="claude")     # 도형 표지 (전면 색)
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="clogo lgt' in html
    from app.admin.b2b import proposal_export as X
    from pptx import Presentation

    s0 = Presentation(X.to_pptx(p, tmp_path / "c.pptx", T.get("modern_magenta"))).slides[0]
    blobs = [sh.image.blob for sh in s0.shapes if sh.shape_type == 13]
    assert T.DEFAULT_LOGO_LIGHT.read_bytes() in blobs
    white = [sh for sh in s0.shapes if sh.shape_type == 1 and sh.fill.type == 1 and str(sh.fill.fore_color.rgb) == "FFFFFF"
             and sh.width < 3_000_000]
    assert not white                                                       # 로고 뒤 흰 상자 없음


def test_console_cover_choice(gpt_dir):
    from app.admin.b2b import console as C

    c = C.Console.__new__(C.Console)
    c.ws = {}
    w = c.workspace(None)
    w.occasion_id, w.cover_style = O.parse_choice("award@gpt")
    assert c._occasion(w).id == "award" and O.pick_style("award", w.cover_style) == "gpt"


# ── 2026-11-28 2차: Claude 표지 12종을 GPT 표지처럼 전면 일러스트로 ──────────────────
def test_claude_art_twelve_ids_match_user_list():
    from app.admin.b2b import proposal_cover_art as A

    assert O.CLAUDE_IDS == ["seollal", "chuseok", "general", "anniversary", "retirement", "birthday", "newcomer",
                            "promo", "longservice", "award", "client", "sustainable"]
    assert set(A.SPEC) == set(O.CLAUDE_IDS) and "yearend" not in A.SPEC and "family" not in A.SPEC
    for oid, sp in A.SPEC.items():
        assert {"x", "y", "w", "align", "color", "size", "meta", "dark_logo_bg"} <= set(sp), oid
    assert all(o["claude_art"] == (o["id"] in O.CLAUDE_IDS) for o in map(O.public, O.OCCASIONS))


def test_claude_art_draws_full_bleed():
    from app.admin.b2b import proposal_cover_art as A

    for oid in ("seollal", "sustainable"):
        im = A.draw(oid)
        assert im.size == (1280, 720)
        assert len(im.resize((32, 18)).getcolors(1000) or []) > 20                  # 단색이 아니라 그림


def test_claude_art_cover_html_and_pptx(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    p = proposal_deck.sample(occasion="chuseok", cover_style="claude")
    oc = p.facts["occasion"]
    assert oc["style"] == "claude" and oc["gpt"]["bg"].endswith("chuseok_v3.jpg") and oc["gpt"]["dark_logo_bg"]
    assert (tmp_path / "proposal_assets" / "_occasion_claude" / "chuseok_v3.jpg").exists()
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="cover gcv"' in html
    from app.admin.b2b import proposal_export as X
    from pptx import Presentation

    pics = [sh for sh in Presentation(X.to_pptx(p, tmp_path / "c.pptx", T.get("modern_magenta"))).slides[0].shapes
            if sh.shape_type == 13]
    assert len(pics) == 2 and any(sh.image.blob == T.DEFAULT_LOGO_LIGHT.read_bytes() for sh in pics)


def test_yearend_family_keep_shape_cover(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    for oid in ("yearend", "family"):
        oc = proposal_deck.sample(occasion=oid, cover_style="claude").facts["occasion"]
        assert oc["style"] == "claude" and "gpt" not in oc


# ── 2026-11-28 3차: 표지에 맞춘 목차 ──────────────────────────────────────────────
def test_toc_matches_cover_art(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    from app.admin.b2b import proposal_cover_art as A

    assert all("toc" in sp for sp in A.SPEC.values())
    p = proposal_deck.sample(occasion="seollal", cover_style="claude")
    items = proposal_deck.plan(p, None)[1].data["items"]
    a = proposal_deck.toc_art(p, len(items))
    assert a and a["color"] == A.SPEC["seollal"]["color"] and a["path"].endswith("seollal_v3.jpg")
    x0, y0, w0, bottom = A.SPEC["seollal"]["toc"]
    assert all(x0 <= x and x + a["w"] <= x0 + w0 + 1 and y + a["h"] <= bottom + 1 for x, y in a["cells"])   # 정한 자리 안
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="cover gcv tocv"' in html and "설 명절 임직원 선물세트" in html and 'class="td"' in html
    from app.admin.b2b import proposal_export as X
    from pptx import Presentation

    s1 = Presentation(X.to_pptx(p, tmp_path / "t.pptx", T.get("modern_magenta"))).slides[1]
    assert sum(sh.shape_type == 13 for sh in s1.shapes) == 2                # 표지 그림 + 로고
    texts = " ".join(sh.text_frame.text for sh in s1.shapes if sh.has_text_frame)
    assert "목차" in texts and items[0]["title"] in texts


def test_toc_plain_for_shape_cover_uses_cover_color(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    p = proposal_deck.sample(occasion="yearend", cover_style="claude")
    assert proposal_deck.toc_art(p, 5) is None
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="tocl"' in html and f'--p:{O.BY_ID["yearend"].base}' in html and 'class="cover gcv tocv"' not in html


# ── 2026-11-28 4차: Magnific 그림이 있으면 그것과 그 글자 자리 ──────────────────────
def test_magnific_art_preferred_when_present(tmp_path, monkeypatch):
    monkeypatch.setattr("app.admin.shared.config.data_dir", lambda: tmp_path)
    from PIL import Image

    from app.admin.b2b import proposal_cover_art as A

    assert set(A.SPEC_ART) == set(A.SPEC)
    d = tmp_path / "proposal_assets" / "_occasion_claude"
    d.mkdir(parents=True)
    Image.new("RGB", (1600, 900), (20, 24, 60)).save(d / "chuseok_mg1.jpg")
    p = proposal_deck.sample(occasion="chuseok", cover_style="claude")
    g = p.facts["occasion"]["gpt"]
    assert g["bg"].endswith("chuseok_mg1.jpg") and g["x"] == A.SPEC_ART["chuseok"]["x"]
    html = proposal_deck.render(p, T.get("modern_magenta"))
    assert 'class="tpanel"' in html                                         # 목차 반투명 카드
    from app.admin.b2b import proposal_export as X
    from pptx import Presentation

    s1 = Presentation(X.to_pptx(p, tmp_path / "m.pptx", T.get("modern_magenta"))).slides[1]
    assert any(sh.shape_type == 1 and b"alpha" in sh._element.xml.encode() for sh in s1.shapes)
    # 없는 성격은 코드로 그린 그림
    assert proposal_deck.sample(occasion="seollal", cover_style="claude").facts["occasion"]["gpt"]["bg"].endswith("seollal_v3.jpg")


def test_logo_positions():
    assert proposal_deck.logo_xy(None, 100) == (1110, 42) and proposal_deck.logo_xy("br", 100) == (1110, 650)
    assert proposal_deck.logo_xy((990, 482), 100) == (890, 482)
