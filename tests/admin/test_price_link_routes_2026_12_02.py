"""2026-12-02 행사 선행 곡선·키워드 관심 이력에 도매가 (API·화면). 자료 만들기는 tests/services/trends/test_price_link_2026_12_02.py."""
from __future__ import annotations

from tests.services.trends.test_price_link_2026_12_02 import kamis  # noqa: F401
from tests.services.trends.test_forecast_events import rank_dir  # noqa: F401


def test_event_route_and_page_show_price(admin_client, rank_dir, kamis, monkeypatch):  # noqa: F811
    monkeypatch.setenv("NAVER_DAILY_RANK_DIR", str(rank_dir))
    monkeypatch.delenv("ADMIN_GUEST_TRENDS", raising=False)
    h = {"X-Access-Token": "test-token"}
    d = admin_client.get("/admin/api/trends/keyword?keyword=통영굴", headers=h).json()
    assert d["price"]["status"] == "ok" and d["price"]["item"] == "굴"
    d = admin_client.get("/admin/api/trends/keyword?keyword=대방어", headers=h).json()
    assert d["price"]["status"] == "none"
    rep = admin_client.get("/admin/api/trends/forecast/event?event=빼빼로데이&seeds=대방어&as_of=2026-01-01", headers=h).json()
    assert all("price" in r for r in rep["keywords"]) and rep["seeds_missing"][0]["keyword"] == "대방어"
    html = admin_client.get("/admin/trends", headers=h).text
    assert "도매·경매가 (행사 전 변화)" in html and "seeds_missing" in html
    # 2026-12-02 화면 나누기: 시세 그래프는 공통 JS(키워드 상세 화면이 그림)로 옮김
    js = admin_client.get("/admin/static/trends_common.js").text
    assert "function priceChart(series,pr)" in js
