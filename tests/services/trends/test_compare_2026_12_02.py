"""2026-12-02 화면 나누기 3단계 — 키워드 비교: 검색 관심은 한 요청으로 함께, 순위는 실제 순위, 기준일 뒤는 안 읽음."""
from __future__ import annotations

import datetime as dt

from app.services.trends import compare as C
from tests.services.trends.test_forecast_events import rank_dir  # noqa: F401 — 빼빼로데이 합성 순위 폴더


class FakeLab:
    def __init__(self):
        self.calls, self.errors = [], []

    def series(self, keywords, start, end):
        self.calls.append((tuple(keywords), start, end))
        return {k: {start: 10.0 * (i + 1), end: 100.0 / (i + 1)} for i, k in enumerate(keywords) if k != "없는말"}


def test_parse_keywords():
    assert C.parse_keywords(" 빼빼로, 빼빼로 ,빼빼로만들기,,a,b,c") == ["빼빼로", "빼빼로만들기", "a", "b"]


def test_one_datalab_request_and_end_respected(rank_dir):  # noqa: F811
    C._CACHE.clear()
    lab = FakeLab()
    r = C.compare(["빼빼로", "빼빼로만들기"], rank_dir, start="2025-10-20", end="2025-11-12", datalab=lab,
                  today=dt.date(2025, 11, 13))
    assert lab.calls == [(("빼빼로", "빼빼로만들기"), "2025-10-20", "2025-11-12")]      # 한 요청 (크기 비교 가능)
    assert r["start"] == "2025-10-20" and r["end"] == "2025-11-12"
    assert all(d <= "2025-11-12" for d, *_ in r["rank"]["빼빼로"])                       # 기준일 뒤 순위 없음
    row = {x["keyword"]: x for x in r["rows"]}["빼빼로"]
    assert row["best"]["rank"] == 2 and row["interest_peak"]["ratio"] == 100.0
    assert "가장 큰 값이 100" in r["datalab"]["note"]
    # 같은 조건은 다시 부르지 않음 (6시간)
    r2 = C.compare(["빼빼로", "빼빼로만들기"], rank_dir, start="2025-10-20", end="2025-11-12", datalab=lab,
                   today=dt.date(2025, 11, 13))
    assert len(lab.calls) == 1 and r2["datalab"]["cached"]


def test_datalab_stops_at_yesterday_and_partial(rank_dir):  # noqa: F811
    C._CACHE.clear()
    lab = FakeLab()
    r = C.compare(["빼빼로", "없는말"], rank_dir, start="2025-11-01", end="2025-11-12", datalab=lab,
                  today=dt.date(2025, 11, 12))
    assert lab.calls[0][2] == "2025-11-11" and r["datalab"]["status"] == "partial" and r["datalab"]["missing"] == ["없는말"]
    off = C.compare(["빼빼로", "없는말"], rank_dir, start="2025-11-01", end="2025-11-12", datalab=None,
                    today=dt.date(2025, 11, 12))
    assert off["datalab"]["status"] == "off" and off["rank"]["빼빼로"]                   # 검색 관심 없어도 순위는 보임
