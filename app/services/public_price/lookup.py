"""관리 화면 '시세 조회' — 검색어 하나로 KAMIS 소매·도매 · 참가격 · 수산물 시세를 함께 (2026-12-03).

트렌드 › 시세 화면과 키워드 상세가 같은 결과를 쓴다 (예전에는 키워드 상세가 도매 한 줄, B2B 시장가 비교가 참가격 판정만).
각 자료는 품종·등급·단위 묶음마다 최근 값 · 4주 전 · 1년 전과 1년 그래프(주 단위로 줄임)를 준다.
고객 답에 실제로 붙는 '요즘 시세' 글(market.summary)도 같이 돌려준다 — 관리자가 고객 화면을 그대로 확인하게.
참가격은 받아 둔 조사일만 읽고, fetch 를 주면 그때 공공데이터포털에서 받는다 (인증키 필요, 상품마다 조사일 하나에 한 번).
"""

from __future__ import annotations

import datetime as dt
import logging

from app.services.public_price import kamis, market

log = logging.getLogger(__name__)

MAX_GROUPS = 6  # 자료마다 품종·등급·단위 묶음 최대 개수
TOL = 3


def _at(series: list[list], day: dt.date) -> int | None:
    return market._at(series, day, TOL)


def _weekly(series: list[list], since: dt.date) -> list[list]:
    """그래프용 — 기준일 1년 안, 주마다 마지막 값 하나."""
    out: dict[str, list] = {}
    for d, p in series:
        day = dt.date.fromisoformat(d)
        if day >= since:
            out[f"{day.isocalendar()[0]}-{day.isocalendar()[1]:02d}"] = [d, p]
    return list(out.values())


def _group_rows(series: list[list], today: dt.date) -> dict | None:
    ser = [p for p in series if p[0] <= today.isoformat()]
    if not ser:
        return None
    last_day = dt.date.fromisoformat(ser[-1][0])
    now = ser[-1][1]
    m1, y1 = _at(ser, last_day - dt.timedelta(days=28)), _at(ser, last_day - dt.timedelta(days=364))
    return {
        "last": ser[-1][0],
        "price": now,
        "m1": m1,
        "y1": y1,
        "vs_m1": round((now / m1 - 1) * 100) if m1 else None,
        "vs_y1": round((now / y1 - 1) * 100) if y1 else None,
        "n": len(ser),
        "first": ser[0][0],
        "series": _weekly(ser, last_day - dt.timedelta(days=371)),
    }


def kamis_groups(keyword: str, cls: str, today: dt.date) -> dict:
    """KAMIS 이력(소매 01 · 도매 02)의 품목 묶음."""
    from app.services.trends.forecast import price_link

    it = price_link.item_for(keyword)
    item = it["item"] if it else kamis._item_of(keyword)
    if not item:
        return {"item": None, "groups": []}
    by: dict[tuple, list] = {}
    for r in price_link.rows(cls):
        if r["item"] == item:
            by.setdefault((r["kind"], r["rank"], r["unit"]), []).append([r["date"], r["price"]])
    groups = []
    for (kind, rank, unit), ser in by.items():
        g = _group_rows(sorted(ser), today)
        if g:
            groups.append({"kind": kind, "rank": rank, "unit": unit, **g})
    # 최근까지 이어지는 것 먼저, 그다음 오래 관측된 것
    groups.sort(key=lambda g: (g["last"], g["n"]), reverse=True)
    return {"item": item, "groups": groups[:MAX_GROUPS], "more": max(0, len(groups) - MAX_GROUPS)}


def fish_groups(keyword: str, today: dt.date) -> dict:
    from app.services.trends.forecast import fish_price as F

    f = F.fish_for(keyword)
    if f is None:
        return {"item": None, "groups": []}
    groups = []
    w = F.wipan_series(f["item"], f["states"], None, None)
    if w:
        g = _group_rows(w[1], today)
        if g:
            groups.append({"source": "해수부 산지 위판 평균", "kind": w[0], "unit": "1kg", **g})
    if f["ny_item"]:
        ny = F.noryang_series(f["ny_item"], f["ny_spec"], None, None)
        g = _group_rows(ny or [], today)
        if g:
            groups.append(
                {"source": "노량진수산시장 경락 평균", "kind": f["ny_spec"] or f["ny_item"], "unit": "1kg", **g}
            )
    return {"item": f["word"], "groups": groups}


def chamga_groups(keyword: str, today: dt.date, *, fetch: int = 0, http=None, env=None) -> dict:
    """참가격 — 신선식품이면 그 상품, 아니면 이름이 겹치는 생필품 최대 3개.
    fetch=1 최근 조사 3번(약 6주) · fetch=2 1년(26번)을 받는다. 0 이면 받아 둔 것만."""
    from app.services.public_price import chamga

    try:
        gs = chamga.goods(http=http, env=env) if fetch else chamga.cached_goods()
    except chamga.ChamgaError as e:
        return {"groups": [], "error": str(e)}
    if not gs:
        return {
            "groups": [],
            "error": "참가격 상품 목록을 아직 받지 않았어요 — '참가격 받기'를 눌러 주세요 (공공데이터포털 키 필요).",
        }
    cands = chamga.fresh_goods(keyword, gs)
    if not cands:
        if kamis._item_of(
            keyword
        ):  # 사과처럼 원물인데 참가격 신선식품에 없으면 '사과식초' 같은 가공품을 보여 주지 않는다
            return {"groups": [], "fresh": False, "days": len(chamga.cached_days()),
                    "note": "참가격 조사 품목에 이 신선식품이 없어요 (과일은 조사하지 않아요)."}  # fmt: skip
        cands = chamga.match(keyword, gs, top=3)
    days = None
    if fetch:
        try:
            days = chamga.survey_days(3 if fetch == 1 else chamga.YEAR_SURVEYS + 1, http=http, env=env)
        except chamga.ChamgaError as e:
            return {"groups": [], "error": str(e)}
        days = sorted(set(days) | set(chamga.cached_days()))
    groups = []
    for g in cands[:3]:
        hist = chamga.history(g["id"], days=days, fetch=bool(fetch), http=http, env=env)
        row = _group_rows([[d, p] for d, p, _ in hist], today)
        if row:
            kg = g["total"] / 1000 if (g.get("unit") or "").upper() == "G" and g.get("total") else None
            groups.append({"kind": g["name"], "unit": "", "stores": hist[-1][2], "kg": kg, **row})
        else:
            groups.append({"kind": g["name"], "unit": "", "price": None, "series": [], "n": 0})
    return {"groups": groups, "fresh": bool(chamga.fresh_goods(keyword, gs)), "days": len(chamga.cached_days())}


def lookup(keyword: str, today: dt.date | None = None, *, fetch: int = 0, http=None, env=None) -> dict:
    kw = (keyword or "").strip()
    today = today or market._today()
    out: dict = {"keyword": kw, "as_of": today.isoformat()}
    for key, fn in (
        ("kamis_retail", lambda: kamis_groups(kw, "01", today)),
        ("kamis_wholesale", lambda: kamis_groups(kw, "02", today)),
        ("fish", lambda: fish_groups(kw, today)),
        ("chamga", lambda: chamga_groups(kw, today, fetch=fetch, http=http, env=env)),
    ):
        try:
            out[key] = fn()
        except Exception as e:  # noqa: BLE001 — 한 자료가 안 돼도 나머지는 보여 준다
            log.warning("price lookup %s failed: %s", key, e)
            out[key] = {"groups": [], "error": f"{type(e).__name__}: {e}"}
    # 고객 답에서 뺀 참가격(다른 시세와 견줘 터무니없는 값)은 관리 화면 표에 까닭을 적는다
    try:
        base = market.summary(kw, today, with_flow=False)
        cg_rows = (out.get("chamga") or {}).get("groups") or []
        if base:
            for g in cg_rows:
                if g.get("price") and g.get("kg"):
                    why = market.chamga_outlier(
                        {"price": g["price"], "kg": g["kg"], "stores": g.get("stores")}, base["rows"]
                    )
                    if why:
                        g["dropped"] = f"고객 답에서 뺐어요 — {why}"
    except Exception as e:  # noqa: BLE001
        log.warning("chamga outlier check failed: %s", e)
    try:
        s = market.summary(kw, today)
        out["customer"] = {"md": market.summary_md(s), "notes": market.checks(s, None, today)} if s else None
    except Exception as e:  # noqa: BLE001
        out["customer"] = {"md": "", "notes": [], "error": str(e)}
    return out
