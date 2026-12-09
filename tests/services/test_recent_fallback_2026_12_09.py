"""2026-12-09 사용자: '최근 본 상품을 클릭하면 다시 첫 페이지로 돌아와요.'

최근 본 상품은 브라우저에 7일 남지만, 대화 카드 주소는 최근 검색 5번, '이번 주 주목' 주소는 서버 메모리 10분만
상품을 기억해 그 뒤엔 홈('/')으로 보냈다. 최근 본 상품 링크는 상품명을 ?t= 로 붙이고, 서버가 잊었으면 그 이름으로
쿠팡 검색에 보낸다(이름은 저장·기록하지 않음).
"""

from __future__ import annotations

from urllib.parse import unquote

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import chat_routes, trend_routes
from app.services.commerce import recent_fallback


def test_search_url_cleans_and_limits_title():
    assert recent_fallback.search_url(None) is None
    assert recent_fallback.search_url("   ") is None
    url = recent_fallback.search_url(" 성주 꿀참외\n 2kg ")
    assert url.startswith("https://www.coupang.com/np/search?q=") and unquote(url.split("q=")[1]) == "성주 꿀참외 2kg"
    assert len(unquote(recent_fallback.search_url("가" * 200).split("q=")[1])) == recent_fallback.MAX_LEN


class _ForgotService:
    def seen_card(self, sid, key):
        return None

    def resolve_go_key(self, sid, key):
        return None


def test_chat_card_link_forgotten_goes_to_search_not_home(monkeypatch):
    app = FastAPI()
    app.include_router(chat_routes.router)
    app.dependency_overrides[chat_routes.get_chat_service] = lambda: _ForgotService()
    c = TestClient(app, follow_redirects=False)
    path = "/go/" + "a" * 32 + "/k/0123456789ab"
    r = c.get(path, params={"t": "스페인산 올리브유"})
    assert r.status_code == 302 and unquote(r.headers["location"]).endswith("q=스페인산 올리브유")
    assert c.get(path).headers["location"] == "/"           # 이름이 없으면 예전처럼 홈 (대화 카드에서 바로 누른 경우)


def test_highlight_link_forgotten_goes_to_search_not_home():
    app = FastAPI()
    app.include_router(trend_routes.router)
    c = TestClient(app, follow_redirects=False)
    r = c.get("/home/hgo/0123456789ab", params={"t": "곶감 선물세트"})
    assert r.status_code == 302 and unquote(r.headers["location"]).endswith("q=곶감 선물세트")
    assert c.get("/home/hgo/0123456789ab").headers["location"] == "/"


# ── 2026-12-09 17:04 사용자: 쿠팡 상품은 검색 화면이 아니라 상세페이지로, 쿠팡 파트너스 링크로 ──


def test_target_prefers_partner_deeplink_to_product_detail():
    asked = []
    link = "https://link.coupang.com/a/abc123"
    assert recent_fallback.target("베트남 커피", "112882627", deeplink=lambda p: asked.append(p) or link) == link
    assert asked == ["112882627"]
    # 딥링크를 못 받아도 검색이 아니라 그 상품 상세
    assert recent_fallback.target("베트남 커피", "112882627", deeplink=lambda p: None) == \
        "https://www.coupang.com/vp/products/112882627"
    # 번호가 숫자가 아니면 쓰지 않고 이름 검색 (다른 판매처·이상한 값)
    assert recent_fallback.target("베트남 커피", "12a; x", deeplink=lambda p: link).startswith("https://www.coupang.com/np/search")
    assert recent_fallback.target(None, None) is None


def test_routes_use_partner_link_when_forgotten(monkeypatch):
    from app.services import coupang_api
    from app.services.trends import coupang_best as cb

    link = "https://link.coupang.com/a/xyz789"
    monkeypatch.setattr(coupang_api, "product_deeplink", lambda pid, timeout=5.0: link if pid == "112882627" else None)
    monkeypatch.setattr(cb, "find", lambda pid: None)
    app = FastAPI()
    app.include_router(chat_routes.router)
    app.include_router(trend_routes.router)
    app.dependency_overrides[chat_routes.get_chat_service] = lambda: _ForgotService()
    c = TestClient(app, follow_redirects=False)
    q = {"p": "112882627", "t": "콩볶는사람들 베트남 로부스타 G1 원두커피 1kg"}
    assert c.get("/go/" + "a" * 32 + "/k/0123456789ab", params=q).headers["location"] == link
    assert c.get("/home/hgo/0123456789ab", params=q).headers["location"] == link
    assert c.get("/home/go/112882627").headers["location"] == link           # 랭킹에서 빠진 쿠팡 상품도 파트너스 링크


def test_product_deeplink_rejects_non_numeric(monkeypatch):
    from app.services import coupang_api

    called = []
    monkeypatch.setattr(coupang_api, "_deeplink", lambda url, timeout: called.append(url) or None)
    assert coupang_api.product_deeplink("abc") is None and coupang_api.product_deeplink("1" * 21) is None and not called
    coupang_api.product_deeplink("112882627")
    assert called == ["https://www.coupang.com/vp/products/112882627"]
