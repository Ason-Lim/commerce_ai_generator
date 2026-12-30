"""공공데이터포털 조회 수 (2026-12-10 사용자: 축산물 이력 조회가 하루 한도에 가까워지면 관리자 화면에서 알기).

* 날짜(한국 시간)·서비스별로 실제 호출 · 저장본 재사용(하루 캐시) · 실패를 센다.
* 한도·경고선: .env MTRACE_DAILY_LIMIT(기본 10,000 — 개발계정) · MTRACE_WARN_AT(기본 8,000).
  한도에 닿으면 그날은 더 부르지 않는다 (어차피 거절되므로 — 고객에게는 '지금은 불러올 수 없어요').
* 저장 위치: AI 결과 저장소와 같은 SQLite (AI_CACHE_DB). 기록이 실패해도 서비스는 그대로.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))
DDL = """
CREATE TABLE IF NOT EXISTS public_api_usage (
  day       TEXT NOT NULL,
  api       TEXT NOT NULL,
  calls     INTEGER NOT NULL DEFAULT 0,
  cache_hits INTEGER NOT NULL DEFAULT 0,
  failures  INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, api)
)"""
LABELS = {"mtrace": "축산물 이력 조회 (축산물통합이력정보)", "haccp": "HACCP 제품별 인증 조회",
          "openai_ingredient_search": "원재료 웹 검색 (OpenAI, 유료)"}
_ready: set[str] = set()
_warned: set[tuple[str, str]] = set()


def _conn():
    from app.services.ai import cache as ai_cache

    conn = ai_cache._conn()
    p = str(ai_cache.path())
    if p not in _ready:
        conn.execute(DDL)
        conn.commit()
        _ready.add(p)
    return conn


def today(now: datetime | None = None) -> str:
    return (now or datetime.now(KST)).astimezone(KST).strftime("%Y-%m-%d")


def _int_env(name: str, default: int) -> int:
    try:
        return int((os.getenv(name) or "").strip() or default)
    except ValueError:
        return default


def limits(api: str = "mtrace") -> tuple[int, int]:
    """(하루 한도, 경고선)."""
    if api == "openai_ingredient_search":           # 2026-12-30: 유료라 한도가 따로 있다 (ingredient_search.py)
        from app.services.commerce import ingredient_search

        return ingredient_search.daily(), max(1, ingredient_search.daily() * 8 // 10)
    lim = _int_env("MTRACE_DAILY_LIMIT", 10000)
    return lim, min(_int_env("MTRACE_WARN_AT", 8000), lim)


def record(api: str, what: str = "call", *, now: datetime | None = None) -> None:
    """what: call · cache_hit · failure."""
    col = {"call": "calls", "cache_hit": "cache_hits", "failure": "failures"}[what]
    day = today(now)
    try:
        with _conn() as conn:
            conn.execute(f"INSERT INTO public_api_usage(day, api, {col}) VALUES (?, ?, 1) "
                         f"ON CONFLICT(day, api) DO UPDATE SET {col} = {col} + 1", (day, api))
    except Exception:  # noqa: BLE001
        log.warning("공공데이터 조회 수 기록 실패", exc_info=True)
        return
    if what == "call" and (day, api) not in _warned and calls_today(api, now=now) >= limits(api)[1]:
        _warned.add((day, api))
        log.warning("%s 오늘 조회 %s회 — 경고선(%s회)을 넘었어요."
                    + ("" if api.startswith("openai") else " 공공데이터포털 운영계정 전환을 확인하세요."),
                    LABELS.get(api, api), calls_today(api, now=now), limits(api)[1])


def calls_today(api: str = "mtrace", *, now: datetime | None = None) -> int:
    try:
        with _conn() as conn:
            row = conn.execute("SELECT calls FROM public_api_usage WHERE day = ? AND api = ?", (today(now), api)).fetchone()
    except Exception:  # noqa: BLE001
        return 0
    return int(row[0]) if row else 0


def over_limit(api: str = "mtrace", *, now: datetime | None = None) -> bool:
    return calls_today(api, now=now) >= limits(api)[0]


def report(days: int = 30, *, now: datetime | None = None) -> dict:
    """관리자 화면 — 서비스별 오늘 수·한도·상태와 날짜별 수."""
    now = now or datetime.now(KST)
    since = (now.astimezone(KST) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    try:
        with _conn() as conn:
            rows = conn.execute("SELECT day, api, calls, cache_hits, failures FROM public_api_usage WHERE day >= ? "
                                "ORDER BY day", (since,)).fetchall()
    except Exception:  # noqa: BLE001
        rows = []
    out = []
    for api in sorted({r[1] for r in rows} | {"mtrace"}):
        series = [{"day": d, "calls": c, "cache_hits": h, "failures": f} for d, a, c, h, f in rows if a == api]
        lim, warn = limits(api)
        t = next((s for s in series if s["day"] == today(now)), {"calls": 0, "cache_hits": 0, "failures": 0})
        status = "over" if t["calls"] >= lim else "warn" if t["calls"] >= warn else "ok"
        out.append({"api": api, "label": LABELS.get(api, api), "limit": lim, "warn_at": warn, "today": t, "status": status,
                    "peak": max((s["calls"] for s in series), default=0), "series": series})
    return {"days": days, "today": today(now), "apis": out}
