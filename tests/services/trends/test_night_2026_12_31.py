"""저녁 야식 카드와 '요즘 찾는 야식' (2026-12-31)."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.chat import domain
from app.services.trends import card_photo, card_plan, examples, home_cards, night

D = dt.date(2026, 12, 31)
DAY = [{"category": c, "icon": "Gift", "keyword": k, "question": f"{k} 추천해 줘", "slot": s}
       for c, k, s in (("지금 오르는", "순대국", "지금 오르는"), ("새해", "떡국떡", "때·행사"), ("오늘의 식탁", "고구마", "오늘의 생활"), ("알뜰", "귤", "알뜰·발견"))]  # fmt: skip


def at(h, m=0, day=D):
    return dt.datetime.combine(day, dt.time(h, m), night.KST)


def series(value, end=D):
    return {(d := end - dt.timedelta(days=n)).isoformat(): value(n, d) for n in range(400)}


class Lab:
    errors: list[str] = []

    def __init__(self, data):
        self.data = data

    def series(self, names, start, end):
        return {n: {d: v for d, v in self.data[n].items() if start <= d <= end} for n in names if n in self.data}


def put(folder, name, rows):
    (folder / name).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


# ── 시각 ───────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now, part, date, change", [
    (at(17, 59), "day", "2026-12-31", at(18)),
    (at(18), "night", "2026-12-31", at(2, day=D + dt.timedelta(days=1))),
    (at(23, 59), "night", "2026-12-31", at(2, day=D + dt.timedelta(days=1))),
    (at(0, day=D + dt.timedelta(days=1)), "night", "2026-12-31", at(2, day=D + dt.timedelta(days=1))),
    (at(1, 59, D + dt.timedelta(days=1)), "night", "2026-12-31", at(2, day=D + dt.timedelta(days=1))),
    (at(2, day=D + dt.timedelta(days=1)), "day", "2026-12-31", at(18, day=D + dt.timedelta(days=1))),
])  # fmt: skip
def test_cards_follow_the_clock(tmp_path, now, part, date, change):
    put(tmp_path, "trend_examples_2026-12-31.json", DAY)
    put(tmp_path, "night_examples_2026-12-31.json", [dict(r, keyword=r["keyword"] + "야식") for r in DAY])
    got = examples.current(now, tmp_path)
    assert (got["part"], got["date"], got["next"]) == (part, date, change.isoformat())
    assert got["items"][0]["keyword"].endswith("야식") == (part == "night")


@pytest.mark.parametrize("bad", [None, "{깨짐", "[]"])
def test_without_a_good_night_file_the_day_cards_stay(tmp_path, bad):
    put(tmp_path, "trend_examples_2026-12-31.json", DAY)
    put(tmp_path, "night_examples_2026-12-30.json", DAY)  # 지난 야식 카드를 다시 쓰지 않는다
    if bad is not None:
        (tmp_path / "night_examples_2026-12-31.json").write_text(bad, encoding="utf-8")
    got = examples.current(at(20), tmp_path)
    assert got["part"] == "day" and got["items"][0]["keyword"] == "순대국"


def test_night_cards_are_counted(tmp_path):
    put(tmp_path, "trend_examples_2026-12-31.json", DAY)
    put(tmp_path, "night_examples_2026-12-31.json", [dict(DAY[0], question="족발, 두 명이 야식으로 먹을 거 추천해 줘", tpl="night_share"), *DAY[1:]])
    assert examples.card("족발, 두 명이 야식으로 먹을 거 추천해 줘", tmp_path)["tpl"] == "night_share"
    assert examples.card("순대국 추천해 줘", tmp_path) and examples.card("손님이 쓴 말", tmp_path) is None


# ── 배수 ───────────────────────────────────────────────────────────────────
def test_weekend_habit_is_not_a_rise():
    """금·토에만 몰리는 검색은 어느 날에 재도 오른 것이 아니다."""
    points = series(lambda n, d: 30.0 if d.weekday() in (4, 5) else 10.0)
    assert {night.ratio(points, D - dt.timedelta(days=n)) for n in range(7)} == {1.0}


def test_real_rise_and_last_year():
    up = series(lambda n, d: 20.0 if n < 7 or 364 <= n < 371 else 10.0)
    got = night.measure(Lab({"붕어빵": up, "떡볶이": series(lambda n, d: 10.0), "닭발": {D.isoformat(): 5.0}}), D, ["붕어빵", "떡볶이", "닭발", "없음"])
    assert got["rows"] == [{"name": "붕어빵", "ratio": 2.0, "last_year": 2.0}, {"name": "떡볶이", "ratio": 1.0, "last_year": 1.0}]


def test_old_numbers_are_not_now(tmp_path):
    put(tmp_path, "night_trend_2026-12-31.json", {"until": "2026-12-30", "rows": [{"name": "붕어빵", "ratio": 1.5, "last_year": 1.4}, {"name": "만두", "ratio": 1.2}]})
    assert [r["name"] for r in night.rising(D, tmp_path)["rows"]] == ["붕어빵"]
    assert night.rising(D + dt.timedelta(days=3), tmp_path) and night.rising(D + dt.timedelta(days=4), tmp_path) is None
    put(tmp_path, "night_trend_2027-01-01.json", {"rows": "깨짐"})
    assert night.rising(D + dt.timedelta(days=1), tmp_path)["until"] == "2026-12-30"


# ── 카드 ───────────────────────────────────────────────────────────────────
def test_every_sentence_is_allowed_and_goes_where_it_should():
    for f in night.foods():
        for way in f["ways"]:
            q = night.question(way, f)
            assert home_cards.copy_ok(q) and card_plan.route_of(q) == "shop", q
        if f["use"] != "shop":
            q = night._card("cook", f)["question"]
            assert home_cards.copy_ok(q) and card_plan.route_of(q) == "recipe", q
        assert not domain.privacy_risk(f["name"]) and not card_plan.kinds_of(f["name"]) & {"health"}


def test_order_of_the_first_card():
    up = {"rows": [{"name": "호빵", "ratio": 1.6}]}
    game = card_plan.sports_on(dt.date(2027, 1, 10))
    first = lambda day, trend, sports=None: night.build(day, trend, set(), None, sports)[night.SLOT_FIND][0]["tpl"]  # noqa: E731
    assert first(dt.date(2027, 1, 10), up, game) == "night_match"
    assert first(dt.date(2027, 1, 8), up) == "night_rising"  # 금요일이어도 오른 것이 먼저
    assert first(dt.date(2027, 1, 8), None) == "night_share"
    assert first(D, None) == "night_share"  # 새해 전날
    assert first(dt.date(2027, 1, 5), None) == "night_stock"


def test_no_now_without_a_measured_rise():
    for n in range(60):
        rows = night.build(D + dt.timedelta(days=n), None, set())[night.SLOT_FIND]
        assert rows and not any("요즘" in r["question"] + r["category"] for r in rows)


def test_two_weeks_without_repeats_and_in_season(tmp_path):
    """한 해 동안 — 두 주 안에 같은 야식이 첫 후보로 되풀이되지 않고, 철이 아닌 것이 나오지 않는다."""
    shown: dict[str, dt.date] = {}
    season = {f["name"]: f for f in night.foods()}
    for n in range(365):
        day = D + dt.timedelta(days=n)
        slots = night.build(day, None, {k for k, d in shown.items() if (day - d).days <= 7})
        a = slots[night.SLOT_FIND][0]
        b = next(r for r in slots[night.SLOT_COOK] if r["material"] != a["material"] and r["keyword"] != a["keyword"])
        for r in (a, b):
            assert night.in_season(season[r["keyword"]], day)
            assert "소재 7일" not in r["relaxed"], (day, r["keyword"])
            shown[r["keyword"]] = day


def test_compose_keeps_four_different_foods():
    pair = [night._card("stock", next(f for f in night.foods() if f["name"] == n)) for n in ("순대국", "만두")]
    got = night.compose(pair, DAY)
    assert [r["keyword"] for r in got] == ["순대국", "만두", "떡국떡", "귤"]
    assert examples._usable(got)


def test_rainy_night_makes_a_pancake():
    assert "rain" in next(f for f in night.foods() if f["name"] == night.build(D, None, set(), "rain")[night.SLOT_COOK][0]["keyword"])["when"]


def test_photos_come_first():
    rows = night.build(dt.date(2027, 1, 5), None, set())[night.SLOT_FIND]
    assert card_photo.photo_of(rows[0]["keyword"])


# ── 만들기와 확인 ──────────────────────────────────────────────────────────
def test_script_writes_candidates_even_without_search_numbers(tmp_path, monkeypatch, capsys):
    from scripts import update_night_examples as up

    monkeypatch.setenv("TREND_EXAMPLES_DIR", str(tmp_path))
    monkeypatch.setattr(up, "datalab", lambda: None)
    assert up.main([]) == 0
    names = [p.name for p in tmp_path.iterdir()]
    assert names == [f"night_examples_candidates_{dt.date.today()}.json"]
    assert "검색량 없음" in capsys.readouterr().err


def test_verify_night_adds_day_cards_and_never_touches_them(tmp_path, monkeypatch):
    from scripts import verify_trend_examples as v

    monkeypatch.setenv("TREND_EXAMPLES_DIR", str(tmp_path))
    monkeypatch.setattr(v, "ROOT", tmp_path)
    monkeypatch.setattr(v, "PAUSE", 0)
    monkeypatch.setattr(v, "_bind", lambda: None)
    monkeypatch.setattr(v, "_ai_parts", lambda: (None, None))
    monkeypatch.setattr(v, "_resolver", lambda: None)
    monkeypatch.setattr(v, "recipe_card", lambda dish, r: {"title": dish, "ingredients": ["소면", "달걀"]})
    monkeypatch.setattr(v, "ai_review", lambda *a: None)
    monkeypatch.setattr(v, "search", lambda q: {})
    monkeypatch.setattr(v, "check", lambda i, g: [])
    monkeypatch.setattr(v, "ask_chat", lambda q: {})
    monkeypatch.setattr(v, "answer_problems", lambda c, r: [])
    today = dt.date.today()
    put(tmp_path, f"trend_examples_{today}.json", DAY)
    put(tmp_path, f"night_examples_candidates_{today}.json", night.build(today, None, set()))
    assert v.main(["--night"]) == 0
    got = json.loads((tmp_path / f"night_examples_{today}.json").read_text(encoding="utf-8"))
    assert [r["slot"] for r in got[:2]] == [night.SLOT_FIND, night.SLOT_COOK] and len(got) == 4
    assert got[1]["question"] == f"오늘 밤 야식으로 {got[1]['keyword']} 레시피 알려줘"
    assert json.loads((tmp_path / f"trend_examples_{today}.json").read_text(encoding="utf-8")) == DAY
    # 레시피가 하나도 열리지 않으면 다른 야식 상품으로 채우고, 야식 두 장이 안 되면 파일을 만들지 않는다
    (tmp_path / f"night_examples_{today}.json").unlink()
    monkeypatch.setattr(v, "answer_problems", lambda c, r: ["답을 거절함"] if c["kind"] == "recipe" else [])
    assert v.main(["--night"]) == 0
    got = json.loads((tmp_path / f"night_examples_{today}.json").read_text(encoding="utf-8"))
    assert all(r["tpl"].startswith("night_") for r in got[:2]) and got[0]["keyword"] != got[1]["keyword"]
    (tmp_path / f"night_examples_{today}.json").unlink()
    monkeypatch.setattr(v, "answer_problems", lambda c, r: ["답을 거절함"])
    assert v.main(["--night"]) == 2 and not (tmp_path / f"night_examples_{today}.json").exists()


def test_night_api_lists_only_rises(monkeypatch):
    from app.api import chat_routes

    monkeypatch.setattr(night, "load", lambda *a, **k: {"until": "2026-12-30", "rows": [{"name": "김치전", "ratio": 1.4}, {"name": "만두", "ratio": 1.0}]})
    assert chat_routes.trends_night() == {"until": "2026-12-30", "items": [{"name": "김치전", "ratio": 1.4, "yearly": False, "ask": "김치전 레시피 알려줘"}]}
    monkeypatch.setattr(night, "load", lambda *a, **k: None)
    assert chat_routes.trends_night()["items"] == []
