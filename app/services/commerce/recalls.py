"""식약처 회수·판매중지 목록과 이름이 같은 상품 빼기 (2026-12-23 사용자 요청 · 식품안전나라 I0490).

자료: var/nutrition/recalls.csv (scripts/fetch_food_recalls.py 로 미리 받음 · 공공데이터). 없으면 아무것도 빼지 않는다.
쿠팡 상품에는 바코드·품목제조보고번호가 없어 **상품명**으로만 견줄 수 있다. 그래서
- 회수 제품의 이름이 상품명에 빠짐없이 들어 있을 때만 뺀다.
- '강황가루'·'두리안'처럼 여러 회사가 함께 쓰는 이름은 만든 회사 이름도 상품명에 있어야 뺀다 (need_maker — 받을 때 정해 둔다).
- 회수는 소비기한·제조일이 정해진 물량에 걸린다. 그 기한이 지나면(until) 다시 보여 준다.
이름이 같다는 것뿐이라 '이 상품이 회수됐다'고 단정하지 않는다. 바코드가 없는 만큼 놓치는 것도 있다 — '회수 상품이 없다'고 말하지 않는다.
"""

from __future__ import annotations

import csv
import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PATH = ROOT / "var/nutrition/recalls.csv"
KST = timezone(timedelta(hours=9))
URL = "https://www.foodsafetykorea.go.kr"
_CORP = re.compile(
    r"\(주\)|㈜|주식회사|\(유\)|유한회사|농업회사법인|영농조합법인|영어조합법인|협동조합|\([^)]*\)|제?\s*\d+\s*공장"
)


def flat(s: str | None) -> str:
    return re.sub(r"[^0-9a-z가-힣]+", "", (s or "").lower())


def flat_name(name: str | None) -> str:
    """괄호 안 설명('(베트남산)'·영문 이름)을 뺀 제품명."""
    return flat(re.sub(r"\([^)]*\)", " ", name or "")) or flat(name)


def flat_maker(maker: str | None) -> str:
    return flat(_CORP.sub(" ", maker or ""))


@lru_cache(maxsize=2)
def _load(_mtime: float) -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as f:
        return tuple(
            {**r, "_name": flat_name(r["name"]), "_maker": flat_maker(r["maker"])}
            for r in csv.DictReader(f)
            if len(flat_name(r.get("name"))) >= 2
        )


def table() -> tuple[dict, ...]:
    try:
        return _load(PATH.stat().st_mtime)
    except OSError:
        return ()


def find(title: str | None, *, today: date | None = None) -> dict | None:
    """상품명이 지금 회수 중인 제품과 같은 이름이면 그 회수 기록(가장 새 것)."""
    rows = table()
    text = flat(title) if rows else ""
    if not text:
        return None
    day = (today or datetime.now(KST).date()).isoformat()
    hits = [
        r
        for r in rows
        if r["_name"] in text
        and r["until"] >= day
        and (r["need_maker"] != "1" or (len(r["_maker"]) >= 2 and r["_maker"] in text))
    ]
    return max(hits, key=lambda r: r["date"]) if hits else None


def visible(items: list[dict]) -> tuple[list[dict], int]:
    """(보여 줄 것, 뺀 수)."""
    if not items or not table():
        return items, 0
    kept = [it for it in items if not find(it.get("product_name") or it.get("name") or it.get("title"))]
    return kept, len(items) - len(kept)


def note(text: str | None) -> str | None:
    """손님이 회수 목록에 있는 제품을 이름으로 찾았을 때 — 왜 안 보이는지 알려 준다."""
    r = find(text)
    if not r:
        return None
    return (
        f"식약처 회수·판매중지 목록에 '{r['name']}'({r['maker']}) 제품이 있어 이름이 같은 상품은 추천에서 뺐어요"
        f" (사유: {r['reason']}, {r['date']} 등록{', 대상 ' + r['expiry'] if r['expiry'] else ''})"
        " · 이미 가지고 계시면 포장의 기한을 식품안전나라 회수 정보와 견줘 주세요"
    )
