"""2026-12-03 사용자: 시세에서 KAMIS 소매·도매와 참가격을 함께 — 관리 화면 '시세 조회'와 고객 '요즘 시세'의 참가격 줄."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.public_price import chamga, kamis, lookup, market

GOODS = [
    {
        "id": "g1",
        "name": "갈치(생물, 100g)",
        "total": 100.0,
        "unit": "G",
        "base": 100.0,
        "base_unit": "G",
        "cls": "030101",
    },
    {
        "id": "g2",
        "name": "갈치(냉동, 100g)",
        "total": 100.0,
        "unit": "G",
        "base": 100.0,
        "base_unit": "G",
        "cls": "030101",
    },
    {
        "id": "g3",
        "name": "무(줄기 없는 무, 1.5kg)",
        "total": 1.0,
        "unit": "EA",
        "base": 1.0,
        "base_unit": "EA",
        "cls": "030101",
    },
    {
        "id": "g4",
        "name": "농심 신라면(5개입)",
        "total": 5.0,
        "unit": "EA",
        "base": 1.0,
        "base_unit": "EA",
        "cls": "030201",
    },
]


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("CHAMGA_CACHE_DIR", str(tmp_path))
    chamga._mem.clear()
    (tmp_path / "goods.json").write_text(json.dumps(GOODS, ensure_ascii=False), encoding="utf-8")
    # 격주 조사: 2025-11-21 … 2026-11-20 (27번) — 갈치 생물 값은 1년 동안 2,000원 → 2,600원
    d0 = dt.date(2026, 11, 20)
    for k in range(27):
        d = d0 - dt.timedelta(days=14 * k)
        price = 2600 - 20 * k
        book = {
            "g1": [
                {"entp": "a", "price": price},
                {"entp": "b", "price": price + 100},
                {"entp": "c", "price": price - 100},
            ]
        }
        (tmp_path / f"prices_{d:%Y%m%d}.json").write_text(json.dumps(book), encoding="utf-8")
    return tmp_path


def test_fresh_goods_follow_frozen_and_skip_dishes():
    assert [g["id"] for g in chamga.fresh_goods("제주 갈치", GOODS)] == ["g1"]
    assert [g["id"] for g in chamga.fresh_goods("냉동갈치", GOODS)] == ["g2"]
    assert chamga.fresh_goods("단무지", GOODS) == [] and chamga.fresh_goods("새우젓", GOODS) == []
    assert [g["id"] for g in chamga.fresh_goods("김장무", GOODS)] == ["g3"]


def test_survey_days_follow_real_fridays(cache, monkeypatch):
    """격주가 한 주씩 밀리는 때가 있다 — 금요일마다 물어 실제 조사일만 (물은 결과는 probe.json 에 남긴다)."""
    real = {"20261120", "20261106", "20261023", "20261002", "20260918"}  # 10-09 대신 10-02 (밀림)
    asked = []

    def fake_get(op, params, **k):
        asked.append(params["goodInspectDay"])
        return [{"x": 1}] if params["goodInspectDay"] in real else []

    monkeypatch.setattr(chamga, "_get", fake_get)
    days = chamga.survey_days(4, latest="20261120", today=dt.date(2026, 12, 3))
    assert days == ["20261120", "20261106", "20261023", "20261002"]
    n = len(asked)
    assert chamga.survey_days(4, latest="20261120", today=dt.date(2026, 12, 3)) == days and len(asked) == n


def test_history_reads_cache_only(cache):
    h = chamga.history("g1")
    assert len(h) == 27 and h[-1] == ["2026-11-20", 2600, 3] and h[0][0] == "2025-11-21"
    assert chamga.history("g2") == []  # 받아 둔 값이 없으면 API 를 부르지 않고 빈 목록


def test_customer_summary_gets_a_chamga_line(cache, monkeypatch):
    monkeypatch.setattr(market, "_base_summary", lambda kw, today: None)
    s = market.summary("갈치", today=dt.date(2026, 12, 3))
    md = market.summary_md(s)
    assert md.startswith("**요즘 시세** 한국소비자원 참가격 소매 조사 (11/20 기준)")
    assert (
        "- 갈치(생물, 100g) **2,600원** (11/20 조사 · 업소 3곳 중앙값) · 한 달 전보다 비슷해요 · 1년 전보다 25% 올랐어요"
        in md
    )


def test_chamga_line_joins_kamis_rows(cache, monkeypatch):
    base = {
        "org": "KAMIS",
        "source": "소매 가격",
        "day": "2026-12-01",
        "kind_of": "01",
        "late": False,
        "rows": [
            {
                "cls": "소매",
                "name": "갈치 국산(냉장) 1마리",
                "price": 6623,
                "month_ago": None,
                "year_ago": None,
                "kg": None,
            }
        ],
    }
    monkeypatch.setattr(market, "_base_summary", lambda kw, today: dict(base, rows=list(base["rows"])))
    monkeypatch.setattr(market, "_row_history", lambda rows: (None, None))
    md = market.summary_md(market.summary("갈치", today=dt.date(2026, 12, 3)))
    assert "- 소매 · 갈치 국산(냉장) 1마리 **6,623원**" in md and "- 참가격 소매 · 갈치(생물, 100g) **2,600원**" in md


def test_stale_chamga_is_not_shown(cache):
    assert market.chamga_row("갈치", dt.date(2027, 3, 1)) is None


def test_lookup_returns_all_sources(cache, monkeypatch):
    from app.services.trends.forecast import fish_price, price_link

    rows = {
        "01": (
            {
                "date": "2026-11-25",
                "item": "갈치",
                "kind": "국산(냉장)(1마리)",
                "rank": "中",
                "unit": "1마리",
                "price": 6623,
            },
            {
                "date": "2025-11-26",
                "item": "갈치",
                "kind": "국산(냉장)(1마리)",
                "rank": "中",
                "unit": "1마리",
                "price": 6000,
            },
        ),
        "02": (
            {"date": "2026-12-01", "item": "갈치", "kind": "생선(1kg)", "rank": "中", "unit": "1kg", "price": 25800},
        ),
    }
    monkeypatch.setattr(price_link, "rows", lambda cls: rows[cls])
    monkeypatch.setattr(price_link, "item_for", lambda kw: {"item": "갈치", "kind": "", "via": "시험"})
    monkeypatch.setattr(fish_price, "fish_for", lambda kw: None)
    monkeypatch.setattr(kamis, "all_entries", lambda allow_fetch=False: [])
    r = lookup.lookup("갈치", dt.date(2026, 12, 3))
    assert r["kamis_retail"]["groups"][0]["price"] == 6623 and r["kamis_retail"]["groups"][0]["vs_y1"] == 10
    assert r["kamis_wholesale"]["groups"][0]["price"] == 25800
    cg = r["chamga"]["groups"][0]
    assert cg["kind"] == "갈치(생물, 100g)" and cg["price"] == 2600 and cg["stores"] == 3 and cg["vs_y1"] == 25
    assert r["fish"]["groups"] == []
    assert r["customer"] and "참가격 소매 · 갈치(생물, 100g)" in r["customer"]["md"]


def test_lookup_without_chamga_goods_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("CHAMGA_CACHE_DIR", str(tmp_path))
    chamga._mem.clear()
    out = lookup.chamga_groups("갈치", dt.date(2026, 12, 3))
    assert out["groups"] == [] and "참가격 받기" in out["error"]


def test_lookup_route_needs_admin(monkeypatch):
    from fastapi.testclient import TestClient
    from fastapi import FastAPI

    from app.admin import routes

    monkeypatch.setattr(routes, "guest_trends_on", lambda: False)
    app = FastAPI()
    app.include_router(routes.router)
    assert TestClient(app).get("/admin/api/trends/prices/lookup", params={"q": "갈치"}).status_code == 401


def test_fruit_does_not_fall_back_to_processed_goods(cache):
    gs = GOODS + [
        {
            "id": "g5",
            "name": "오뚜기 사과식초(900ml)",
            "total": 900.0,
            "unit": "ML",
            "base": 100.0,
            "base_unit": "ML",
            "cls": "030201",
        }
    ]
    (cache / "goods.json").write_text(json.dumps(gs, ensure_ascii=False), encoding="utf-8")
    out = lookup.chamga_groups("사과", dt.date(2026, 12, 3))
    assert out["groups"] == [] and "과일은 조사하지 않아요" in out["note"]
    assert lookup.chamga_groups("신라면", dt.date(2026, 12, 3))["groups"][0]["kind"] == "농심 신라면(5개입)"


# ── 2026-12-03 사용자: 다른 시세보다 터무니없는 참가격은 뺀다 ──
def test_outlier_vs_wholesale_with_few_stores():
    cg = {"price": 6622, "kg": 0.1, "stores": 3}  # 1kg당 66,220원
    assert "2.6배" in market.chamga_outlier(cg, [{"cls": "도매", "price": 25800, "kg": 1.0}])
    assert (
        market.chamga_outlier(dict(cg, stores=17), [{"cls": "도매", "price": 25800, "kg": 1.0}]) is None
    )  # 업소가 많으면 3배까지


def test_outlier_vs_retail_and_no_basis():
    cg = {"price": 474, "kg": 0.1, "stores": 8}
    assert market.chamga_outlier(cg, [{"cls": "소매", "price": 334, "kg": 0.1}]) is None
    assert market.chamga_outlier(dict(cg, price=900), [{"cls": "소매", "price": 334, "kg": 0.1}])  # 2.7배
    assert (
        market.chamga_outlier({"price": 4000, "kg": None, "stores": 17}, [{"cls": "도매", "price": 9400, "kg": 10}])
        is None
    )
    assert (
        market.chamga_outlier(cg, [{"cls": "소매", "price": 18202, "kg": None}]) is None
    )  # 견줄 1kg당이 없으면 빼지 않음


def test_summary_drops_outlier_and_lookup_says_why(cache, monkeypatch):
    base = {
        "org": "KAMIS",
        "source": "도매 가격",
        "day": "2026-12-01",
        "kind_of": "02",
        "late": False,
        "rows": [
            {"cls": "도매", "name": "갈치 생선 1kg (中)", "price": 1000, "month_ago": None, "year_ago": None, "kg": 1.0}
        ],
    }
    monkeypatch.setattr(market, "_base_summary", lambda kw, today: dict(base, rows=list(base["rows"])))
    monkeypatch.setattr(market, "_row_history", lambda rows: (None, None))
    monkeypatch.setattr(market, "flow", lambda *a, **k: [])
    md = market.summary_md(market.summary("갈치", today=dt.date(2026, 12, 3)))
    assert "참가격" not in md  # 100g 2,600원 = 1kg 26,000원, 도매 1kg 1,000원의 26배
    g = lookup.chamga_groups("갈치", dt.date(2026, 12, 3))["groups"][0]
    assert g["kg"] == 0.1


def test_price_screens_share_one_lookup():
    """2026-12-03 병합: 가격 전망 상세·키워드 상세가 시세 조회 칸(mountPriceLookup)을 같이 쓰고, 메뉴에 시세 조회가 있다."""
    from pathlib import Path

    web = Path(__file__).resolve().parents[2] / "app" / "admin" / "web"
    trends = (web / "trends.html").read_text(encoding="utf-8")
    assert 'mountPriceLookup($("#pf-lookup")' in trends and "priceSpark" not in trends
    assert 'mountPriceLookup($("#price-out")' in (web / "trend_keyword.html").read_text(encoding="utf-8")
    js = (web / "trends_common.js").read_text(encoding="utf-8")
    assert "공공 시세</a> 칸에서 봐요" in js and "이 기간 ${esc(f[0])}" not in js
    for page in ("trends.html", "trend_keyword.html", "trend_compare.html"):
        assert 'href="/admin/trends/prices#plookup"' in (web / page).read_text(encoding="utf-8"), page
