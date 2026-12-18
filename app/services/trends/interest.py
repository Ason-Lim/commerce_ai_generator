"""식품 하나의 검색 관심이 지금 어디쯤인지 — 네이버 데이터랩 통합검색 추이 (2026-12-17 사용자 질문 T-01~03).

식품 순위 파일(온라인 장보기 검색)에는 탕후루·요아정처럼 매장에서 먹는 음식이 없다 → 공식 데이터랩 검색어 트렌드로 잰다.
- 값은 그 식품의 최근 5년 중 가장 높던 4주를 1로 본 비율이다. 검색량·판매량·매장 수가 아니다.
- 위치는 물을 때마다 자료에서 읽는다 (문장에 고정하지 않음). 앞으로의 예측은 하지 않는다.
- 끝나지 않은 이번 주는 빼고 센다. 자료가 모자라면 None — 부르는 쪽이 '모른다'고 답한다.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import statistics
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

log = logging.getLogger(__name__)
URL = "https://openapi.naver.com/v1/datalab/search"
WEEKS = 260  # 최근 5년
TIMEOUT = 4.0
TEEN = ("2",)  # 데이터랩 연령 코드: 13~18세
ALL_AGES = None  # 나이를 가리지 않음
KST = dt.timezone(dt.timedelta(hours=9))

# 설·추석 당일 (음력 1-1 · 8-15) — 명절 앞에 몰리는 식품을 '유행이 지났다'고 읽지 않게
HOLIDAYS = tuple(
    dt.date.fromisoformat(d)
    for d in (
        "2022-02-01",
        "2022-09-10",
        "2023-01-22",
        "2023-09-29",
        "2024-02-10",
        "2024-09-17",
        "2025-01-29",
        "2025-10-06",
        "2026-02-17",
        "2026-09-25",
        "2027-02-07",
        "2027-09-15",
    )
)
BOOM = 4.0  # 최고 4주가 평소(중앙값)의 4배 이상이면 '유행한 적이 있는 식품'
_CACHE: dict = {}
_LOCK = threading.Lock()


def today_kst() -> dt.date:
    return dt.datetime.now(KST).date()


def client_from_env(timeout: float = TIMEOUT, tries: int = 2) -> Callable[[dict], dict | None] | None:
    """(요청 본문) -> 응답 — 키가 없으면 None. 실패는 None (화면을 오래 붙잡지 않게 다시 시도하지 않음)."""
    import os

    cid = (os.environ.get("NAVER_CLIENT_ID") or "").strip()
    secret = (os.environ.get("NAVER_CLIENT_SECRET") or "").strip()
    if not cid or not secret:
        return None

    def post(body: dict) -> dict | None:
        req = urllib.request.Request(
            URL,
            data=json.dumps(body).encode(),
            headers={
                "X-Naver-Client-Id": cid,
                "X-Naver-Client-Secret": secret,
                "Content-Type": "application/json",
            },
        )
        for left in reversed(
            range(tries)
        ):  # 시간 초과만 한 번 더 (12-17 실제 조회: 짧은 사이 여러 번 물으면 가끔 늦음)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                log.warning("datalab interest failed: HTTP %s", exc.code)
                return None
            except (OSError, ValueError) as exc:
                log.warning("datalab interest failed: %s", type(exc).__name__)
                if not left:
                    return None
        return None

    return post


def last_week(today: dt.date) -> dt.date:
    """끝난 마지막 주의 월요일 (데이터랩 주는 월요일 시작, 자료는 전날까지)."""
    return today - dt.timedelta(days=today.weekday() + 7)


def _ask(post, groups: dict[str, list[str]], start: dt.date, end: dt.date, ages=None) -> dict[str, list[float]] | None:
    body = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "timeUnit": "week",
        "keywordGroups": [{"groupName": k, "keywords": v[:20]} for k, v in groups.items()],
    }
    if ages:
        body["ages"] = list(ages)
    key = json.dumps(body, ensure_ascii=False, sort_keys=True)
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    data = post(body)
    if not data or "results" not in data:
        return None
    n = (end - start).days // 7 + 1
    out = {}
    for res in data["results"]:
        pts = {p["period"]: float(p["ratio"]) for p in res.get("data") or []}
        out[res["title"]] = [pts.get((start + dt.timedelta(weeks=i)).isoformat(), 0.0) for i in range(n)]
    with _LOCK:
        if len(_CACHE) > 500:
            _CACHE.clear()
        _CACHE[key] = out
    return out


def position(values: list[float], end: dt.date) -> dict | None:
    """주별 값(마지막이 end 주) → {'stage', 'pct', 'peak', 'trend', 'before', 'yoy', 'months'} 또는 None (자료 부족).

    stage: holiday 설·추석 앞에 몰림 · season 철마다 · turned 석 달 안에 정점을 찍고 꺾임 · growing 작년 같은 때보다 늘어남 ·
           steady 꾸준 · peak 정점 부근 ·
           rising 오르는 중 · over 유행이 지나감 · cooling 내려가는 중 · low 낮게 유지
    yoy: 최근 4주 ÷ 작년 같은 4주. months: 최근 3년 달별 평균 ÷ 가장 높은 달 ('연말에 많이 먹어?'에 쓴다)
    """
    if len(values) < 60 or sum(v > 0 for v in values) < 12:
        return None
    r = [sum(values[max(0, i - 3) : i + 1]) / min(4, i + 1) for i in range(len(values))]
    top = max(r)
    at, now = r.index(top), r[-1]
    if top <= 0:
        return None
    q, h = r[-14], r[-27]  # 13주 전 · 26주 전
    pct = now / top
    before = None
    if at >= 40:  # 유행 전 1년의 평소값 — 거의 0이면 배수를 말하지 않는다
        pre = statistics.median(r[max(0, at - 78) : max(1, at - 26)])
        before = now / pre if pre >= top * 0.01 else None
    if now <= q * 0.75 or now <= max(r[-14:]) * 0.7:  # 석 달 사이 높았다가 꺾인 것도 줄어드는 중이다
        trend = "down"
    else:
        trend = "up" if now >= q * 1.5 and now >= r[-5] else "flat"
    last = r[-53]
    yoy = now / last if last >= top * 0.02 else None
    months = _months(values, end)
    if max(months, key=months.get) in (1, 2, 8, 9, 10) and _holiday(values, end):
        stage = "holiday"
    elif _season(r, top):
        stage = "season"
    elif (
        2 <= len(r) - 1 - at <= 16
        and 0.2 <= pct <= 0.8
        and trend == "down"
        and yoy
        and yoy >= 1.2
        and r[-1] < r[-2] < r[-3] < r[-4]
    ):
        #   (지금도 3주째 계속 내려가는 중일 때만 — 해마다 오는 짧은 봉우리 뒤 평소로 돌아온 것은 '작년보다 늘어남')
        #   (작년보다 늘어난 식품만 — 처음 반짝 오르고 꺼진 유행은 지금처럼 '내려가는 중')
        # 2026-12-18 사용자 결정(설문 응답 2 '과일모찌 내려가는 중'): 석 달 안에 정점을 찍고 내려가는 중이면
        #   '작년보다 늘었다'(growing)보다 '오르다 꺾임'이 먼저다
        stage = "turned"
    elif pct >= 0.2 and pct < 0.7 and yoy and yoy >= 1.2 and r[-53] >= r[-105]:
        stage = "growing"
    elif pct >= 0.2 and top < BOOM * max(statistics.median(r), top * 1e-6):
        stage = "steady"
    elif pct >= 0.7:
        stage = "peak"
    elif pct >= 0.1 and trend == "up" and now >= h * 1.3:
        stage = "rising"
    elif pct < 0.1:
        stage = "over"
    else:
        stage = "cooling" if now <= h * 0.8 or trend == "down" else "low"
    peak = end - dt.timedelta(weeks=len(r) - 1 - at)
    return {
        "stage": stage,
        "pct": pct,
        "peak": peak.isoformat(),
        "trend": trend,
        "before": before,
        "yoy": yoy,
        "months": months,
    }


def _months(values: list[float], end: dt.date) -> dict[int, float]:
    by: dict[int, list[float]] = {}
    for i, v in enumerate(values[-156:]):
        day = end - dt.timedelta(weeks=min(len(values), 156) - 1 - i) + dt.timedelta(days=3)
        by.setdefault(day.month, []).append(v)
    avg = {m: sum(v) / len(v) for m, v in by.items()}
    top = max(avg.values(), default=0) or 1
    return {m: round(v / top, 3) for m, v in avg.items()}


def _holiday(values: list[float], end: dt.date) -> bool:
    """최근 네 번의 설·추석 가운데 세 번 이상, 명절 앞 5주의 최고가 앞뒤 평소의 두 배를 넘었다."""
    n, hits, seen = len(values), 0, 0
    for day in [h for h in HOLIDAYS if h <= end][-4:]:
        at = n - 1 - (end - (day - dt.timedelta(days=day.weekday()))).days // 7
        if at < 14:
            continue
        around = values[at - 14 : at - 7] + values[at + 3 : at + 10]
        seen += 1
        hits += max(values[at - 5 : at + 1]) >= 2 * max(statistics.median(around), 1e-9)
    return seen >= 3 and hits >= 3


def _season(r: list[float], top: float) -> bool:
    """해마다 비슷한 때 오르내리는 식품 — 최근 3년 모두 같은 철에, 그 전의 두 배 넘게 올랐다."""
    n = len(r)
    if n < 52 * 3 + 35:
        return False
    tops = [max(range(n - 52 * (k + 1), n - 52 * k), key=lambda i: r[i]) for k in range(3)]
    if any(r[b] < top * 0.2 or r[b] < 2 * min(r[b - 34 : b - 17]) for b in tops):
        return False
    gap = [abs(b % 52 - tops[0] % 52) for b in tops]
    return all(min(g, 52 - g) <= 8 for g in gap)


LONG_START = dt.date(2016, 1, 4)  # 데이터랩 자료가 있는 첫 월요일


def _older_peak(values: list[float]) -> bool:
    """5년 창의 첫머리가 이미 높고 그 뒤로 내려가는 모양 — 진짜 정점이 창보다 앞일 수 있다 (사람 답이 아니라 자료 모양만 본다)."""
    r = [sum(values[max(0, i - 3) : i + 1]) / min(4, i + 1) for i in range(len(values))]
    top = max(r, default=0)
    if top <= 0:
        return False
    return r.index(top) <= 52 and statistics.fmean(r[:8]) >= top * 0.4


def look(names: list[str], post=None, today: dt.date | None = None, teen: bool = False) -> dict | None:
    """한 식품(여러 이름)의 지금 위치 — {'stage', …, 'until', 'since'(긴 기간으로 봤을 때), 'teen'(10대, 물을 때만)}."""
    post = post or client_from_env()
    if post is None or not names:
        return None
    end = last_week(today or today_kst())
    start = end - dt.timedelta(weeks=WEEKS - 1)
    got = _ask(post, {"food": names}, start, end + dt.timedelta(days=6))
    if not got or "food" not in got:
        return None
    pos = position(got["food"], end)
    if pos and _older_peak(got["food"]):
        # 2026-12-18 사용자 결정 2번: 흑당버블티처럼 정점이 5년보다 앞이면 창 안의 작은 봉우리를 정점으로 잡는다 —
        #   그 모양일 때만 2016년부터 다시 보고, 정점이 창보다 앞이면 그 판정을 쓴다
        weeks = (end - LONG_START).days // 7 + 1
        longer = _ask(post, {"food": names}, end - dt.timedelta(weeks=weeks - 1), end + dt.timedelta(days=6))
        lp = position(longer["food"], end) if longer and "food" in longer else None
        if lp and dt.date.fromisoformat(lp["peak"]) < start:
            pos = dict(lp, since=LONG_START.year, short_stage=pos["stage"])
    if pos and teen:
        young = _ask(post, {"food": names}, start, end + dt.timedelta(days=6), TEEN)
        tp = position(young["food"], end) if young and "food" in young else None
        if tp:
            pos = dict(pos, teen={"stage": tp["stage"], "trend": tp["trend"], "pct": tp["pct"], "peak": tp["peak"]})
    return dict(pos, until=(end + dt.timedelta(days=6)).isoformat()) if pos else None


def shop_signal(keyword: str, rank_dir=None, days: int = 14) -> dict | None:
    """2026-12-18 사용자 결정 4번: 온라인 장보기 검색 순위(네이버 식품 순위 파일)에서 최근 2주 — 사려고 찾는 관심.
    {'rank': 최근 2주 가장 좋은 순위 또는 None(500위 밖), 'direction': up·down·flat·none, 'until'} · 순위 파일이 없으면 None."""
    from app.services.trends import period

    if rank_dir is None:
        rank_dir, _kind = period.rank_dir_from_env()
    if not rank_dir:
        return None
    files = period.rank_files(rank_dir)
    have = sorted(files)[-days * 2 :]
    if len(have) < days:
        return None
    key = keyword.replace(" ", "")

    def rank_on(d: str) -> int | None:
        got = period.read_ranks(files[d]) or {}
        return next((r for k, r in got.items() if k.replace(" ", "") == key), None)

    series = [rank_on(d) for d in have]
    recent, before = series[-days:], series[:-days]
    best = min((r for r in recent if r is not None), default=None)
    if best is None and all(r is None for r in before):
        return {"rank": None, "direction": "none", "until": have[-1]}

    def avg(xs):
        return statistics.fmean([x if x is not None else period.TOP + 1 for x in xs]) if xs else period.TOP + 1

    a, b = avg(recent), avg(before)
    direction = "up" if b - a >= 30 else "down" if a - b >= 30 else "flat"
    return {"rank": best, "direction": direction, "until": have[-1]}


def status(names: list[str], post=None, today: dt.date | None = None) -> str:
    """'ok' · 'none'(자료에 검색이 없음) · 'failed'(자료를 불러오지 못함) — 둘을 섞어 말하지 않으려고."""
    post = post or client_from_env()
    if post is None or not names:
        return "failed"
    end = last_week(today or today_kst())
    got = _ask(post, {"food": names}, end - dt.timedelta(weeks=WEEKS - 1), end + dt.timedelta(days=6))
    if got is None:
        return "failed"
    return "ok" if any(got.get("food") or []) else "none"


def look_many(foods: dict[str, list[str]], post=None, today: dt.date | None = None) -> dict[str, dict | None]:
    """{이름: 위치} — 여러 식품을 따로 잰다 (서로의 크기는 견주지 않음)."""
    post = post or client_from_env()
    if post is None:
        return {n: None for n in foods}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(foods, pool.map(lambda n: look(foods[n], post, today), foods)))


def versus(
    base: list[str], others: dict[str, list[str]], post=None, today: dt.date | None = None, ages=TEEN
) -> list[dict]:
    """최근 4주 검색 관심을 base 와 견준다 — [{'name','times','trend'}] 많은 순.

    데이터랩은 한 요청 안에서만 크기를 견줄 수 있어, 묶음마다 base 를 함께 넣고 base 로 나눈다.
    """
    post = post or client_from_env()
    if post is None or not base:
        return []
    end = last_week(today or today_kst())
    start, stop = end - dt.timedelta(weeks=15), end + dt.timedelta(days=6)
    names = list(others)
    chunks = [names[i : i + 4] for i in range(0, len(names), 4)]

    def one(chunk):
        return _ask(post, {"__base": base, **{n: others[n] for n in chunk}}, start, stop, ages)

    with ThreadPoolExecutor(max_workers=3) as pool:
        got = list(pool.map(one, chunks))
    out = []
    for res in got:
        b = sum((res or {}).get("__base", [])[-4:]) / 4
        if not b:
            continue
        for n, v in res.items():
            if n == "__base":
                continue
            now, was = sum(v[-4:]) / 4, sum(v[:4]) / 4
            trend = "up" if now >= max(was, 1e-9) * 1.5 else "down" if now <= was * 0.7 else "flat"
            out.append({"name": n, "times": now / b, "trend": trend})
    return sorted(out, key=lambda x: -x["times"])
