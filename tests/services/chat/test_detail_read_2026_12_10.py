"""상세 이미지 글자 읽기 (2026-12-10 사용자 결정) — 보여 주기만, 저장 없음, 제휴 링크 열지 않음."""

from __future__ import annotations

import json

import pytest

from app.services.chat import detail_read as D

LABEL_TEXT = """제품명 : 통영 생굴
원산지 : 국산(경남 통영)
내용량 : 1kg x 2개
보관방법 : 0~5℃ 냉장보관
알레르기 유발물질: 굴 함유, 같은 제조시설에서 새우 제품 생산
껍데기 포함 각굴
에어프라이어 180℃ 12분 조리
"""

PAGE = (
    b'<html><img src="https://image.coupangcdn.com/logo.png">'
    b'<img data-src="https://thumbnail.coupangcdn.com/retail/images/detail1.jpg">'
    b'<img src="//image.coupangcdn.com/vendor_inventory/abc/detail2.png"></html>'
)


class Resp:
    def __init__(self, status=200, body=b"", headers=None):
        self.status_code, self.body, self.headers = status, body, headers or {}

    def iter_content(self, n):
        yield self.body


class FakeHttp:
    def __init__(self, pages):
        self.pages, self.got = pages, []

    def get(self, url, **kw):
        assert kw.get("allow_redirects") is False
        self.got.append(url)
        return self.pages.get(url) or Resp(404)


def _ocr_text(text):
    return lambda path: text


@pytest.fixture(autouse=True)
def _public(monkeypatch):
    monkeypatch.setattr(D.detail_ocr, "_public_https", lambda u: u.startswith("https://"))
    monkeypatch.setattr(D.detail_ocr, "_ocr_bytes", lambda raw, ocr: ocr(None))
    monkeypatch.setenv("OCR_COUPANG_DETAIL", "on")


def test_ask_parses_number_and_field():
    assert D.ask("2번 상세 확인해 줘") == {"n": 2, "what": "상세"}
    assert D.ask("첫 번째 상품 원재료 알려줘")["n"] == 1
    assert D.ask("이 상품 상세페이지 읽어 줘")["n"] is None
    assert D.ask("굴 추천해 줘") is None
    assert D.ask("2번 살래") is None


def test_extract_fields_and_extras():
    got = dict(D.extract(LABEL_TEXT))
    assert "통영" in got["원산지"]
    assert "모두 2kg" in got["포장"]
    assert "껍데기 포함" in got["손질 형태"]
    assert "새우" in got["알레르기 표시"]
    assert "180" in got["조리 안내"]


def test_render_has_note_and_label():
    blocks = D.render(D.extract(LABEL_TEXT), "coupang", title="② 생굴", go="/go/s/k/x")
    flat = json.dumps(blocks, ensure_ascii=False)
    assert D.NOTE in flat and "읽은 값" in flat and "저장하지 않아요" in flat and "/go/s/k/x" in flat
    empty = json.dumps(D.render([], "upload"), ensure_ascii=False)
    assert "없다는 뜻은 아니에요" in empty and D.NOTE in empty


def test_coupang_uses_product_page_not_affiliate_link():
    page = "https://www.coupang.com/vp/products/123"
    http = FakeHttp(
        {
            page: Resp(body=PAGE),
            "https://thumbnail.coupangcdn.com/retail/images/detail1.jpg": Resp(body=b"img1"),
            "https://image.coupangcdn.com/vendor_inventory/abc/detail2.png": Resp(body=b"img2"),
        }
    )
    item = {"mall": "쿠팡", "url": "https://link.coupang.com/a/xyz", "pid": "123", "title": "생굴"}
    source, got = D.read_item(item, http=http, ocr=_ocr_text(LABEL_TEXT))
    assert source == "coupang" and got
    assert http.got[0] == page
    assert not any("link.coupang.com" in u for u in http.got)
    assert not any("logo" in u for u in http.got)


def test_redirect_to_affiliate_refused():
    http = FakeHttp(
        {"https://www.coupang.com/vp/products/9": Resp(302, headers={"Location": "https://link.coupang.com/re"})}
    )
    with pytest.raises(D.ReadError):
        D.read_item({"mall": "쿠팡", "url": "x", "pid": "9"}, http=http, ocr=_ocr_text(""))


def test_switch_off_and_unknown_seller(monkeypatch):
    monkeypatch.setenv("OCR_COUPANG_DETAIL", "off")
    assert D.source_of({"mall": "쿠팡", "url": "https://link.coupang.com/a"}) is None
    monkeypatch.delenv("OCR_COUPANG_DETAIL")
    from app.services.commerce import ocr_evidence

    monkeypatch.setattr(ocr_evidence, "ocr_permission", lambda m, used_external_ai=False: (m == "허락몰", "x"))
    assert D.source_of({"mall": "허락몰", "url": "https://a.example/p"}) == "partner"
    assert D.source_of({"mall": "모르는몰", "url": "https://a.example/p"}) is None
    with pytest.raises(D.ReadError):
        D.read_item({"mall": "모르는몰", "url": "https://a.example/p"}, http=FakeHttp({}), ocr=_ocr_text(""))


def test_no_pid_no_fetch():
    http = FakeHttp({})
    with pytest.raises(D.ReadError):
        D.read_item({"mall": "쿠팡", "url": "https://link.coupang.com/a"}, http=http, ocr=_ocr_text(""))
    assert http.got == []


def test_upload_size_limit():
    with pytest.raises(D.ReadError):
        D.read_upload(b"")
    assert dict(D.read_upload(b"x", ocr=_ocr_text(LABEL_TEXT)))["원산지"].startswith("국산")


def test_service_turn_shows_but_does_not_store(monkeypatch):
    from app.services.chat import service as S

    svc = S.ChatService.__new__(S.ChatService)
    committed = {}
    svc._try_commit = lambda sid, state, rev, persist: committed.update(state=state)
    svc._detail_http = FakeHttp(
        {
            "https://www.coupang.com/vp/products/77": Resp(body=PAGE),
            "https://thumbnail.coupangcdn.com/retail/images/detail1.jpg": Resp(body=b"i"),
        }
    )
    svc._detail_ocr = _ocr_text(LABEL_TEXT)
    monkeypatch.setattr(
        S.ChatService,
        "_response",
        staticmethod(lambda sid, stage, blocks, meta=None: {"stage": stage, "blocks": blocks}),
    )
    state = {
        "mode": "shopping",
        "last_items": [
            {"rank": 1, "url": "https://link.coupang.com/a/1", "title": "생굴 1kg", "mall": "쿠팡", "key": "k1"}
        ],
        "seen": [{"query": "굴", "cards": [{"key": "k1", "pid": "77", "title": "생굴 1kg", "mall": "쿠팡"}]}],
    }
    out = svc._detail_turn("sid", "1번 상세 확인해 줘", D.ask("1번 상세 확인해 줘"), state, 0, True)
    flat = json.dumps(out, ensure_ascii=False)
    assert out["stage"] == "detail_read" and "통영" in flat and D.NOTE in flat
    saved = json.dumps(committed["state"], ensure_ascii=False)
    assert "통영" not in saved and "180" not in saved  # 읽은 값은 상태에 남지 않음
    assert committed["state"]["turns"][-1]["stage"] == "detail_read"


def test_service_turn_asks_which_when_many():
    from app.services.chat import service as S

    svc = S.ChatService.__new__(S.ChatService)
    svc._try_commit = lambda *a: None
    state = {"mode": "shopping", "last_items": [{"rank": 1, "title": "a"}, {"rank": 2, "title": "b"}]}
    out = svc._detail_turn("sid", "상세 확인해 줘", {"n": None, "what": "상세"}, state, 0, False)
    assert "몇 번째" in json.dumps(out, ensure_ascii=False)


def test_upload_route_reads_and_returns_blocks(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api import chat_routes

    app = FastAPI()
    app.include_router(chat_routes.router)
    monkeypatch.setattr(D, "read_upload", lambda raw: D.extract(LABEL_TEXT))
    c = TestClient(app)
    r = c.post("/api/chat/ocr", files={"file": ("a.jpg", b"img", "image/jpeg")})
    assert r.status_code == 200 and D.NOTE in r.text and "통영" in r.text
    assert c.post("/api/chat/ocr", files={"file": ("a.txt", b"x", "text/plain")}).status_code == 415


def test_coupang_off_by_default_says_no_auto_access(monkeypatch):
    """14:29 결정: 기능만 보유 · 기본 끔 — 묻으면 먼저 '쿠팡 승인 없이 자동접근은 되지 않습니다.'"""
    from app.services.chat import service as S

    monkeypatch.delenv("OCR_COUPANG_DETAIL")
    assert D.coupang_on() is False
    svc = S.ChatService.__new__(S.ChatService)
    svc._try_commit = lambda *a: None
    http = FakeHttp({})
    svc._detail_http = http
    svc._detail_ocr = _ocr_text(LABEL_TEXT)
    state = {
        "mode": "shopping",
        "last_items": [
            {"rank": 1, "url": "https://link.coupang.com/a/1", "title": "생굴", "mall": "쿠팡", "key": "k1"}
        ],
    }
    out = svc._detail_turn("sid", "1번 상세 확인해 줘", D.ask("1번 상세 확인해 줘"), state, 0, False)
    flat = json.dumps(out, ensure_ascii=False)
    assert flat.index(D.COUPANG_BLOCKED) < flat.index(D.NOTE) and "/go/sid/k/k1" in flat
    assert http.got == []
