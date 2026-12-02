"""2026-12-02 사용자: 행사 선행 곡선에 '대방어'를 넣었는데 안 보였다 · 신선식품은 도매가격과 함께, 도매가 변화가 키워드와 어떻게 움직이는지."""
from __future__ import annotations

import csv
import datetime as dt

import pytest

from app.services.trends.forecast import events as ev
from app.services.trends.forecast import fish_price as F
from app.services.trends.forecast import price_link as L
from app.services.trends.forecast import prices as P
from tests.services.trends.test_forecast_events import rank_dir  # noqa: F401 — 빼빼로데이 합성 순위 폴더

FIELDS = ["date", "cls", "country", "category", "item_code", "item_name", "kind_code", "kind_name",
          "rank_code", "rank", "unit", "price"]


def _write(path, cls, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for day, item, kind, rank, unit, price in rows:
            w.writerow({"date": day, "cls": cls, "country": "1101", "category": "600", "item_code": "1", "item_name": item,
                        "kind_code": "1", "kind_name": kind, "rank_code": "1", "rank": rank, "unit": unit, "price": price})


@pytest.fixture
def kamis(tmp_path, monkeypatch):
    days = [(dt.date(2025, 10, 1) + dt.timedelta(days=i)).isoformat() for i in range(80)]
    whole = []
    for i, d in enumerate(days):
        whole += [(d, "굴", "굴(1kg)", "상품", "1kg", 15000 + i * 100),
                  (d, "굴", "굴(1kg)", "중품", "1kg", 9000),                     # 다른 등급 — 섞어 중앙값 내지 않음
                  (d, "포도", "샤인머스켓(2kg)", "L과", "2kg", 30000),
                  (d, "고등어", "생선(10kg)", "중품", "10kg", 60000)]
    retail = [(d, "고등어", "국산(신선 냉장)", "中", "1마리", 3500) for d in days] + \
             [(d, "소", "등심", "1등급", "100g", 11000) for d in days]
    w, r = tmp_path / "history_wholesale.csv", tmp_path / "history.csv"
    _write(w, "02", whole)
    _write(r, "01", retail)
    wl = tmp_path / "price_watchlist.csv"
    wl.write_text("item,group,kamis_item,kamis_kind,kamis_cls,anchor_event,drivers,overseas,overseas_note,keywords,note\n"
                  "고등어,,고등어,국산(신선 냉장)(中),소매,,,no,,고등어;고등어필렛,\n"
                  "한우 등심,,소,등심(1등급),소매,,,no,,한우;소고기;등심,\n"
                  "김,,김,마른김,소매,,,no,,김;마른김;김밥김,\n", encoding="utf-8")
    monkeypatch.setattr(L, "WHOLESALE", w)
    monkeypatch.setattr(L, "RETAIL", r)
    monkeypatch.setattr(P, "WATCHLIST", wl)
    monkeypatch.setattr(F, "WIPAN_DIR", tmp_path / "wipan")        # 수산물 자료는 비워 둔다 (Mac 의 data/fish 와 분리)
    monkeypatch.setattr(F, "NORYANG", tmp_path / "noryangjin.csv")
    return tmp_path


def test_keyword_to_item(kamis):
    assert L.item_for("통영굴")["item"] == "굴"                       # 한 글자 품목은 짧은 키워드 끝 글자로
    assert L.item_for("샤인머스캣")["item"] == "포도"                  # 품종 이름 (켓·캣 표기 차이)
    assert L.item_for("고등어필렛")["item"] == "고등어"                 # 감시 품목 keywords
    assert L.item_for("김밥") is None                                 # 역방향('김밥'→'김밥김')으로 잡지 않음
    assert L.item_for("굴소스볶음밥") is None                           # 긴 키워드는 끝 글자 규칙 안 씀
    none = L.price_series("대방어")
    assert none["status"] == "none" and "방어" in none["why"] and "수산물 시세 자료가 아직 없어요" in none["why"]


def test_series_uses_one_grade_and_prefers_wholesale(kamis):
    s = L.price_series("통영굴")
    assert (s["cls_label"], s["rank"], s["unit"]) == ("도매", "상품", "1kg")
    assert s["series"][0] == ["2025-10-01", 15000] and len(s["series"]) == 80        # 중품 9000 이 섞이지 않음
    m = L.price_series("고등어필렛")                     # 감시 품목 품종명(소매용)이 도매에 없으면 품목 전체에서 도매
    assert m["cls_label"] == "도매" and m["unit"] == "10kg"
    beef = L.price_series("한우")                        # 도매 자료에 없으면 소매로, 밝혀서
    assert beef["cls_label"] == "소매" and "소매" in beef["note"]
    part = L.price_series("통영굴", start="2025-12-01", end="2025-12-05")
    assert [d for d, _ in part["series"]] == ["2025-12-01", "2025-12-02", "2025-12-03", "2025-12-04", "2025-12-05"]


def test_event_change(kamis):
    s = L.price_series("통영굴")["series"]
    ch = L.event_change(s, dt.date(2025, 12, 7))          # D-35…-29 = 11-02…11-08, D-7…0 = 11-30…12-07
    assert ch == {"base": 18500, "near": 21350, "pct": 15.4}
    assert L.event_change(s, dt.date(2026, 3, 1)) is None  # 관측 부족


def test_seed_keyword_is_always_shown(rank_dir):  # noqa: F811
    """씨앗은 맨 뒤라 반복·후보가 limit 를 채우면 잘렸다 → 맨 위에, 순위 자료가 없으면 따로 알림."""
    r = ev.event_report("빼빼로데이", rank_dir, [2024, 2025], seeds=["쌀20kg", "대방어"], limit=1, as_of=dt.date(2026, 1, 1))
    assert r["keywords"][0]["keyword"] == "쌀20kg" and r["keywords"][0]["seeded"]
    assert len(r["keywords"]) == 2                                                   # 씨앗 1 + limit 1
    assert [m["keyword"] for m in r["seeds_missing"]] == ["대방어"] and "500위 안에 한 번도 없어요" in r["seeds_missing"][0]["why"]
