"""2026-12-18 사용자 시험 1번: '요즘 관심받는 간식 중 하나만 맛보고 싶어' → 트렌드 자료의 간식에서 찾는다 (천하장사 X)."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import trend_snack as ts
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


def _ship(name, price, item_id, fee):
    return dict(_cp(name, price, item_id), shipping_fee=fee)


FOODS = {
    "foods": [
        {
            "name": "형부떡볶이",
            "search": "형부떡볶이",
            "reason": "12월 17일까지 네이버 검색량이 평소의 약 4.2배예요",
            "kind": "surge",
            "what": None,
        },
        {
            "name": "슈톨렌",
            "search": "슈톨렌",
            "reason": "네이버 식품 장보기 검색 순위 최근 2주 9위예요 (12월 17일까지)",
            "kind": "shop",
            "what": "말린 과일을 넣은 독일식 크리스마스 빵",
        },
        {
            "name": "크리스마스과자세트",
            "search": "크리스마스과자세트",
            "reason": "12월 17일까지 네이버 검색량이 평소의 약 4.9배예요",
            "kind": "surge",
            "what": None,
        },
        {
            "name": "머랭롤",
            "search": "머랭롤",
            "reason": "네이버 식품 장보기 검색 순위가 오르는 중이에요 (최근 2주 126위, 12월 17일까지)",
            "kind": "shop",
            "what": None,
        },
        {
            "name": "호빵",
            "search": "호빵",
            "reason": "네이버 식품 장보기 검색 순위 최근 2주 31위예요 (12월 17일까지)",
            "kind": "shop",
            "what": None,
        },
    ]
}

PRODUCTS = {
    "간식": [_cp("천하장사 오리지날 간식 소시지", 9900, 501)],
    "형부떡볶이": [_cp("형부떡볶이 밀키트 2인분", 8900, 502)],
    "슈톨렌": [_ship("슈톨렌 미니 200g", 8500, 503, 3000), _cp("슈톨렌 500g", 19000, 504)],
    "크리스마스과자세트": [_cp("크리스마스과자세트 대용량", 28800, 505)],
    "머랭롤": [_ship("딸기 머랭롤 1개", 6900, 506, 0), _cp("머랭롤 생지 만들기 키트", 4000, 507)],
    "호빵": [_cp("호빵 단팥 4입", 5900, 508)],
}


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    world = World(sqlite_db)
    world.s.trend_snack_foods = lambda: FOODS
    return world


def test_asked_reads_trend_snack():
    assert ts.asked("요즘 관심받는 간식 중 하나만 맛보고 싶어")["trial"]
    assert ts.asked("요즘 뜨는 디저트 추천해 줘")
    assert ts.asked("간식 추천해 줘") is None
    assert ts.asked("과일모찌 요즘 유행 지났어?") is None


def test_follow_words():
    # 2026-12-20: 맛 취향도 함께 읽는다 (taste_pref) — 달콤은 조건(taste.want)으로도 남는다
    assert ts.follow("달콤한 쪽인데 조리할 필요 없는 거.") == {"sweet": True, "ready": True, "taste": {"want": ["sweet"]}}
    assert ts.follow("배송비까지 만 원 넘기기는 싫어.")["cap"] == 10_000
    assert ts.follow("그중 처음 먹기 부담 적은 것 하나만 골라줘.") == {"one": True}
    assert ts.follow("조건이 확인된 게 없다면 굳이 고르지 마.") == {"none_ok": True}


def test_cook_and_warm_split():
    assert not ts.is_snack("파라타생지") and not ts.is_snack("케이크시트")
    assert ts.is_snack("머랭롤") and ts.is_snack("크리스마스과자세트")
    assert not ts.ready_food("호빵") and ts.ready_food("슈톨렌")
    assert not ts.sweet_food("형부떡볶이")


def test_five_turns_stay_on_trend_foods(w):
    r = w.ask("요즘 관심받는 간식 중 하나만 맛보고 싶어")
    assert r["stage"] == "trend_snack"
    assert "천하장사" not in r["text"] and "간식" not in (r["queries"] or [])
    assert "슈톨렌" in r["text"] and "판매량이 아니에요" in r["text"]
    assert all("만들기" not in it["title"] for it in r["items"])

    r = w.ask("달콤한 쪽인데 조리할 필요 없는 거.")
    assert r["stage"] == "trend_snack"
    assert "형부떡볶이" not in " ".join(it["title"] for it in r["items"])
    assert "호빵" not in " ".join(it["title"] for it in r["items"])
    # 2026-12-20 시험 PDF 'A': '뺀 것'은 손님이 본 식품만 말한다 (형부떡볶이는 밀키트뿐이라 처음 목록에 없었다)
    assert "데워 먹는 호빵" in r["text"] and "형부떡볶이" not in r["text"]

    r = w.ask("배송비까지 만 원 넘기기는 싫어.")
    titles = " ".join(it["title"] for it in r["items"])
    assert "슈톨렌 500g" not in titles and "크리스마스과자세트 대용량" not in titles
    assert "배송비 포함 1만 원 이하" in r["text"]

    r = w.ask("그중 처음 먹기 부담 적은 것 하나만 골라줘.")
    assert r["stage"] == "trend_snack_pick"
    assert "딸기 머랭롤 1개" in r["text"] and "천하장사" not in r["text"]

    r = w.ask("조건이 확인된 게 없다면 굳이 고르지 마.")
    assert r["stage"] == "trend_snack_pick"
    assert "천하장사" not in r["text"]


def test_no_confirmed_candidate_does_not_pick(w):
    w.s.trend_snack_foods = lambda: {"foods": [FOODS["foods"][2], FOODS["foods"][1]]}
    w.shop.table["슈톨렌"] = [_cp("슈톨렌 미니 200g", 8500, 603)]
    w.ask("요즘 뜨는 간식 맛만 볼래")
    w.ask("배송비 포함 1만원 이하")
    r = w.ask("조건이 확인된 게 없다면 굳이 고르지 마.")
    assert "조건이 모두 확인된 후보가 없어요" in r["text"]
    assert "대신 고르지 않았어요" in r["text"]


def test_no_snack_in_trend_asks_before_widening(w):
    w.s.trend_snack_foods = lambda: {"foods": []}
    r = w.ask("요즘 관심받는 간식 추천해 줘")
    assert r["stage"] == "trend_snack_none" and "일반 간식으로 넓혀서" in r["text"]
    assert not r["items"]


def test_gather_without_data(monkeypatch):
    from app.services.trends import surge

    monkeypatch.setattr(surge, "history_dates", lambda env=None: [])
    ts._SHOP_CACHE.clear()
    got = ts.gather(today=dt.date(2026, 12, 18), rank_dir=None)
    assert got["foods"] == [] or all(f["kind"] == "shop" for f in got["foods"])
