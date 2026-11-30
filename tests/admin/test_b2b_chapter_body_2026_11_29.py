"""2026-11-29 장마다 본문 — 미리보기 · AI 로 다른 본문 · 담당자가 고친 본문(PPTX) 올리기."""
import io

import pytest

from app.admin.b2b import proposal_chapter_body as CB
from app.admin.b2b import proposal_outline as O


def _pptx(texts: list[str]) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for t in texts:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tb = s.shapes.add_textbox(Inches(1), Inches(1.5), Inches(8), Inches(1))
        tb.text_frame.text = t
        tb.text_frame.paragraphs[0].runs[0].font.size = Pt(28)
        rows = s.shapes.add_table(2, 2, Inches(1), Inches(3), Inches(6), Inches(1)).table
        rows.cell(0, 0).text, rows.cell(0, 1).text = "항목", "내용"
        rows.cell(1, 0).text, rows.cell(1, 1).text = "배송", "개별 배송"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def test_guard_numbers_only_keeps_known_figures():
    ctx = "임직원 1,200명, 1인 50,000원"
    out = CB.guard_numbers("1,200명에게 50,000원 상당 · 납품 3일 · 실적 120건", ctx)
    assert "1,200명" in out and "50,000원" in out and "[확인 필요: 3일]" in out and "[확인 필요: 120건]" in out


def test_regenerate_cleans_ai_output():
    data = {"elements": [{"kind": "para", "text": "선물로 기관 메시지를 남깁니다."},
                         {"kind": "bullets", "items": ["가치: 1인 9만원 상당", "포장: 로고 박스"]},
                         {"kind": "table", "headers": ["일정", "내용"], "rows": [["1주", "시안"], ["2주", "양산"]]},
                         {"kind": "chart"}], "note": "카드 + 타임라인"}
    els, note = CB.regenerate({"title": "제작과 포장"}, "예산 1인 50,000원", call=lambda s, u: data)
    assert [e.kind for e in els] == ["para", "bullets", "table"] and note == "카드 + 타임라인"
    assert "[확인 필요: 9만원]" in els[1].items[0]
    assert CB.regenerate({"title": "x"}, "", call=lambda s, u: {"elements": []})[0] == []


def test_upload_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(CB, "store_dir", lambda: tmp_path)
    token, slides = CB.save_upload(_pptx(["고친 배송 계획", "고친 검수 절차"]), "고친본.pptx")
    assert len(slides) == 2 and slides[0]["title"] == "고친 배송 계획"
    assert any(s["type"] == "table" for s in slides[1]["shapes"])
    assert CB.upload_slide(f"up:{token}:2")["title"] == "고친 검수 절차"
    assert CB.upload_slide(f"up:{token}:9") is None and CB.upload_slide("up:../x:1") is None
    with pytest.raises(ValueError):
        CB.save_upload(b"not a pptx", "x.pptx")


def test_outline_keeps_ai_and_upload_and_compose(tmp_path, monkeypatch):
    from app.admin.b2b import proposal_deck as D

    monkeypatch.setattr(CB, "store_dir", lambda: tmp_path)
    token, _ = CB.save_upload(_pptx(["올린 장 제목"]), "a.pptx")
    ol = O.clean_outline([
        {"title": "사업 이해", "ids": ["summary"], "body": "ai",
         "ai": [{"kind": "para", "text": "AI 가 새로 쓴 문단"}, {"kind": "nope"}]},
        {"title": "배송", "ids": ["delivery"], "body": "upload", "up": [f"up:{token}:1", "up:bad:1"]},
        {"title": "검수", "ids": ["delivery"], "body": "upload"},        # 올린 것이 없으면 Claude 본문으로
    ])
    assert ol[0]["body"] == "ai" and len(ol[0]["ai"]) == 1
    assert ol[1]["up"] == [f"up:{token}:1"] and ol[2]["body"] == "claude"
    p = D.sample(occasion="general", outline=ol)
    secs = [s for s in p.sections if not s.internal_only]
    assert secs[0].elements[0].text == "AI 가 새로 쓴 문단" and not secs[0].gpt
    assert secs[1].gpt == [f"up:{token}:1"] and secs[1].body == "gpt"
    from app.admin.b2b import proposal_templates as T

    html = D.render(p, T.for_occasion("general"), D.SAMPLE_MARKET)
    assert "AI 가 새로 쓴 문단" in html and "올린 장 제목" in html


def test_console_chapter_preview_and_regen(monkeypatch):
    from app.admin.b2b import bid_qa
    from app.admin.b2b import console as C

    con = C.Console()
    ch = {"title": "사업 이해", "desc": "목적", "ids": ["summary"], "kind": "occasion"}
    html, start = con.chapter_preview(None, ch, "claude", occasion="birthday")
    assert "사업 이해" in html and start >= 3
    monkeypatch.setattr(bid_qa, "_talk_model", lambda s, u: {"elements": [{"kind": "para", "text": "새 관점의 개요"}], "note": "n"})
    r = con.chapter_regen(None, ch, "카드로", occasion="birthday")
    assert r["ok"] and r["chapter"]["body"] == "ai" and r["chapter"]["ai"][0]["text"] == "새 관점의 개요"
    monkeypatch.setattr(bid_qa, "_talk_model", lambda s, u: None)
    assert not con.chapter_regen(None, ch, occasion="birthday")["ok"]


def test_routes(admin_client=None):
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.post("/admin/b2b/api/chapter/preview", json={"chapter": {"title": "x"}}).status_code in (401, 403)
