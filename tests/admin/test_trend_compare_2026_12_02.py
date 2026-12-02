"""2026-12-02 화면 나누기 3단계 — 비교 화면·API·비교 바구니."""
from __future__ import annotations

from pathlib import Path

from tests.services.trends.test_forecast_events import rank_dir  # noqa: F401

H = {"X-Access-Token": "test-token"}
WEB = Path("app/admin/web")


def test_compare_api_and_page(admin_client, rank_dir, monkeypatch):  # noqa: F811
    from app.admin import routes

    monkeypatch.setattr(routes, "guest_trends_on", lambda: False)
    monkeypatch.setattr(routes, "_compare_datalab", lambda: None)        # 외부 호출 없음
    monkeypatch.setenv("NAVER_DAILY_RANK_DIR", str(rank_dir))
    assert admin_client.get("/admin/api/trends/compare?kw=빼빼로").status_code == 401
    assert admin_client.get("/admin/api/trends/compare?kw=빼빼로", headers=H).status_code == 400   # 2개 이상
    d = admin_client.get("/admin/api/trends/compare?kw=빼빼로,빼빼로만들기&start=2025-10-20&end=2025-11-12",
                         headers=H).json()
    assert d["keywords"] == ["빼빼로", "빼빼로만들기"] and d["end"] == "2025-11-12" and d["datalab"]["status"] == "off"
    page = admin_client.get("/admin/trends/compare?kw=a,b", headers=H)
    assert page.status_code == 200 and "multiChart(" in page.text and "/admin/static/trends_common.js" in page.text


def test_basket_buttons_on_every_table():
    html = (WEB / "trends.html").read_text(encoding="utf-8")
    assert html.count("${cmpBtn(") == 5          # 급상승 · 기간 표 · 행사 표 · 다음 4주(후보 줄 · 탐색기에만 줄)
    assert "cmpBtn(KW)" in (WEB / "trend_keyword.html").read_text(encoding="utf-8")
    js = (WEB / "trends_common.js").read_text(encoding="utf-8")
    assert "e.stopPropagation()" in js and '},true);' in js               # 캡처 단계 — 담기 버튼이 행 이동을 막음
    for page in ("trends.html", "trend_keyword.html", "trend_posts.html", "trend_compare.html"):
        assert 'href="/admin/trends/compare"' in (WEB / page).read_text(encoding="utf-8")
