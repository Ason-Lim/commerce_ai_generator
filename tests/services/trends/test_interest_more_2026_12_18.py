"""검색 위치 보강 (2026-12-18 사용자 결정 1~4번) — 모양만 본뜬 값으로 (실제 데이터랩 값은 저장하지 않는다).

1 오르다 꺾임 · 2 정점이 5년보다 앞일 때만 2016년부터 · 3 10대 흐름 · 4 장보기 검색 순위.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import trend_judge as tjm
from app.services.trends import interest

TODAY = dt.date(2026, 12, 16)


@pytest.fixture(autouse=True)
def _fresh_cache():
    interest._CACHE.clear()  # 요청 본문이 같으면 앞 시험의 가짜 값을 돌려주므로


END = interest.last_week(TODAY)


def _weeks(start: dt.date, end: dt.date) -> list[dt.date]:
    n = (end - start).days // 7 + 1
    return [start + dt.timedelta(weeks=i) for i in range(n)]


def _fake(curve, teen_curve=None):
    """데이터랩처럼: 요청 구간에서 가장 높은 주를 100으로."""
    calls = []

    def post(body):
        calls.append(body)
        s, e = dt.date.fromisoformat(body["startDate"]), dt.date.fromisoformat(body["endDate"])
        f = teen_curve if body.get("ages") and teen_curve else curve
        vals = [f(d) for d in _weeks(s, e - dt.timedelta(days=6))]
        top = max(vals) or 1
        return {
            "results": [
                {
                    "title": "food",
                    "data": [
                        {"period": d.isoformat(), "ratio": v / top * 100}
                        for d, v in zip(_weeks(s, e - dt.timedelta(days=6)), vals)
                    ],
                }
            ]
        }

    post.calls = calls
    return post


def _fruit_mochi(d: dt.date) -> float:
    """해마다 늘다가 올가을 크게 오른 뒤(10월 말 정점) 지금 몇 주째 내려가는 모양."""
    base = 5 * 1.8 ** (d.year - 2022) if d.year >= 2022 else 3
    peak = dt.date(2026, 10, 26)
    weeks = (d - peak).days / 7
    bump = 60 * max(0.0, 1 - abs(weeks) / 9) if weeks <= 0 else 60 * max(0.0, 1 - weeks / 5)
    return base + (bump if d.year == 2026 else 0)


def test_turned_after_recent_peak():
    p = interest.look(["과일모찌"], _fake(_fruit_mochi), TODAY)
    assert p["stage"] == "turned"
    assert "최근 꺾였어요" in tjm.position_md({"name": "과일모찌"}, p)


def _black_sugar(d: dt.date) -> float:
    """2019년 여름 정점 → 몇 해 사이 식고 2022년에 작은 봉우리 → 지금은 아주 낮다."""
    if d.year < 2019:
        return 1
    years = (d - dt.date(2019, 7, 1)).days / 365
    small = 4 if dt.date(2022, 5, 1) <= d <= dt.date(2022, 7, 31) else 0
    return max(0.6, 100 * 0.25**years) + small


def test_older_peak_uses_longer_window_only_when_needed():
    post = _fake(_black_sugar)
    p = interest.look(["흑당버블티"], post, TODAY)
    assert p["since"] == 2016 and p["peak"].startswith("2019") and p["stage"] == "over"
    assert any(c["startDate"] < "2017" for c in post.calls)
    md = tjm.position_md({"name": "흑당버블티"}, p)
    assert "2016년 이후" in md and "5년보다 앞" in md


def test_recent_fad_keeps_five_years():
    post = _fake(_fruit_mochi)
    interest.look(["과일모찌"], post, TODAY)
    assert all(c["startDate"] >= "2021" for c in post.calls)  # 정점이 창 안이면 더 길게 묻지 않는다


def test_teen_line_only_when_different():
    flat_teen = _fake(_fruit_mochi, teen_curve=lambda d: 50 if d < dt.date(2026, 9, 1) else 1)
    p = interest.look(["과일모찌"], flat_teen, TODAY, teen=True)
    assert p["teen"]["stage"] != p["stage"]
    assert "10대" in tjm.position_md({"name": "과일모찌"}, p)
    interest._CACHE.clear()
    same = interest.look(["과일모찌"], _fake(_fruit_mochi, teen_curve=_fruit_mochi), TODAY, teen=True)
    assert tjm.teen_line(same) is None


def _write_ranks(folder, ranks: dict[str, int | None]):
    for day, r in ranks.items():
        rows = "keyword,rank\n사과,1\n" + (f"과일 모찌,{r}\n" if r else "")
        (folder / f"food_{day}.csv").write_text(rows, encoding="utf-8")


def test_shop_signal(tmp_path):
    days = [(dt.date(2026, 11, 20) + dt.timedelta(days=i)).isoformat() for i in range(28)]
    _write_ranks(tmp_path, {d: (300 if i < 14 else 120) for i, d in enumerate(days)})
    got = interest.shop_signal("과일모찌", tmp_path)
    assert got["rank"] == 120 and got["direction"] == "up"
    assert "120위" in tjm.shop_line(got)
    empty = tmp_path / "none"
    empty.mkdir()
    _write_ranks(empty, {d: None for d in days})
    assert interest.shop_signal("과일모찌", empty)["rank"] is None
    assert "500위" in tjm.shop_line(interest.shop_signal("과일모찌", empty))
