"""2026-12-16 사용자: '오늘 리포트 만들기'를 누르지 않아도 자동으로 — 10시에 인터넷이 끊겨 빈 리포트가 저장되고 다시 시도하지 않던 문제."""

from __future__ import annotations

import datetime as dt
import json
import plistlib
from pathlib import Path

import pytest

from app.services.trends import surge
from scripts import update_trend_surge as auto

OK = {
    "generated_at": "2026-12-14T10:00:00+09:00",
    "data_until": "2026-12-13",
    "items": [],
    "universe": {"total": 500},
    "datalab": {"calls": 140, "errors": [], "screened": 500},
}
BAD = {
    "generated_at": "2026-12-15T10:00:00+09:00",
    "data_until": "2026-12-14",
    "items": [],
    "universe": {"total": 500},
    "datalab": {"calls": 300, "errors": ["HTTP None (URLError) · 귤"], "screened": 0},
}


def _put(folder, report):
    (folder / f"surge_{report['generated_at'][:10]}.json").write_text(json.dumps(report), encoding="utf-8")


def test_failed_is_not_a_quiet_day():
    assert surge.failed(BAD) and not surge.failed(OK)  # 급상승이 없는 날은 정상
    few = dict(OK, datalab={"calls": 150, "errors": ["HTTP 500 · 귤"], "screened": 495})
    assert not surge.failed(few)


def test_load_skips_failed_report(tmp_path):
    env = {"TREND_SURGE_DIR": str(tmp_path)}
    _put(tmp_path, OK)
    _put(tmp_path, BAD)
    assert surge.load(env=env)["data_until"] == "2026-12-13"  # 손님 화면은 마지막으로 제대로 만든 것
    assert surge.load("2026-12-15", env=env)["data_until"] == "2026-12-14"  # 날짜를 고르면 그대로


def test_failed_report_is_not_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(surge, "run", lambda **_kw: dict(BAD, google_dir="unavailable"))
    env = {
        "TREND_SURGE_DIR": str(tmp_path),
        "NAVER_CLIENT_ID": "a",
        "NAVER_CLIENT_SECRET": "b",
        "DEEPSEEK_API_KEY": "",
        "YOUTUBE_API_KEY": "",
        "SC_REQUEST_QUEUE": "0",
    }
    with pytest.raises(surge.ReportFailed):
        surge.run_from_env(env=env)
    assert list(tmp_path.glob("surge_*.json")) == []


def test_offline_stops_early():
    lab = surge.DataLab("a", "b", http=lambda _u, _b: (None, {"error": "URLError"}), pause=0, retry_waits=())
    assert (
        lab.series([f"k{i}" for i in range(500)], "2026-10-01", "2026-12-01") == {} and lab.calls == surge.OFFLINE_STOP
    )


class Clock:
    def __init__(self, hour=10):
        self.t, self.slept = dt.datetime(2026, 12, 16, hour, 0), []

    def now(self):
        return self.t

    def sleep(self, sec):
        self.slept.append(sec)
        self.t += dt.timedelta(seconds=sec)


def test_waits_for_internet_then_makes():
    c = Clock()
    got = auto.make_today(lambda: OK, is_online=lambda: c.t.hour >= 12, sleep=c.sleep, now=c.now, done=lambda: False)
    assert got is OK and c.t.hour == 12


def test_retries_after_failure():
    c, n = Clock(), []

    def make():
        n.append(1)
        if len(n) < 3:
            raise surge.ReportFailed("끊김")
        return OK

    assert (
        auto.make_today(make, is_online=lambda: True, sleep=c.sleep, now=c.now, done=lambda: False) is OK
        and len(n) == 3
    )


def test_skips_when_made_and_stops_when_hopeless():
    c = Clock()
    assert (
        auto.make_today(
            lambda: pytest.fail("만들면 안 됨"), is_online=lambda: True, sleep=c.sleep, now=c.now, done=lambda: True
        )
        is None
    )
    n = []

    def bad():
        n.append(1)
        raise surge.ReportFailed("한도")

    with pytest.raises(SystemExit):
        auto.make_today(bad, is_online=lambda: True, sleep=c.sleep, now=c.now, done=lambda: False)
    assert len(n) == auto.MAX_TRIES
    with pytest.raises(SystemExit):  # 밤까지 인터넷이 안 되면 그날은 끝
        auto.make_today(bad, is_online=lambda: False, sleep=c.sleep, now=c.now, done=lambda: False)


def test_not_before_ten():
    c = Clock(3)
    assert auto.make_today(lambda: pytest.fail("아직 이름"), is_online=lambda: True, sleep=c.sleep, now=c.now, done=lambda: False) is None


def test_made_while_waiting():
    c = Clock()
    assert (
        auto.make_today(
            lambda: pytest.fail("이미 있음"),
            is_online=lambda: False,
            sleep=c.sleep,
            now=c.now,
            done=lambda: c.t.hour >= 11,
        )
        is None
    )


def test_plist():
    p = plistlib.loads(Path("ops/launchd/com.commerce_ai.trend_surge.plist").read_bytes())
    hours = [x["Hour"] for x in p["StartCalendarInterval"]]
    assert (
        hours[0] == 10
        and len(hours) > 1
        and p["RunAtLoad"] is True
        and p["ProgramArguments"][-1] == "scripts.update_trend_surge"
    )
