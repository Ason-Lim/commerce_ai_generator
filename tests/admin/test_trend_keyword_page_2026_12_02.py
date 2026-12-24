"""2026-12-02 화면 나누기 1단계 — '비교 분석'과 '키워드 관심 이력'을 키워드 상세 화면 하나로 (어느 표에서 들어와도 같은 화면, 기준일 유지)."""
from __future__ import annotations

import json
from pathlib import Path

from tests.services.trends.test_forecast_events import rank_dir  # noqa: F401
from tests.services.trends.test_price_link_2026_12_02 import kamis  # noqa: F401

H = {"X-Access-Token": "test-token"}
WEB = Path("app/admin/web")


def _surge(tmp_path, day, items):
    d = tmp_path / "surge"
    d.mkdir(exist_ok=True)
    (d / f"surge_{day}.json").write_text(json.dumps({"data_until": day, "items": items}, ensure_ascii=False), encoding="utf-8")
    return d


def _item(kw, ratio):
    return {"keyword": kw, "status": "surging", "ratio_recent": ratio, "ratio_peak": ratio + 1, "onset": "2025-11-01",
            "series": [{"date": "2025-11-0%d" % i, "value": i} for i in range(1, 6)], "blog": {"status": "none"},
            "google": {"status": "unavailable"}, "cross": {"n": 1, "of": 3, "parts": {"식품 순위 상승": True}}}


def test_keyword_api_surge_detail_respects_date_and_end(admin_client, rank_dir, kamis, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("NAVER_DAILY_RANK_DIR", str(rank_dir))
    d = _surge(tmp_path, "2025-11-05", [_item("빼빼로", 3.0)])
    _surge(tmp_path, "2025-11-09", [_item("빼빼로", 5.0)])
    monkeypatch.setenv("TREND_SURGE_DIR", str(d))
    monkeypatch.delenv("ADMIN_GUEST_TRENDS", raising=False)
    get = lambda q: admin_client.get("/admin/api/trends/keyword?" + q, headers=H).json()  # noqa: E731
    latest = get("keyword=빼빼로")["surge_detail"]
    assert latest["date"] == "2025-11-09" and latest["item"]["ratio_recent"] == 5.0
    picked = get("keyword=빼빼로&date=2025-11-05")["surge_detail"]                    # 급상승 표의 리포트 날짜 그대로
    assert picked["date"] == "2025-11-05" and picked["item"]["ratio_recent"] == 3.0
    past = get("keyword=빼빼로&end=2025-11-06")                                         # 기준일 뒤 리포트는 안 읽음
    assert past["surge_detail"]["date"] == "2025-11-05"
    assert get("keyword=빼빼로&date=2025-11-09&end=2025-11-06")["surge_detail"] is None
    none = get("keyword=빼빼로만들기&date=2025-11-05")["surge_detail"]                 # 그 리포트에 없는 키워드
    assert none == {"date": "2025-11-05", "item": None}


def test_pages_and_shared_static(admin_client):
    page = admin_client.get("/admin/trends/keyword?kw=대방어", headers=H)
    assert page.status_code == 200 and "/admin/static/trends_common.js" in page.text and "급상승 근거" in page.text
    assert admin_client.get("/admin/trends/keyword", follow_redirects=False).status_code == 303   # 로그인 필요
    js = admin_client.get("/admin/static/trends_common.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "function kwUrl(" in js.text and "function surgeDetailHtml(" in js.text and "function rankChart(" in js.text
    assert admin_client.get("/admin/static/trends_common.css").status_code == 200
    assert admin_client.get("/admin/static/../routes.py").status_code == 404
    assert admin_client.get("/admin/static/admin.html").status_code == 404


def test_shared_files_get_a_new_address_when_they_change(admin_client, tmp_path, monkeypatch):
    """2026-12-24 새 화면에 브라우저가 갖고 있던 옛 CSS 가 섞여 급상승 목록의 글자가 겹쳤다."""
    import re

    from app.admin import admin_nav

    for url in ("/admin/trends", "/admin/trends/keyword?kw=대방어", "/admin/trends/compare"):
        got = re.findall(r'"(/admin/static/trends_common\.(?:css|js)\?v=[0-9a-f]{10})"', admin_client.get(url, headers=H).text)
        assert len(got) == 2 and all(admin_client.get(u).status_code == 200 for u in got)
    monkeypatch.setattr(admin_nav, "_WEB", tmp_path)
    seen = set()
    for text in ("a{}", "b{}"):
        (tmp_path / "x.css").write_text(text, encoding="utf-8")
        seen.add(admin_nav.with_versions('<link href="/admin/static/x.css">'))
    assert len(seen) == 2 and admin_nav.with_versions('"/admin/static/no.css"') == '"/admin/static/no.css"'


def test_trends_page_routes_every_keyword_click_to_detail():
    html = (WEB / "trends.html").read_text(encoding="utf-8")
    assert 'id="detail"' not in html and 'id="khist"' not in html and "khist(" not in html   # 예전 두 칸은 없앰
    assert html.count("goKw(kwUrl(") == 4                     # 급상승(날짜별·기간별) · 기간 표 · 행사 표
    assert "function saveState()" in html and "history.replaceState" in html and "sessionStorage" in html
    common = (WEB / "trends_common.js").read_text(encoding="utf-8")
    for name in ("const $=", "const esc=", "async function api(", "function spark(", "function priceChart("):
        assert name in common and name not in html             # 두 화면이 같은 함수를 씀 (복사본 없음)
