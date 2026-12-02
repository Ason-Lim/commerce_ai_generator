"""검색어 '요즘 시세' 한 칸 (2026-12-02 사용자: 시세가 있을 때만, 원하는 정보만 정확하게).

고르는 순서
  1) KAMIS 오늘 파일(kamis.summary) — 당일 값과 한 달 전·1년 전이 같이 와서 가장 새롭다.
  2) 시세 이력(trends.forecast.price_link) — KAMIS 도매·소매 일별 이력. 딸기·갈치·배추·새우처럼 오늘 파일에서
     중량 단위로 못 견주는 품목도 여기 있다.
  3) 수산물(trends.forecast.fish_price) — 해수부 산지 위판 / 수협 노량진 경락 중 **더 최근 값**이 있는 쪽 (방어·광어 등).
마지막 값이 MAX_AGE_DAYS 보다 오래됐으면 '요즘 시세'가 아니므로 보여 주지 않는다. 시세를 못 찾으면 None — 화면에는 아무것도 안 붙인다.
표준 라이브러리만 쓴다 (홈 카드 만들기가 맥 시스템 파이썬에서 이 모듈로 '시세' 카드를 걸러낸다).
"""

from __future__ import annotations

import datetime as dt
import logging

from app.services.public_price import kamis

log = logging.getLogger(__name__)

MAX_AGE_DAYS = 70  # 해수부 위판은 1~2개월 늦게 공개된다 — 그보다 오래된 값은 '요즘'이 아니다
NEAR_DAYS = 10  # 한 달 전·1년 전 값을 찾을 때 허용하는 날짜 차이 (주말·공휴일·월 평균 표)


def _today() -> dt.date:
    return dt.datetime.now(kamis.KST).date()


def _at(series: list[list], day: dt.date) -> int | None:
    """day 에 가장 가까운 값 (NEAR_DAYS 안)."""
    best = None
    for d, p in series:
        gap = abs((dt.date.fromisoformat(d) - day).days)
        if gap <= NEAR_DAYS and (best is None or gap < best[0]):
            best = (gap, p)
    return best[1] if best else None


def _from_series(r: dict, today: dt.date) -> dict | None:
    ser = r.get("series") or []
    if not ser:
        return None
    last_day, last = dt.date.fromisoformat(ser[-1][0]), int(ser[-1][1])
    if (today - last_day).days > MAX_AGE_DAYS:
        return None
    kind = (r.get("kind") or "").split("(")[0] if r.get("cls") in ("02", "01") else (r.get("kind") or "")
    rank = r.get("rank") or ""
    name = r["item"].split(" (")[0]
    label = " ".join(x for x in (name, kind if kind and kind != name else "", r.get("unit") or "") if x)
    if rank:
        label += f"({rank} 등급)" if rank in ("상품", "중품", "하품") else f"({rank})"  # '상품' ≠ 판매 상품
    kamis_cls = r.get("cls") in ("02", "01")
    return {
        "org": "KAMIS" if kamis_cls else ("수협" if r.get("cls") == "wipan" else "노량진수산시장"),
        "source": f"{r.get('cls_label')} 가격" if kamis_cls else r.get("cls_label"),
        "day": last_day.isoformat(),
        "late": (today - last_day).days > 14,
        "rows": [
            {
                "name": label,
                "price": last,
                "month_ago": _at(ser, last_day - dt.timedelta(days=30)),
                "year_ago": _at(ser, last_day - dt.timedelta(days=365)),
            }
        ],
    }


def _fish(keyword: str, today: dt.date) -> dict | None:
    from app.services.trends.forecast import fish_price as F

    f = F.fish_for(keyword)
    if f is None:
        return None
    cands = []
    w = F.wipan_series(f["item"], f["states"], None, None)
    if w:
        cands.append(
            {
                "item": f["word"] if f["word"] != "대방어" else "방어",
                "kind": w[0],
                "unit": "1kg",
                "cls": "wipan",
                "cls_label": "산지 위판 평균",
                "series": w[1],
            }
        )
    if f["ny_item"]:
        ny = F.noryang_series(f["ny_item"], f["ny_spec"], None, None)
        if ny:
            cands.append(
                {
                    "item": f["ny_item"],
                    "kind": f["ny_spec"],
                    "unit": "1kg",
                    "cls": "noryangjin",
                    "cls_label": "경락 평균",
                    "series": ny,
                }
            )
    cands.sort(key=lambda c: c["series"][-1][0], reverse=True)  # 더 최근 값이 있는 자료
    return next((s for c in cands if (s := _from_series(c, today))), None)


def summary(keyword: str, today: dt.date | None = None) -> dict | None:
    """{'org', 'source', 'day', 'late', 'rows': [{name, price, month_ago, year_ago}]} 또는 None."""
    kw = (keyword or "").strip()
    if not kw:
        return None
    today = today or _today()
    try:
        s = kamis.summary(kw)
        if s and (today - dt.date.fromisoformat(s["day"])).days <= MAX_AGE_DAYS:
            return {
                "org": "KAMIS",
                "source": f"{s['cls']} 가격",
                "day": s["day"],
                "late": False,
                "rows": [
                    {
                        "name": " ".join(
                            x
                            for x in (
                                r["item"],
                                r["kind"] if r["kind"] != r["item"] and kamis._base(r["kind"]) else "",
                                r["unit"],
                            )
                            if x
                        ),
                        "price": r["price"],
                        "month_ago": r.get("month_ago"),
                        "year_ago": r.get("year_ago"),
                    }
                    for r in s["rows"]
                ],
            }
    except Exception as e:  # noqa: BLE001 — 시세가 없으면 보여 주지 않을 뿐
        log.warning("KAMIS daily summary failed: %s", e)
    try:
        if kamis._PROCESSED.search(kw):
            return None
        fish = _fish(kw, today)
        if fish:
            return fish
        from app.services.trends.forecast import price_link

        r = price_link.price_series(kw)
        if r.get("status") == "ok" and r.get("cls") in ("02", "01"):
            return _from_series(r, today)
    except Exception as e:  # noqa: BLE001
        log.warning("price history summary failed: %s", e)
    return None


def _change(now: int, before: int | None) -> str | None:
    if not before:
        return None
    pct = round((now / before - 1) * 100)
    return "비슷해요" if abs(pct) < 3 else f"{abs(pct)}% {'올랐어요' if pct > 0 else '내렸어요'}"


def summary_md(s: dict) -> str:
    day = s["day"][5:].replace("-", "/")
    lines = []
    for r in s["rows"]:
        parts = [f"- {r['name']} **{r['price']:,}원**"]
        if m := _change(r["price"], r.get("month_ago")):
            parts.append(f"한 달 전보다 {m}")
        if y := _change(r["price"], r.get("year_ago")):
            parts.append(f"1년 전보다 {y}")
        lines.append(" · ".join(parts))
    return f"**요즘 시세** {s['org']} {s['source']} ({day} 기준)\n\n" + "\n".join(lines)
