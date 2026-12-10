"""2026-12-10 사용자: 축산물 이력 조회 수를 관리자 화면에 날짜별로 보여 주고, 8,000회를 넘으면 경고 · 한도면 더 부르지 않음."""

from __future__ import annotations

from datetime import datetime

import pytest

from app.services import public_usage
from app.services.livestock import trace

H = {"X-Access-Token": "test-token"}
NOW = datetime(2026, 12, 10, 14, 0, tzinfo=public_usage.KST)


def test_counts_and_status(monkeypatch):
    monkeypatch.setenv("MTRACE_DAILY_LIMIT", "5")
    monkeypatch.setenv("MTRACE_WARN_AT", "3")
    for _ in range(2):
        public_usage.record("mtrace", "call", now=NOW)
    public_usage.record("mtrace", "cache_hit", now=NOW)
    r = public_usage.report(7, now=NOW)["apis"][0]
    assert r["today"] == {"day": "2026-12-10", "calls": 2, "cache_hits": 1, "failures": 0} and r["status"] == "ok"
    public_usage.record("mtrace", "call", now=NOW)
    assert public_usage.report(7, now=NOW)["apis"][0]["status"] == "warn"
    for _ in range(2):
        public_usage.record("mtrace", "call", now=NOW)
    assert public_usage.report(7, now=NOW)["apis"][0]["status"] == "over" and public_usage.over_limit(now=NOW)
    assert public_usage.limits() == (5, 3)


def test_defaults():
    assert public_usage.limits() == (10000, 8000)


def test_trace_stops_at_limit(monkeypatch):
    monkeypatch.setenv("MTRACE_DAILY_LIMIT", "0")
    monkeypatch.setenv("MTRACE_SERVICE_KEY", "dummy")
    trace._CACHE.clear()
    called = []
    import requests

    monkeypatch.setattr(requests, "get", lambda *a, **k: called.append(1))
    r = trace.handle("002123456789 한우 맞아?")
    assert r["kind"] == "unavailable" and called == []          # 한도에 닿으면 부르지 않음


def test_admin_api_and_pages(admin_client, monkeypatch):
    assert admin_client.get("/admin/api/public-usage").status_code == 401
    public_usage.record("mtrace", "call")
    d = admin_client.get("/admin/api/public-usage?days=7", headers=H).json()
    m = next(a for a in d["apis"] if a["api"] == "mtrace")
    assert m["today"]["calls"] == 1 and m["limit"] == 10000 and m["warn_at"] == 8000 and m["label"].startswith("축산물 이력")
    page = admin_client.get("/admin/ai", headers=H)
    assert page.status_code in (200, 303)


@pytest.mark.parametrize("path", ["app/admin/web/ai.html", "app/admin/web/admin.html"])
def test_pages_show_public_usage(path):
    html = open(path, encoding="utf-8").read()
    assert "/admin/api/public-usage" in html
