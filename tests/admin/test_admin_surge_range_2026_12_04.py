"""급상승 키워드 목록 날짜별·기간별 조회 (2026-12-04) — 리포트 파일만 임시로 만든다 (외부 호출 없음)."""
from __future__ import annotations

import json

import pytest

from app.services.trends import surge

H = {"X-Access-Token": "test-token"}


def _rep(folder, date, items):
    (folder / f"surge_{date}.json").write_text(json.dumps({"generated_at": date + "T08:00:00", "items": items},
                                                          ensure_ascii=False), encoding="utf-8")


def _it(kw, ratio, status="surging", rank=None):
    return {"keyword": kw, "ratio_recent": ratio, "status": status, "onset": "2026-11-20",
            "rank_trend": {"last": {"rank": rank}} if rank else {}}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    _rep(tmp_path, "2026-12-01", [_it("대방어", 3.0, rank=40), _it("귤", 2.0, "rising")])
    _rep(tmp_path, "2026-12-02", [_it("대방어", 5.0, rank=20)])
    _rep(tmp_path, "2026-12-04", [_it("대방어", 4.0, rank=10), _it("파라타", 9.0, "new")])
    monkeypatch.setenv("TREND_SURGE_DIR", str(tmp_path))
    return tmp_path


def test_range_merges_reports(folder):
    r = surge.range_view("2026-12-01", "2026-12-04")
    assert r["dates"] == ["2026-12-01", "2026-12-02", "2026-12-04"]
    rows = {x["keyword"]: x for x in r["items"]}
    assert r["items"][0]["keyword"] == "대방어"                        # 목록에 가장 오래 든 키워드가 먼저
    a = rows["대방어"]
    assert (a["days"], a["first"], a["last"], a["peak"], a["peak_day"]) == (3, "2026-12-01", "2026-12-04", 5.0, "2026-12-02")
    assert a["ratio"] == 4.0 and a["rank"] == 10                         # 마지막 리포트 기준
    assert rows["파라타"]["status"] == "new" and rows["귤"]["days"] == 1


def test_range_reversed_and_limit(folder):
    assert surge.range_view("2026-12-02", "2026-12-01")["dates"] == ["2026-12-01", "2026-12-02"]
    with pytest.raises(ValueError):
        surge.range_view("2026-01-01", "2026-12-04")


def test_api(admin_client, folder):
    assert admin_client.get("/admin/api/trends/surge-range?start=2026-12-01&end=2026-12-04").status_code == 401
    d = admin_client.get("/admin/api/trends/surge-range?start=2026-12-02&end=2026-12-04", headers=H).json()
    assert d["dates"] == ["2026-12-02", "2026-12-04"] and {x["keyword"] for x in d["items"]} == {"대방어", "파라타"}
    assert admin_client.get("/admin/api/trends/surge-range?start=2026-01-01&end=2026-12-04", headers=H).status_code == 400
    assert admin_client.get("/admin/api/trends/surge-range?start=bad&end=2026-12-04", headers=H).status_code == 422


def test_page_has_controls(admin_client):
    html = admin_client.get("/admin/trends", headers=H).text
    for el in ('id="sr-ctl"', 'id="sr-date"', 'id="sr-start"', 'id="sr-end"', "/admin/api/trends/surge-range"):
        assert el in html
