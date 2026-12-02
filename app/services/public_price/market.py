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


def _kg(unit: str) -> float | None:
    """'10kg(그물망 3포기)' → 10.0, '1kg' → 1.0, 개·마리·구 → None."""
    a = kamis.unit_amount(unit.split("(")[0])
    return a[0] / 1000 if a and a[1] == "g" else None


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
    unit = (
        (r.get("unit") or "").replace("(", " ").replace(")", "").strip()
    )  # '10kg(그물망 3포기)' → '10kg 그물망 3포기'
    label = " ".join(x for x in (name, kind if kind and kind != name else "", unit) if x)
    if rank:
        label += f" ({rank} 등급)" if rank in ("상품", "중품", "하품") else f" ({rank})"  # '상품' ≠ 판매 상품
    kamis_cls = r.get("cls") in ("02", "01")
    return {
        "org": "KAMIS" if kamis_cls else ("수협" if r.get("cls") == "wipan" else "노량진수산시장"),
        "source": f"{r.get('cls_label')} 가격" if kamis_cls else r.get("cls_label"),
        "day": last_day.isoformat(),
        "late": (today - last_day).days > 14,
        "kind_of": r.get("cls"),
        "rows": [
            {
                "name": label,
                "price": last,
                "kg": _kg(r.get("unit") or ""),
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
                "kind_of": "01" if s["cls"] == "소매" else "02",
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
                        "kg": r["amount"] / 1000 if r["measure"] == "g" else None,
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


# ── 이상해 보이는 값은 사실대로 알린다 (2026-12-02 사용자: 다양한 자료를 솔직하게 보여 주면 신뢰가 생긴다) ──
BIG_MOVE = 30  # 한 달 사이 이만큼(%) 넘게 움직이면 알린다
FAR_BELOW = 2.5  # 아래 상품 1kg당 가격(중앙값)이 시세의 이 배수 넘게 비싸면 알린다


def _per_kg(cards: list[dict]) -> int | None:
    vals = sorted(
        c["price"] / c["weight_g"] * 1000 for c in cards or [] if c.get("price") and (c.get("weight_g") or 0) >= 100
    )
    return round(vals[len(vals) // 2]) if vals else None


def checks(s: dict, cards: list[dict] | None = None, today: dt.date | None = None) -> list[str]:
    """시세 값에서 눈에 띄는 점 — 사실과 자료의 성격만 말한다 (원인을 짐작하지 않음)."""
    kind, r = s.get("kind_of"), s["rows"][0]
    out = []
    if kind == "wipan":
        out.append("산지 위판 평균은 그날 수협 위판장에 들어온 큰 것·작은 것이 섞인 1kg당 값이에요.")
    elif kind == "noryangjin":
        out.append("노량진 경락 평균은 한 달·한 주 평균을 낸 도매 경매가라 하루하루 값과 다를 수 있어요.")
    if r.get("month_ago") and abs(r["price"] / r["month_ago"] - 1) * 100 >= BIG_MOVE:
        pct = round((r["price"] / r["month_ago"] - 1) * 100)
        out.append(
            f"한 달 사이 {abs(pct)}% {'올라' if pct > 0 else '내려'} 변동이 커요 — "
            + (
                "위판 평균은 그날 잡힌 크기와 양에 따라 크게 흔들려요."
                if kind == "wipan"
                else "조사된 값을 그대로 옮겼어요."
            )
        )
    own = _per_kg(cards)
    if kind != "01" and own and r.get("kg") and own > r["price"] / r["kg"] * FAR_BELOW:
        out.append(
            f"아래 상품은 1kg당 약 {own:,}원으로 이 시세의 {own / (r['price'] / r['kg']):.0f}배쯤이에요 — "
            "시세는 도매·산지 값이고, 상품 가격은 손질·포장·유통을 거친 소비자 가격이에요."
        )
    today = today or _today()
    late = (today - dt.date.fromisoformat(s["day"])).days
    if late > 14:
        out.append(f"공개가 늦은 자료라 {s['day'][5:].replace('-', '/')} 값이 가장 최근이에요.")
    return out[:3]


def summary_md(s: dict) -> str:
    """시세 본문 (마크다운). 눈에 띄는 점은 checks() 로 따로 — 화면에서는 작은 안내 칸으로 붙인다."""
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
