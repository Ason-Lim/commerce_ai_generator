"""키워드 ↔ 공공 도매가격 (2026-12-02 사용자: 신선식품은 도매가격과 함께 보고, 도매가 변화가 키워드와 어떻게 움직이는지).

자료 (모두 KAMIS 서울, 하루 한 값 · 주말·공휴일 없음)
  data/kamis/history_wholesale.csv   도매 (scripts/backfill_kamis_history.py --cls 02) — 있으면 이것
  data/kamis/history.csv             소매 (--cls 01) — 도매에 그 품목이 없을 때만, 화면에 '소매'라고 밝힌다
품목 찾기
  1) data/price_watchlist.csv 의 keywords 열(예: 절임배추 → 배추) 2) KAMIS 품목 이름이 키워드 안에 있으면(2글자 이상, 긴 이름 먼저)
  못 찾으면 수산물(fish_price: 해수부 산지 위판 → 수협 리포트 노량진 경락)에서 찾는다 — 대방어·광어·우럭처럼 KAMIS 에 없는 생선.
한 품목의 시계열은 **같은 품종·등급·단위 한 묶음**만 쓴다(등급·단위가 섞인 중앙값을 내지 않음). 도매는 '상품' 등급을 먼저.
가격은 관측 결과일 뿐 — 키워드 관심과 가격이 함께 움직여도 원인이라고 말하지 않는다.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path
from statistics import median

from app.services.trends.forecast import fish_price
from app.services.trends.forecast import prices as P

WHOLESALE = P.ROOT / "data" / "kamis" / "history_wholesale.csv"
RETAIL = P.HISTORY
NO_PUBLIC = {"연어": "연어", "참치": "참치"}   # 수산물 자료(fish_price)에도 없는 품목
SOURCE = {"02": "KAMIS 도매 (서울)", "01": "KAMIS 소매 (서울)"}


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


@lru_cache(maxsize=4)
def _rows(path: str, _mt: float, cls: str) -> tuple[dict, ...]:
    p = Path(path)
    if not p.exists():
        return ()
    out = []
    with open(p, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("cls", cls) != cls:
                continue
            try:
                out.append({"date": r["date"], "item": r["item_name"], "kind": r["kind_name"], "rank": r.get("rank", ""),
                            "unit": r["unit"], "price": int(r["price"])})
            except (KeyError, ValueError):
                continue
    return tuple(out)


def rows(cls: str) -> tuple[dict, ...]:
    path = WHOLESALE if cls == "02" else RETAIL
    return _rows(str(path), _mtime(path), cls)


def item_for(keyword: str) -> dict | None:
    """{'item', 'kind'(품종 필터, 없으면 ''), 'via'} — 키워드에 맞는 KAMIS 품목."""
    kw = (keyword or "").replace(" ", "")
    if not kw:
        return None
    for w in P.watchlist():
        words = [x.strip().replace(" ", "") for x in (w.get("keywords") or "").split(";") if x.strip()]
        # 2글자 이상은 키워드 안에 있으면, 한 글자(귤·무)는 키워드가 그 말과 같을 때만. '김밥'→'김밥김' 같은 역방향은 안 봄
        if w.get("kamis_item") and any((len(x) >= 2 and x in kw) or x == kw for x in words):
            return {"item": w["kamis_item"], "kind": w.get("kamis_kind") or "", "via": f"감시 품목 '{w['item']}'"}
    all_rows = [r for cls in ("02", "01") for r in rows(cls)]
    names = {r["item"] for r in all_rows}
    hit = sorted((n for n in names if len(n.replace(" ", "")) >= 2 and n.replace(" ", "") in kw), key=lambda n: -len(n))
    if hit:
        return {"item": hit[0], "kind": "", "via": "KAMIS 품목 이름"}
    # 품종 이름 (샤인머스캣 → 포도) — 괄호 앞 이름이 3글자 이상일 때
    kinds = {}
    for r in all_rows:
        base = re.sub(r"\(.*?\)", "", r["kind"] or "").replace(" ", "")
        if len(base) >= 3:
            kinds.setdefault(base, r["item"])
    hit = sorted((k for k in kinds if _norm(k) in _norm(kw)), key=lambda k: -len(k))
    if hit:
        return {"item": kinds[hit[0]], "kind": hit[0], "via": f"KAMIS 품종 이름 '{hit[0]}'"}
    # 한 글자 품목(굴·배·파·김·무)은 짧은 키워드가 그 글자로 끝날 때만 ('통영굴'·'나주배'·'대파')
    one = sorted(n for n in names if len(n) == 1 and n not in ("소", "팥"))
    last = next((n for n in one if len(kw) <= 4 and kw.endswith(n)), None)
    return {"item": last, "kind": "", "via": "KAMIS 품목 이름(끝 글자)"} if last else None


def _norm(t: str) -> str:
    return (t or "").replace(" ", "").replace("켓", "캣")


def _kind_match(r: dict, kind_filter: str) -> bool:
    return P._kind_ok(r, kind_filter)


def _group(rs: list[dict], cls: str) -> tuple[str, str, str] | None:
    """가장 오래 관측된 (품종, 등급, 단위) 한 묶음 — 도매는 '상품' 등급 먼저."""
    by: dict[tuple[str, str, str], int] = {}
    for r in rs:
        by[(r["kind"], r["rank"], r["unit"])] = by.get((r["kind"], r["rank"], r["unit"]), 0) + 1
    if not by:
        return None
    return max(by, key=lambda k: (k[1] == "상품" if cls == "02" else 0, by[k]))


def price_series(keyword: str, *, start: str | None = None, end: str | None = None) -> dict:
    """{'status': 'ok'|'none', ...} — ok: item·kind·rank·unit·cls_label·source·via·series[[날짜, 가격]]."""
    it = item_for(keyword)
    if it is None:
        fish = fish_price.price_series(keyword, start=start, end=end)
        if fish is not None:
            return fish
        base = next((v for k, v in NO_PUBLIC.items() if k in (keyword or "")), None)
        why = (f"'{base}'은(는) KAMIS·aT 도매 시세와 해수부 위판 자료에서 하루 단위 시세를 찾지 못한 품목이에요." if base
               else "이 키워드에 맞는 공공 시세 품목을 찾지 못했어요 (가공품·브랜드 상품은 원물 시세와 견주지 않아요).")
        return {"status": "none", "why": why}
    for cls in ("02", "01"):
        rs = [r for r in rows(cls) if r["item"] == it["item"] and _kind_match(r, it["kind"])]
        if not rs and cls == "02" and it["kind"]:       # 감시 품목의 품종 이름은 소매 기준 — 도매 품종명이 다르면 품목 전체에서
            rs = [r for r in rows(cls) if r["item"] == it["item"]]
        g = _group(rs, cls)
        if not g:
            continue
        ser = sorted((r["date"], r["price"]) for r in rs if (r["kind"], r["rank"], r["unit"]) == g
                     and (not start or r["date"] >= start) and (not end or r["date"] <= end))
        if not ser:
            continue
        return {"status": "ok", "item": it["item"], "kind": g[0], "rank": g[1], "unit": g[2], "cls": cls,
                "cls_label": "도매" if cls == "02" else "소매", "source": SOURCE[cls], "via": it["via"],
                "series": [[d, p] for d, p in ser],
                "note": None if cls == "02" else "도매 시세 자료가 아직 없어 소매 시세로 보여요 (도매 백필 뒤 도매로 바뀌어요)."}
    return {"status": "none", "why": f"'{it['item']}' 시세 자료가 아직 없어요 (KAMIS 백필 필요)."}


def event_change(series: list[list], event_day: dt.date, *, base=(-35, -29), near=(-7, 0)) -> dict | None:
    """행사 전 가격 변화 — 기준 구간(D-35…-29) 중앙값 대비 행사 직전(D-7…D0) 중앙값 %. 관측이 각 2일 이상일 때만."""
    def window(a: int, b: int) -> list[int]:
        lo, hi = (event_day + dt.timedelta(days=a)).isoformat(), (event_day + dt.timedelta(days=b)).isoformat()
        return [p for d, p in series if lo <= d <= hi]

    b, n = window(*base), window(*near)
    if len(b) < 2 or len(n) < 2:
        return None
    mb, mn = median(b), median(n)
    return {"base": int(mb), "near": int(mn), "pct": round((mn - mb) * 100 / mb, 1) if mb else None}
