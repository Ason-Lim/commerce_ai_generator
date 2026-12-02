"""브랜드커넥트 상품 찾기 — 식품 외 카테고리 (생활잡화·리빙·주방·가전·디지털·레포츠·전체, 2026-11-30)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.affiliate import brandconnect_finder as bf

H = {"X-Access-Token": "test-token"}


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "shop_monitor.db"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE snapshots(snap_date TEXT, source TEXT, keyword TEXT, rank INTEGER, product_key TEXT, "
                "title TEXT, mall TEXT, brand TEXT, price INTEGER, category TEXT, link TEXT, image TEXT, "
                "discount_rate INTEGER, commission REAL, rating REAL, review_count INTEGER)")
    rows = [("2026-11-30", "텀블러", "스탠리 진공 스텐 텀블러 591ml", "리빙몰", 39000, 10, 12.0),
            ("2026-11-30", "텀블러", "꿀 텀블러 선물세트", "벌꿀집", 25000, 0, 8.0),          # 꿀이 있어도 텀블러 → 리빙
            ("2026-11-30", "텀블러", "텀블러 쿠키 선물세트", "과자점", 9000, 0, 30.0),        # 비식품 말 있음 → 남김
            ("2026-11-30", "수건", "송월 호텔수건 40수 5매 선물세트", "송월", 19900, 5, 10.0),
            ("2026-11-30", "수건", "사과 모양 수건", "소품샵", 7000, 0, 9.0),
            ("2026-11-30", "무선청소기", "샤오미 무선청소기 G10", "가전몰", 199000, 15, 3.0),
            ("2026-11-30", "사과", "경북 부사 사과 5kg 선물세트", "과수원", 39000, 0, 15.0),
            ("2026-11-30", "사과", "사과 텀블러", "굿즈샵", 12000, 0, 20.0)]                 # 식품에서는 빠짐
    con.executemany("INSERT INTO snapshots(snap_date, source, keyword, title, mall, price, discount_rate, commission) "
                    "VALUES (?, 'brandconnect', ?, ?, ?, ?, ?, ?)", rows)
    con.commit()
    con.close()
    return p


def test_living_keeps_tumblers_that_food_drops(db):
    food = bf.find("텀블러", 10, path=db, today=date(2026, 11, 30))
    assert food["items"] == [] and food["excluded"]["non_food"] >= 2 and food["category"] == "식품"
    liv = bf.find("텀블러", 10, path=db, today=date(2026, 11, 30), category="리빙·주방")
    titles = [i["title"] for i in liv["items"]]
    assert "스탠리 진공 스텐 텀블러 591ml" in titles and "꿀 텀블러 선물세트" in titles
    assert liv["category"] == "리빙·주방" and liv["excluded"]["non_food"] == 0


def test_food_items_leave_non_food_categories_but_lookalikes_stay(db):
    assert bf._looks_food("경북 부사 사과 5kg 선물세트")
    assert not bf._looks_food("사과 모양 수건") and not bf._looks_food("꿀 텀블러 선물세트")
    r = bf.find("사과", 10, path=db, category="생활잡화")
    assert {i["title"] for i in r["items"]} == {"사과 텀블러", "사과 모양 수건"} and r["excluded"]["other_category"] == 1
    towel = bf.find("수건", 10, path=db, category="생활잡화")
    assert {i["title"] for i in towel["items"]} == {"송월 호텔수건 40수 5매 선물세트", "사과 모양 수건"}
    allc = bf.find("사과", 10, path=db, category="전체")
    assert len(allc["items"]) == 3                                   # 전체는 카테고리로 거르지 않음
    assert bf.find("사과", 10, path=db, category="없는분류")["category"] == "식품"


def test_keywords_by_category_and_suggestions(db, tmp_path):
    env = {"SHOP_MONITOR_DB": str(db), "BC_CATEGORY_FILE": str(tmp_path / "cat.json")}
    app_ = bf.keywords("가전·디지털", env=env)
    assert [x["keyword"] for x in app_["collected"]] == ["무선청소기"]
    assert "무선청소기" not in app_["suggested"] and "가습기" in app_["suggested"]
    assert {c["name"] for c in app_["categories"]} >= {"식품", "생활잡화", "리빙·주방", "가전·디지털", "전체"}
    liv = bf.keywords("리빙·주방", env=env)
    assert "텀블러" in [x["keyword"] for x in liv["collected"]] and "디퓨저" in liv["suggested"]
    assert "디퓨저" not in bf.seed_keywords("생활잡화") and "모바일상품권" not in bf.seed_keywords("생활잡화")
    assert [x["keyword"] for x in bf.keywords("식품", env=env)["collected"]] == ["사과"]
    bf.remember_category("사과", "생활잡화", env)                    # 사람이 고른 카테고리가 사전보다 먼저
    assert bf.category_of_keyword("사과", env) == "생활잡화"
    assert len(bf.keywords("전체", env=env)["collected"]) == 4


def test_collect_runs_keywords_in_order_and_records_category(tmp_path):
    env = {"BC_CATEGORY_FILE": str(tmp_path / "cat.json")}
    seen = []

    def refresh(kw, env=None):
        seen.append(kw)
        return {"ok": kw != "우산", "rows": 3 if kw != "우산" else 0, "message": "없음" if kw == "우산" else "ok"}

    r = bf.start_collect(["수건", " 우산 ", "수건", "파우치"], "생활잡화", env=env, refresh=refresh, wait=True)
    assert r["ok"] and seen == ["수건", "우산", "파우치"]
    st = bf.collect_status()
    assert not st["running"] and st["total"] == 3 and [d["ok"] for d in st["done"]] == [True, False, True]
    assert bf.keyword_categories(env) == {"수건": "생활잡화", "파우치": "생활잡화"}
    assert bf.start_collect([], "생활잡화", env=env, refresh=refresh)["ok"] is False


def test_collect_stops_when_login_expired(tmp_path):
    env = {"BC_CATEGORY_FILE": str(tmp_path / "cat.json")}
    calls = []

    def refresh(kw, env=None):
        calls.append(kw)
        return {"ok": False, "rows": 0, "message": "로그인이 필요해요"}

    bf.start_collect(["가습기", "전기포트", "블렌더"], "가전·디지털", env=env, refresh=refresh, wait=True)
    assert calls == ["가습기"] and bf.keyword_categories(env) == {}


@pytest.fixture
def client(tmp_path, monkeypatch, db):
    from app.admin import auth, routes

    monkeypatch.setattr(auth, "expected_token", lambda: "test-token")
    monkeypatch.setenv("SHOP_MONITOR_DB", str(db))
    monkeypatch.setenv("BC_CATEGORY_FILE", str(tmp_path / "cat.json"))
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def test_admin_category_routes(client, monkeypatch):
    d = client.get("/admin/api/brandconnect/find", params={"keyword": "텀블러", "category": "리빙·주방"}, headers=H).json()
    assert d["category"] == "리빙·주방" and len(d["items"]) == 4             # 텀블러 3 + '사과 텀블러'
    k = client.get("/admin/api/brandconnect/keywords", params={"category": "생활잡화"}, headers=H).json()
    assert [x["keyword"] for x in k["collected"]] == ["수건"]
    monkeypatch.setattr(bf, "refresh_keyword", lambda kw: {"ok": True, "keyword": kw, "rows": 2, "message": "ok"})
    r = client.post("/admin/api/brandconnect/issued/refresh", headers=H, json={"keyword": "우산", "category": "생활잡화"})
    assert r.status_code == 200 and bf.keyword_categories()["우산"] == "생활잡화"
    assert client.get("/admin/api/brandconnect/collect", headers=H).status_code == 200
    assert client.post("/admin/api/brandconnect/collect", headers=H, json={"category": "생활잡화", "keywords": []}).status_code == 422
    for path in ("/admin/api/brandconnect/keywords", "/admin/api/brandconnect/collect"):
        assert client.get(path).status_code == 401


def test_seed_file_is_read_when_the_dictionary_module_fails(monkeypatch):
    import app.admin.b2b.gift_keywords as gk

    monkeypatch.setattr(gk, "dictionary", lambda: (_ for _ in ()).throw(RuntimeError("no config")))
    assert "무선청소기" in bf.seed_keywords("가전·디지털") and "수건" in bf.seed_keywords("생활잡화")
