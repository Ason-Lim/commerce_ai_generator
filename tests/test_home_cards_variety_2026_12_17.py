"""2026-12-17 사용자: 홈 카드가 되풀이된다 — 비 오는 날 9번 중 수제비 4 · 칼국수 3 · 부침가루 2."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
from pathlib import Path

import pytest

from app.services.trends import card_plan as cp
from app.services.trends import home_cards as hc

ROOT = Path(__file__).resolve().parents[1]


def _script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _rain(day):
    return {"date": day.isoformat(), "place": "서울", "today_precip_mm": 12.0, "today_precip_prob": 100}


def test_snack_for_drinks_is_food():
    v = _script("verify_trend_examples")
    for t in (
        "사옹원 한입아삭 김치전 막걸리안주",
        "냉동김치전 술안주 간편조리",
        "김치전 소주 맥주 안주",
        "해각포 맥주안주",
    ):
        assert not v.is_drink(t), t
    for t in ("국순당 쌀막걸리 750ml", "하우스 와인 세트", "소주 안주 + 참이슬 소주"):
        assert v.is_drink(t), t


def test_rainy_days_go_through_the_whole_list():
    day, ages, shown = dt.date(2026, 12, 1), {}, []
    for i in range(12):
        d = day + dt.timedelta(days=i)
        kw = hc.weather_cards(_rain(d), day=d, ages=ages)[0]["keyword"]
        shown.append(kw)
        ages = {k: n + 1 for k, n in ages.items()} | {kw: 1}
    assert len(set(shown)) >= 10  # 전에는 사흘이면 되풀이
    forms = [hc.WEATHER_FORM[k] for k in shown]
    assert sum(a == b for a, b in zip(forms, forms[1:])) <= 3  # 묶음이 셋뿐인 때만 이어짐


@pytest.mark.parametrize("kind", ["rain", "snow", "cold"])
def test_weather_questions_go_to_shopping(kind):
    rows = hc.WEATHER_CARDS[kind]
    assert len(rows) >= 9
    for kw, q in rows:
        assert cp.route_of(q) == "shop" and kw in hc.WEATHER_FORM or kw == "유자차", (kw, cp.route_of(q))
        assert hc.copy_ok(q)


def test_year_end_items_are_wide_and_calendar_is_unchanged():
    items = cp.event_items("연말 모임", ["케이크", "la갈비"])
    assert items[:2] == ["케이크", "LA갈비"] and len(items) >= 12 and not set(items) & {"와인", "홈파티"}
    assert cp.event_items("동지", ["팥죽"]) == ["팥죽"]


def test_same_question_rests_a_month(tmp_path):
    today = dt.date(2026, 12, 17)
    (tmp_path / "trend_examples_2026-12-09.json").write_text(
        json.dumps([{"keyword": "사과", "tpl": "f_variety", "slot": cp.SLOT_FIND}]), encoding="utf-8"
    )
    h = cp.long_history(tmp_path, today)
    assert h["age"]["사과"] == 8 and h["asked"]["사과"] == {"f_variety"}
    kinds = cp.kinds_of("사과")
    for d in range(14):
        t = cp.choose(cp.SLOT_FIND, kinds, today + dt.timedelta(days=d), asked=h["asked"]["사과"])
        assert t.id != "f_variety"
