"""저녁 야식 카드와 '요즘 찾는 야식' (2026-12-31 사용자: '저녁 시간에는 야식 카드를 보여 드리고 야식 트렌드가 뜨게').

- 저녁 6시부터 새벽 2시까지 첫 화면의 앞 두 장이 야식이다: 요즘 찾는 야식(상품) + 오늘 밤 만들기(레시피). 뒤 두 장은 낮 카드.
- '요즘 찾는'은 네이버 검색 최근 7일 평균 ÷ 앞선 4주 평균이 RISE 이상일 때만 쓴다. 야식은 금·토에 몰려 최근 3일로 재면
  주말마다 오른 것처럼 보인다. 데이터랩은 하루 단위라 '밤에 인기'라고는 말하지 않는다.
- 도착일·술·안주·효능 말은 쓰지 않는다. 상품은 '야식으로 먹기 좋은 것', 오늘 밤은 레시피에만 쓴다.
- 파일: night_examples_<날짜>.json(카드 네 장) · night_trend_<날짜>.json(검색 배수). trend_examples_ 로 시작하면 화면 빌드가 낮 카드로 가져간다.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FOODS = ROOT / "data" / "night_foods.csv"
KST = dt.timezone(dt.timedelta(hours=9))
START, END = 18, 2  # 저녁 6시 ~ 새벽 2시
RISE = 1.3
RECENT, BEFORE = 7, 28
LAST_YEAR = 364  # 요일이 맞는 작년 같은 때
FRESH_DAYS = 3  # 검색 배수를 이만큼까지 쓴다
REST_DAYS = 14  # 한 번 나온 야식이 쉬는 날
SLOT_FIND, SLOT_COOK = "요즘 찾는 야식", "오늘 밤 만들기"
_TREND = re.compile(r"^night_trend_(\d{4}-\d{2}-\d{2})\.json$")


# ── 시각 ───────────────────────────────────────────────────────────────────
def now_kst() -> dt.datetime:
    return dt.datetime.now(KST)


def evening(now: dt.datetime | None = None) -> tuple[bool, dt.date, dt.datetime]:
    """(야식 시간인가, 어느 날 밤인가, 다음에 바뀌는 시각). 자정이 지나면 전날 밤이다."""
    now = (now or now_kst()).astimezone(KST)
    at = lambda day, hour: dt.datetime.combine(day, dt.time(hour), KST)  # noqa: E731
    if now.hour < END:
        return True, now.date() - dt.timedelta(days=1), at(now.date(), END)
    if now.hour >= START:
        return True, now.date(), at(now.date() + dt.timedelta(days=1), END)
    return False, now.date(), at(now.date(), START)


# ── 목록 ───────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def foods() -> tuple[dict, ...]:
    split = lambda s: tuple(x for x in (s or "").split("|") if x)  # noqa: E731
    with open(FOODS, encoding="utf-8", newline="") as fh:
        return tuple(
            dict(r, months=tuple(map(int, split(r["months"]))), ways=split(r["ways"]), when=split(r["when"]))
            for r in csv.DictReader(fh)
        )


def in_season(food: dict, day: dt.date) -> bool:
    return not food["months"] or day.month in food["months"]


# ── 검색 배수 ──────────────────────────────────────────────────────────────
def ratio(points: dict[str, float], end: dt.date) -> float | None:
    """최근 7일 평균 ÷ 앞선 4주 평균. 앞선 4주 가운데 나흘 넘게 비어 있으면 None — 드문 검색어는 배수가 튄다."""

    def mean(first: int, count: int) -> float:
        return sum(points.get((end - dt.timedelta(days=first + n)).isoformat(), 0.0) for n in range(count)) / count

    before = mean(RECENT, BEFORE)
    days = sum(1 for n in range(BEFORE) if points.get((end - dt.timedelta(days=RECENT + n)).isoformat()))
    return round(mean(0, RECENT) / before, 2) if before > 0 and days >= BEFORE - 3 else None


def measure(datalab, end: dt.date, names: list[str] | None = None) -> dict:
    """{until, rows: [{name, ratio, last_year}]} — 이름마다 따로 물어 큰 검색어에 눌리지 않게 한다."""
    start = end - dt.timedelta(days=LAST_YEAR + RECENT + BEFORE)
    rows = []
    for name in names or [f["name"] for f in foods()]:
        points = datalab.series([name], start.isoformat(), end.isoformat()).get(name) or {}
        if (now := ratio(points, end)) is not None:
            rows.append({"name": name, "ratio": now, "last_year": ratio(points, end - dt.timedelta(days=LAST_YEAR))})
    return {"until": end.isoformat(), "rows": sorted(rows, key=lambda r: -r["ratio"])}


def _folder(path: Path | None) -> Path:
    from app.services.trends import examples

    return path or examples.folder()


def load(day: dt.date | None = None, path: Path | None = None) -> dict | None:
    """가장 최근에 잰 배수. 사흘이 지났으면 None — 지난 숫자를 '요즘'이라고 하지 않는다."""
    day = day or now_kst().date()
    try:
        names = sorted((p for p in _folder(path).iterdir() if _TREND.match(p.name)), key=lambda p: p.name, reverse=True)
    except OSError:
        return None
    for p in names:
        age = (day - dt.date.fromisoformat(_TREND.match(p.name).group(1))).days
        if age < 0:
            continue
        if age > FRESH_DAYS:
            return None
        try:
            got = json.loads(p.read_text(encoding="utf-8"))
            dt.date.fromisoformat(got["until"])
            if all(isinstance(r["name"], str) and isinstance(r["ratio"], (int, float)) for r in got["rows"]):
                return got
        except OSError, ValueError, KeyError, TypeError:
            continue
    return None


def rising(day: dt.date | None = None, path: Path | None = None) -> dict | None:
    """눈에 띄게 늘어난 야식 {until, rows: [{name, ratio, yearly, find}]}. yearly: 작년 이맘때도 늘었다."""
    got = load(day, path)
    if got is None:
        return None
    known = {f["name"]: f for f in foods()}
    rows = [
        {
            "name": r["name"],
            "ratio": float(r["ratio"]),
            "yearly": bool(r.get("last_year") and r["last_year"] >= RISE),
            "find": known[r["name"]]["use"] != "cook",
        }
        for r in got["rows"]
        if r["ratio"] >= RISE and r["name"] in known
    ]
    return {"until": got["until"], "rows": sorted(rows, key=lambda r: -r["ratio"])[:6]} if rows else None


# ── 카드 ───────────────────────────────────────────────────────────────────
_WAYS = {  # 종류: (배지, 아이콘, 설명, 목적)
    "match": ("오늘 경기", "Trophy", "경기 보면서 먹는 야식", "응원"),
    "rising": (SLOT_FIND, "TrendingUp", "최근 7일 검색이 늘었어요", "야식"),
    "share": ("함께 먹는 야식", "Heart", "둘이 나눠 먹기 좋아요", "나눔"),
    "stock": ("쟁여 둘 야식", "Package", "생각날 때 꺼내 먹어요", "보관"),
}


def question(way: str, food: dict, match: str = "") -> str:
    kw, form = food["name"], food.get("form") or ""
    if way == "match":
        return f"오늘 {match} 경기 보면서 먹을 {kw} 2~3개 추천해 줘"
    if way == "rising":
        return f"요즘 많이 찾는 {kw}, 야식으로 먹기 좋은 {form or '거'} 보여줘"
    if way == "share":
        return f"{kw}, 두 명이 야식으로 먹을 거 추천해 줘"
    return f"{kw}, 야식으로 쟁여 둘 {form or '거'} 추천해 줘"


def _card(way: str, food: dict, match: str = "", relaxed: list[str] | None = None) -> dict:
    from app.services.trends import card_fit, card_plan

    kw = food["name"]
    if way == "cook":
        head = (SLOT_COOK, "ChefHat", "집에서 만드는 야식", "만들기")
        q = f"오늘 밤 야식으로 {kw} 레시피 알려줘"
    else:
        head, q = _WAYS[way], question(way, food, match)
    return {
        "slot": SLOT_COOK if way == "cook" else SLOT_FIND,
        "category": head[0],
        "icon": head[1],
        "keyword": kw,
        "question": q,
        "note": f"{match} 경기" if way == "match" else head[2],
        "kind": "recipe" if way == "cook" else "product",
        **({"dish": True} if way == "cook" else {}),
        "tpl": f"night_{way}",
        "purpose": head[3],
        "material": card_plan.material(kw),
        "family": card_fit.family(kw, card_plan.kinds_of(kw)),
        "relaxed": relaxed or [],
    }


@lru_cache(maxsize=1)
def _holidays() -> frozenset[str]:
    try:
        with open(ROOT / "data" / "event_calendar.csv", encoding="utf-8-sig", newline="") as fh:
            return frozenset(r["date"] for r in csv.DictReader(fh) if r["category"] == "공휴일")
    except OSError, KeyError:
        return frozenset()


def shares(day: dt.date) -> bool:
    """여럿이 먹는 밤 — 금·토요일과 공휴일 전날."""
    return day.weekday() in (4, 5) or (day + dt.timedelta(days=1)).isoformat() in _holidays()


def build(
    day: dt.date, trend: dict | None, recent: set[str], weather: str | None = None, sports: list[dict] | None = None
) -> dict:
    """{칸: [후보 카드]}. recent: 두 주 안에 나온 야식 — 뒤로 보내고 표시를 남긴다(검증이 맨 마지막에만 쓴다)."""
    from app.services.trends import card_photo

    ok = [f for f in foods() if in_season(f, day)]
    turn = lambda rows: rows[k:] + rows[:k] if (k := day.toordinal() % len(rows)) else rows  # noqa: E731

    def order(f: dict) -> tuple[bool, bool, bool]:
        return f["name"] in recent, not (weather and weather in f["when"]), card_photo.photo_of(f["name"]) is None

    shop, cook = [f for f in ok if f["use"] != "cook"], [f for f in ok if f["use"] != "shop"]
    by_name = {f["name"]: f for f in shop}
    picks: list[tuple[str, dict, str]] = []
    for game in sports or []:
        items = [by_name[i] for i in game.get("items") or [] if i in by_name]
        picks += [("match", f, game.get("match") or "") for f in sorted(turn(items) if items else [], key=order)]
    up = [
        by_name[r["name"]]
        for r in (trend or {}).get("rows") or []
        if r["name"] in by_name and "rising" in by_name[r["name"]]["ways"]
    ]
    picks += [("rising", f, "") for f in sorted(up, key=lambda f: f["name"] in recent)]
    for way in ("share", "stock") if shares(day) else ("stock", "share"):
        picks += [(way, f, "") for f in sorted(turn([f for f in shop if way in f["ways"]]), key=order)]
    found, seen = [], set()
    for way, f, match in picks:
        if f["name"] not in seen:
            seen.add(f["name"])
            found.append(_card(way, f, match, ["소재 7일"] if f["name"] in recent else None))
    made = [
        _card("cook", f, relaxed=["소재 7일"] if f["name"] in recent else None) for f in sorted(turn(cook), key=order)
    ]
    return {SLOT_FIND: found[:10], SLOT_COOK: made[:6]}


def recent_names(day: dt.date, path: Path | None = None, days: int = REST_DAYS) -> set[str]:
    out = set()
    for n in range(1, days + 1):
        p = _folder(path) / f"night_examples_{(day - dt.timedelta(days=n)).isoformat()}.json"
        try:
            rows = json.loads(p.read_text(encoding="utf-8"))
        except OSError, ValueError:
            continue
        out |= {r["keyword"] for r in rows if isinstance(r, dict) and str(r.get("tpl") or "").startswith("night_")}
    return out


def compose(night: list[dict], daily: list[dict]) -> list[dict]:
    """야식 두 장 뒤에 낮 카드 두 장 — 같은 식품·소재·사진은 건너뛴다. 때·행사(날씨) 칸과 알뜰 칸이 먼저다."""
    from app.services.trends import card_photo
    from app.services.trends.home_cards import SLOT_EVENT, SLOT_FIND, SLOT_LIFE, SLOT_RISING

    def marks(r: dict) -> set[str]:
        photo = card_photo.photo_of(r.get("keyword"), r.get("question") or "")
        return {x for x in (r.get("keyword"), r.get("material"), photo and f"photo:{photo}") if x}

    out = list(night[:2])
    used = set().union(*(marks(r) for r in out)) if out else set()
    rank = {SLOT_EVENT: 0, SLOT_FIND: 1, SLOT_LIFE: 2, SLOT_RISING: 3}
    for r in sorted(daily, key=lambda r: rank.get(r.get("slot"), 4)):
        if len(out) >= 4:
            break
        if not marks(r) & used:
            out.append(r)
            used |= marks(r)
    return out
