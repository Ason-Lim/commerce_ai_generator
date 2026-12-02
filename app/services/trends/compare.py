"""키워드 비교 (2026-12-02 화면 나누기 3단계) — 2~4개 키워드를 같은 날짜 축에, 지표마다 따로.

- 검색 관심: 데이터랩을 **한 요청**으로 함께 조회한다. 데이터랩은 한 요청 안의 최댓값을 100 으로 두므로
  같은 요청 안에서만 크기를 견줄 수 있다 (다른 조회·다른 기간의 숫자와 비교하지 않음, 절대 검색량 아님).
- 식품 순위: 실제 순위 그대로 (지수로 바꾸지 않음).
- 기준일(end) 뒤 자료는 읽지 않는다. 데이터랩은 전날까지만 있다.
- 같은 조건의 데이터랩 결과는 6시간 동안 다시 쓴다 (새로고침마다 호출하지 않음).
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

from app.services.trends import period

MAX_KEYWORDS = 4
DEFAULT_DAYS = 90
CACHE_SEC = 6 * 3600
_CACHE: dict[tuple, tuple[float, dict]] = {}
DATALAB_NOTE = ("검색 관심은 고른 키워드를 한 번에 조회한 데이터랩 상대지수예요 — 이 기간·이 묶음 안의 가장 큰 값이 100. "
                "같은 그래프 안에서만 크기를 견줄 수 있고, 다른 조회 결과의 숫자와는 비교하지 않아요. 검색 횟수가 아니에요.")


def parse_keywords(raw: str | None) -> list[str]:
    out: list[str] = []
    for k in (raw or "").split(","):
        k = k.strip()
        if k and k not in out:
            out.append(k[:60])
    return out[:MAX_KEYWORDS]


def window(start: str | None, end: str | None, last_rank_day: str | None, today: dt.date) -> tuple[str, str]:
    e = dt.date.fromisoformat(end) if end else (dt.date.fromisoformat(last_rank_day) if last_rank_day else today)
    e = min(e, today)
    s = dt.date.fromisoformat(start) if start else e - dt.timedelta(days=DEFAULT_DAYS - 1)
    if s > e:
        s = e
    return s.isoformat(), e.isoformat()


def _datalab(keywords: list[str], start: str, end: str, datalab, today: dt.date) -> dict:
    if datalab is None:
        return {"status": "off", "why": "데이터랩 키가 없어 검색 관심은 못 그려요 (관리자 로그인·NAVER_CLIENT_ID 필요).", "series": {}}
    dl_end = min(dt.date.fromisoformat(end), today - dt.timedelta(days=1)).isoformat()
    if dl_end < start:
        return {"status": "none", "why": "데이터랩은 전날까지만 있어 이 기간엔 자료가 없어요.", "series": {}}
    key = (tuple(keywords), start, dl_end)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return dict(hit[1], cached=True)
    got = datalab.series(keywords, start, dl_end)          # 4개 이하 = 한 요청
    series = {k: sorted([d, round(v, 2)] for d, v in (got.get(k) or {}).items()) for k in keywords}
    missing = [k for k in keywords if not series[k]]
    res = {"status": "ok" if not missing else ("partial" if len(missing) < len(keywords) else "error"),
           "start": start, "end": dl_end, "series": series, "missing": missing, "note": DATALAB_NOTE,
           "errors": list(getattr(datalab, "errors", []) or [])[-3:]}
    if res["status"] != "error":
        _CACHE[key] = (time.time(), res)
    return res


def compare(keywords: list[str], rank_dir: str | Path | None, *, surge_dir=None, start: str | None = None,
            end: str | None = None, datalab=None, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    hist = {k: period.keyword_history(k, rank_dir, end=end, surge_dir=surge_dir) if rank_dir else None for k in keywords}
    last = max((h["series"][-1][0] for h in hist.values() if h and h["series"]), default=None)
    s, e = window(start, end, last, today)
    rows, rank = [], {}
    for k in keywords:
        h = hist[k] or {"series": [], "surge_days": []}
        ser = [x for x in h["series"] if s <= x[0] <= e]
        rank[k] = ser
        known = [(d, r) for d, r, _ in ser if r is not None]
        best = min(known, key=lambda x: (x[1], x[0])) if known else None
        surge = [x for x in h.get("surge_days") or [] if s <= x["date"] <= e]
        rows.append({"keyword": k, "days_listed": len(known), "observed": len(ser),
                     "best": {"date": best[0], "rank": best[1]} if best else None,
                     "first": known[0] if known else None, "last": known[-1] if known else None,
                     "surge_days": len(surge), "last_surge": surge[-1]["date"] if surge else None})
    dl = _datalab(keywords, s, e, datalab, today)
    for r in rows:
        pts = dl.get("series", {}).get(r["keyword"]) or []
        top = max(pts, key=lambda p: (p[1], p[0])) if pts else None
        r["interest_peak"] = {"date": top[0], "ratio": top[1]} if top else None
    return {"keywords": keywords, "start": s, "end": e, "rank": rank, "rows": rows, "datalab": dl,
            "rank_note": "식품 순위는 실제 순위예요 (1위가 위, 끊긴 곳 = 500위 밖 또는 자료 없는 날)."}
