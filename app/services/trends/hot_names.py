"""급상승 검색어를 손님이 읽기 쉽게 (2026-12-24 사용자 요청) — 표는 data/hot_names.csv.

* display: 띄어 쓴 화면 이름. 상품을 찾을 때는 늘 원래 검색어를 쓴다.
* what: 무엇인지 한 줄. 표에 있는 것만 보이고, 모르면 비운다 (짐작하지 않는다).
* aliases: 같은 상품을 부르는 다른 검색어. 한 카드로 묶되 배수는 더하거나 평균 내지 않는다.
* event: 행사 달력의 날짜 ('동지 12/22'). 검색이 늘어난 까닭이라고 말하지 않는다.
* more: 두 번째 버튼 '고르는 법'이 물을 말. 고르는 법을 답할 식품을 모르면 비운다 (모르는 상표를 AI가 지어내 설명하지 않게).
외부 호출 없음.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[3] / "data" / "hot_names.csv"
# 원료·제품 번호가 붙은 이름('코앤삼백초lhf618')은 식품 이름으로 읽히지 않는다 — '귤10kg'·'mct오일' 은 그대로 둔다
_CODE = re.compile(r"[a-z]{2,}-?\d{3,}", re.I)
_GIFT = re.compile(r"^(\S{2,}?)(선물세트)$")
_SIZE = re.compile(r"\s*\d+(?:\.\d+)?(?:kg|g|개|팩|봉|박스)$", re.I)
EVENT_BEFORE, EVENT_AFTER = 14, 3        # 행사 14일 전부터 3일 뒤까지만 날짜를 붙인다


def norm(keyword: str | None) -> str:
    return re.sub(r"\s+", "", keyword or "").lower()


@lru_cache(maxsize=4)
def _read(path: str, _mtime: float) -> dict[str, dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = csv.DictReader(line for line in fh if not line.startswith("#"))
        return {norm(r["keyword"]): {k: (v or "").strip() for k, v in r.items() if k} for r in rows}


def table() -> dict[str, dict]:
    try:
        return _read(str(DEFAULT), DEFAULT.stat().st_mtime)
    except OSError:
        return {}


def find(keyword: str | None) -> dict | None:
    return table().get(norm(keyword))


def hidden(keyword: str) -> bool:
    return bool(_CODE.search(keyword or ""))


def group(keyword: str) -> str:
    return (find(keyword) or {}).get("group") or norm(keyword)


def display(keyword: str) -> str:
    if row := find(keyword):
        return row["display"] or keyword
    return _GIFT.sub(r"\1 \2", keyword)


def _more(keyword: str) -> dict | None:
    from app.services.ai import guides
    from app.services.trends import examples

    row = find(keyword) or {}
    food, plain = row.get("guide"), _SIZE.sub("", keyword)
    # 표에 없으면 고르는 법 자료가 있거나 과일·수산·고기인 것이 분명한 이름만
    if not row and (guides.find(plain) or examples.known_art(plain) in ("fruit", "seafood", "meat")):
        food = plain
    return {"label": "고르는 법", "ask": f"{food} 고를 때 뭘 봐야 해?"} if food else None


def _events(day: str | None) -> list[dict]:
    from app.services.trends import tags

    try:
        today = dt.date.fromisoformat(day or "")
    except ValueError:
        return []
    out = []
    for e in tags.season_events(today - dt.timedelta(days=EVENT_AFTER)):
        ahead = (dt.date.fromisoformat(e["date"]) - today).days
        if e["date"] == e["end_date"] and ahead <= EVENT_BEFORE:       # 날짜가 하루로 정해진 행사만
            out.append(e)
    return out


def _event(keyword: str, events: list[dict]) -> str | None:
    from app.services.trends import tags

    kw = norm(keyword)
    hits = [e for e in events if tags.season_match(kw, [e])]
    if not hits:
        return None
    e = min(hits, key=lambda e: (not (e["stem"] and e["stem"] in kw), e["date"]))      # 이름에 든 행사가 먼저
    day = dt.date.fromisoformat(e["date"])
    return f"{e['event']} {day.month}/{day.day}"


def labels(keyword: str, events: list[dict]) -> dict:
    return {"display": display(keyword), "what": (find(keyword) or {}).get("what") or None, "aliases": [],
            "event": _event(keyword, events), "more": _more(keyword)}


def events_for(day: str | None) -> list[dict]:
    try:
        return _events(day)
    except Exception:  # noqa: BLE001 — 날짜 표시는 덤: 달력을 못 읽어도 목록은 그대로
        return []


def brands() -> dict[str, str]:
    """{띄어쓰기 없는 이름: 검색어} — 이름만으로 알기 어려운 상표·별명·판매자 이름."""
    return {k: r["keyword"] for k, r in table().items() if r.get("brand")}


def product_names(query: str | None) -> dict | None:
    """상표·별명·판매자 이름으로 찾을 때 상품명에 있어야 하는 이름 — {'name', 'find': [...], 'other': 칸 이름 | None}.
    2026-12-24 사용자 PDF: '지리델피아'에 필라델피아 치즈케익을, '한효주 김'에 다른 상표 김을 먼저 권했다."""
    row = find(query)
    if not row or not row.get("brand"):
        return None
    return {"name": row["display"] or row["keyword"],
            "find": [n.strip() for n in (row.get("find") or row["display"] or row["keyword"]).split("|") if n.strip()],
            "other": row.get("other") or None}


def in_title(name: str, title: str | None) -> bool:
    """이름의 낱말이 모두 상품명에 있나 — 띄어쓰기는 보지 않는다 ('소문난 할머니김' ~ '소문난할머니김 수제 파래')."""
    flat = norm(title)
    return norm(name) in flat or all(w.lower() in flat for w in name.split())


def only_named(query: str | None, cards: list[dict]) -> list[dict]:
    """보던 후보를 다시 고르거나 더 찾을 때도 이름이 맞는 상품만. 표에 없는 검색어는 그대로."""
    row = product_names(query)
    return [c for c in cards if any(in_title(n, c.get("title")) for n in row["find"])] if row else cards


def about(query: str | None) -> dict | None:
    """상품을 찾은 말이 이름만으로 알기 어려운 뜨는 식품이면 {'line', 'more'} — 대화의 상품 화면에 붙인다."""
    row = find(query)
    if not row or not row.get("brand") or not row.get("what"):
        return None
    name = row["display"] or row["keyword"]
    from app.services.ai import guides

    return {"line": f"**{name}**{guides._eun(name)[len(name):]} {row['what']}", "more": _more(row["keyword"])}
