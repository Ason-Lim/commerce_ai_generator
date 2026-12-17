"""검색 관심 위치 판정 — 모양만 본뜬 값으로 (실제 데이터랩 값은 저장하지 않는다)."""

from __future__ import annotations

import datetime as dt
import math

from app.services.trends import interest

END = dt.date(2026, 12, 7)
N = interest.WEEKS


def boom(at, *, pre=0.0, tail=0.3, half=8.0):
    """at 주 전에 정점, 그 뒤 half 주마다 절반으로 식어 tail 에 머문다."""
    k = N - 1 - at
    return [
        max(pre, 100 * 0.6 ** (k - i)) if i < k else max(tail, 100 * 0.5 ** ((i - k) / half)) if i > k else 100.0
        for i in range(N)
    ]


def stage(v):
    p = interest.position(v, END)
    return p and p["stage"]


def test_stages():
    assert stage(boom(120)) == "over"
    assert stage(boom(12)) == "cooling"
    assert stage(boom(1)) == "peak"
    assert stage([50 + (i % 5) for i in range(N)]) == "steady"
    assert stage([1.0] * 90 + [100.0] * 4 + [15.0] * (N - 94)) == "low"
    assert (
        stage([2.0] * 40 + [100.0] * 4 + [1.0] * (N - 74) + [2.0] * 14 + [5.0 * 1.14**i for i in range(16)]) == "rising"
    )


def test_season_is_not_a_fad():
    wave = [30 + 28 * math.cos(2 * math.pi * (N - 1 - i) / 52) for i in range(N)]
    assert stage(wave) == "season"
    assert stage([max(0.5, 100 * 0.97**i) for i in range(N)]) != "season"  # 해마다 앞쪽이 높은 것은 식어 가는 모양이다


def test_after_peak_is_never_rising():
    for weeks in range(8, 40):
        assert stage(boom(weeks)) in ("cooling", "over", "low"), weeks


def test_before_ratio():
    high = interest.position(boom(120, pre=1.5, tail=5.0), END)
    low = interest.position(boom(120, pre=3.0, tail=1.5), END)
    assert high["before"] > 2 and low["before"] < 0.8
    assert interest.position(boom(120), END)["before"] is None  # 유행 전이 거의 0이면 배수를 말하지 않는다


def test_thin_data_is_unknown():
    assert interest.position([0.0] * (N - 5) + [100.0] * 5, END) is None
    assert interest.position([1.0] * 20, END) is None


def test_look_uses_finished_weeks_only():
    bodies = []

    def post(body):
        bodies.append(body)
        return {"results": [{"title": "food", "data": []}]}

    assert interest.look(["시험식품가"], post, dt.date(2026, 12, 17)) is None
    assert bodies[0]["endDate"] == "2026-12-13" and bodies[0]["startDate"] == "2021-12-20"
    assert interest.look(["시험식품나"], lambda _b: None, dt.date(2026, 12, 17)) is None


def test_versus_divides_by_base_in_each_request():
    def post(body):
        start = dt.date.fromisoformat(body["startDate"])
        days = [(start + dt.timedelta(weeks=i)).isoformat() for i in range(16)]
        scale = {"__base": 10.0, "가": 80.0, "나": 5.0, "다": 20.0, "라": 30.0, "마": 40.0}
        top = max(scale[g["groupName"]] for g in body["keywordGroups"])  # 요청마다 최댓값이 100 이 된다
        assert body["ages"] == ["2"] and len(body["keywordGroups"]) <= 5
        return {
            "results": [
                {
                    "title": g["groupName"],
                    "data": [{"period": d, "ratio": scale[g["groupName"]] / top * 100} for d in days],
                }
                for g in body["keywordGroups"]
            ]
        }

    got = interest.versus(["기준식품"], {n: [n] for n in "가나다라마"}, post, dt.date(2026, 12, 17))
    assert [(x["name"], round(x["times"], 1)) for x in got] == [
        ("가", 8.0),
        ("마", 4.0),
        ("라", 3.0),
        ("다", 2.0),
        ("나", 0.5),
    ]


def _days():
    return [END - dt.timedelta(weeks=N - 1 - i) for i in range(N)]


def test_holiday_food_is_not_a_faded_fad():
    """LA갈비: 설·추석 앞에만 높다 — 명절 사이에 물어도 '유행이 지났다'고 하지 않는다."""
    v = [100.0 if any(0 <= (h - d).days <= 21 for h in interest.HOLIDAYS) else 8.0 for d in _days()]
    p = interest.position(v, END)
    assert p["stage"] == "holiday" and p["months"][12] < 0.3


def test_growing_against_last_year():
    v = [(10.0 * 1.5 ** (d.year - 2021)) * (1.6 if d.month == 10 else 1) for d in _days()]
    p = interest.position(v, END)
    assert p["stage"] == "growing" and p["yoy"] > 1.2
