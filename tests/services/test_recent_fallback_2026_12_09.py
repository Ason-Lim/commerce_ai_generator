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
