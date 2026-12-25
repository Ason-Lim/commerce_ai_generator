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
import re

from app.services.public_price import kamis

log = logging.getLogger(__name__)

MAX_AGE_DAYS = 70  # 해수부 위판은 1~2개월 늦게 공개된다 — 그보다 오래된 값은 '요즘'이 아니다
NEAR_DAYS = 10  # 한 달 전·1년 전 값을 찾을 때 허용하는 날짜 차이 (주말·공휴일·월 평균 표)


def _today() -> dt.date:
    return dt.datetime.now(kamis.KST).date()


def _at(series: list[list], day: dt.date, tol: int = NEAR_DAYS) -> int | None:
    """day 에 가장 가까운 값 (tol 일 안)."""
    best = None
    for d, p in series:
        gap = abs((dt.date.fromisoformat(d) - day).days)
        if gap <= tol and (best is None or gap < best[0]):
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
        "series": ser,
        "rows": [
            {
                "cls": r.get("cls_label"),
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


def summary(keyword: str, today: dt.date | None = None, *, with_flow: bool = True) -> dict | None:
    """{'org', 'source', 'day', 'late', 'kind_of', 'rows': [...], 'flow': [줄...]} 또는 None."""
    today = today or _today()
    s = _base_summary(keyword, today)
    if s and with_flow:
        try:
            ser, basis = s.pop("series", None), s.pop("basis", "")
            if ser is None:  # 오늘 파일에서 왔으면 보여 준 줄과 같은 품목·품종·단위의 시세 이력으로 흐름을 본다
                ser, row = _row_history(s["rows"])
                if row is not None and len(s["rows"]) > 1:
                    basis = f"{row['cls']} {row['name']}" if s.get("mixed") else row["name"]
            # 2026-12-17 사용자 PDF(사과): 오늘 값은 12/16 인데 이력은 11/25 에서 멈춰 '한 달 전보다 올랐어요'와 '4주째 내리고 있어요'가
            #   함께 나왔다 — 이력이 2주 넘게 뒤처졌으면 흐름을 말하지 않는다
            stale = bool(ser) and (today - dt.date.fromisoformat(ser[-1][0])).days > FLOW_STALE
            s["flow"] = [] if stale else flow(ser or [], today, basis=basis)
        except Exception as e:  # noqa: BLE001 — 흐름을 못 보면 빼고 보여 준다
            log.warning("market flow failed: %s", e)
    elif s:
        s.pop("series", None)
        s.pop("basis", None)
    if with_flow:  # 참가격(한국소비자원) 소매 조사 — 받아 둔 것만 쓴다 (채팅 답에서 API 를 부르지 않음)
        try:
            cg = chamga_row(keyword, today)
        except Exception as e:  # noqa: BLE001
            log.warning("chamga row failed: %s", e)
            cg = None
        if cg and s and (why := chamga_outlier(cg, s["rows"])):
            log.info("chamga row dropped for %s: %s", keyword, why)
            cg = None
        if cg and s:
            for r in s["rows"]:
                r.setdefault("cls", s.get("source", ""))
            s["rows"].append(cg)
            s["mixed"] = True
            fl = s.get("flow") or []
            if fl and "기준)" not in fl[0].split(":")[0]:  # 줄이 둘 이상이면 흐름이 어느 시세인지 밝힌다
                k, _, rest = fl[0].partition(": ")
                fl[0] = f"{k} ({s['rows'][0]['cls']} {s['rows'][0]['name']} 기준): {rest}"
        elif cg:
            s = {"org": "한국소비자원", "source": "참가격 소매 조사", "day": cg["day"], "kind_of": "chamga",
                 "late": False, "rows": [cg], "flow": []}  # fmt: skip
    return s


CHAMGA_FEW_STORES = 5
# 참가격 1kg당이 다른 공공 시세 1kg당보다 이만큼 넘게 비싸거나 싸면 '터무니없는 값'으로 보고 고객 답에서 뺀다 (2026-12-03 사용자)
#   기준은 KAMIS 소매가 있으면 소매(같은 소매끼리 2배), 없으면 도매·산지(유통 마진을 감안해 3배, 업소 5곳 미만이면 2배)
OUTLIER_VS_RETAIL = 2.0
OUTLIER_VS_WHOLESALE = 3.0
OUTLIER_VS_WHOLESALE_FEW = 2.0


def chamga_outlier(cg: dict, others: list[dict]) -> str | None:
    """참가격 줄이 다른 시세와 견줘 터무니없으면 그 까닭, 아니면 None. 1kg당으로 견줄 수 없으면 None (뺄 근거가 없음)."""
    if not cg.get("kg"):
        return None
    own = cg["price"] / cg["kg"]
    retail = [r["price"] / r["kg"] for r in others if r.get("kg") and r.get("cls") == "소매"]
    whole = [r["price"] / r["kg"] for r in others if r.get("kg") and r.get("cls") != "소매"]
    if retail:
        ref, lim, what = max(retail), OUTLIER_VS_RETAIL, "KAMIS 소매"
    elif whole:
        few = (cg.get("stores") or 0) < CHAMGA_FEW_STORES
        ref, lim, what = max(whole), OUTLIER_VS_WHOLESALE_FEW if few else OUTLIER_VS_WHOLESALE, "도매·산지 시세"
    else:
        return None
    if own > ref * lim or own < ref / lim:
        return f"1kg당 {round(own):,}원 — {what} 1kg당 {round(ref):,}원의 {own / ref:.1f}배"
    return None  # 조사 업소가 이보다 적으면 알린다


CHAMGA_MAX_AGE = 45  # 참가격은 격주 조사 — 마지막 조사가 이보다 오래면 쓰지 않는다


def chamga_row(keyword: str, today: dt.date) -> dict | None:
    """참가격 신선식품 한 줄 — 업소 가격 중앙값, 두 번 전 조사(4주 전)·26번 전 조사(1년 전)와 견줌."""
    if kamis._PROCESSED.search(keyword or ""):
        return None
    from app.services.public_price import chamga

    gs = chamga.cached_goods()
    g = next(iter(chamga.fresh_goods(keyword, gs)), None) if gs else None
    if g is None:
        return None
    hist = [h for h in chamga.history(g["id"]) if h[0] <= today.isoformat()]
    if not hist:
        return None
    last_day = dt.date.fromisoformat(hist[-1][0])
    if (today - last_day).days > CHAMGA_MAX_AGE:
        return None
    ser = [[d, p] for d, p, _ in hist]
    return {
        "cls": "참가격 소매",
        "name": g["name"],
        "price": hist[-1][1],
        "note": f"{last_day.month}/{last_day.day} 조사 · 업소 {hist[-1][2]}곳 중앙값",
        "month_ago": _at(ser, last_day - dt.timedelta(days=28), WEEK_TOL),
        "year_ago": _at(ser, last_day - dt.timedelta(days=364), WEEK_TOL),
        "kg": g["total"] / 1000 if (g.get("unit") or "").upper() == "G" and g.get("total") else None,
        "stores": hist[-1][2],
        "day": hist[-1][0],
    }


_UNIT_TAIL = re.compile(r"\((?:[^()]*\d[^()]*)\)$")


def _row_history(rows: list[dict]) -> tuple[list[list] | None, dict | None]:
    """보여 준 줄 가운데 이력이 가장 긴 줄의 시세 이력 (KAMIS 소매 이력이 몇 해로 길다 — 전년·명절 견줌용)."""
    from app.services.trends.forecast import price_link

    best = (None, None)
    for row in rows:
        if not row.get("key"):
            continue
        item, kind, unit = row["key"]
        code = "01" if row["cls"] == "소매" else "02"
        # 이력의 품종 이름은 '후지(10개)'·'수미(노지)(100g)'처럼 단위가 붙고, 소고기는 등급이 따로 — 오늘 파일은 '안심(1++등급)'
        hist = [
            r
            for r in price_link.rows(code)
            if r["item"] == item
            and r["unit"] == unit
            and _UNIT_TAIL.sub("", r["kind"]) in (kind, kind.replace(f"({r['rank']})", ""))
        ]
        graded = [r for r in hist if f"({r['rank']})" in kind]
        hist = graded or hist
        if not hist:
            continue
        ranks: dict[str, int] = {}
        for r in hist:
            ranks[r["rank"]] = ranks.get(r["rank"], 0) + 1
        rank = max(ranks, key=lambda k: (k == "상품", ranks[k]))
        ser = sorted([r["date"], r["price"]] for r in hist if r["rank"] == rank)
        if best[0] is None or len(ser) > len(best[0]):
            best = (ser, row)
    return best


def _base_summary(keyword: str, today: dt.date) -> dict | None:
    kw = (keyword or "").strip()
    if not kw:
        return None
    today = today or _today()
    try:
        s = kamis.summary(kw)
        if s and (today - dt.date.fromisoformat(s["day"])).days <= MAX_AGE_DAYS:
            clss = {r["cls"] for r in s["rows"]}
            return {
                "org": "KAMIS",
                "source": f"{s['cls']} 가격" if len(clss) == 1 else "소매·도매 가격",
                "day": s["day"],
                "late": False,
                "kind_of": "01" if s["cls"] == "소매" else "02",
                "mixed": len(clss) > 1,
                "rows": [
                    {
                        "cls": r["cls"],
                        "key": (r["item"], r["kind"], r["unit"]),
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
        from app.services.trends.forecast import price_link

        fish = _fish(kw, today)
        r = price_link.price_series(kw)
        hist = _from_series(r, today) if r.get("status") == "ok" and r.get("cls") in ("02", "01") else None
        # 갈치·고등어처럼 둘 다 있으면 더 최근 값 (KAMIS 도매는 매일, 위판은 1~2개월 늦게 공개)
        got = [x for x in (hist, fish) if x]
        return max(got, key=lambda x: x["day"]) if got else None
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
        # 2026-12-06 GPT 검토: 10/31 위판가와 12/05 필렛 가격을 '12배'로 견줬다 — 시점·크기·가공 상태가 달라 배수는 말하지 않는다
        out.append(
            "아래 상품 가격과 이 시세는 바로 견주기 어려워요 — 시세는 도매·산지 값이고, "
            "상품 가격은 손질·포장·유통을 거친 소비자 가격이에요. 조사 시점과 크기·손질 상태도 달라요."
        )
    cg = next((x for x in s["rows"] if x.get("cls") == "참가격 소매"), None)
    if cg:
        n = int(cg["note"].split("업소 ")[1].split("곳")[0]) if "업소 " in cg.get("note", "") else None
        if n is not None and n < CHAMGA_FEW_STORES:
            out.append(f"참가격은 이번에 조사된 업소가 {n}곳뿐이라 한 곳의 값에 따라 크게 달라질 수 있어요.")
        elif cg.get("month_ago") and abs(cg["price"] / cg["month_ago"] - 1) * 100 >= BIG_MOVE:
            p = round((cg["price"] / cg["month_ago"] - 1) * 100)
            out.append(
                f"참가격이 한 달 사이 {abs(p)}% {'올랐어요' if p > 0 else '내렸어요'} — 조사 업소 가격의 중앙값을 그대로 옮겼어요."
            )
    today = today or _today()
    late = (today - dt.date.fromisoformat(s["day"])).days
    if late > 14:
        out.append(f"공개가 늦은 자료라 {s['day'][5:].replace('-', '/')} 값이 가장 최근이에요.")
    return out[:3]


def kind_note(query: str, s: dict) -> str | None:
    """'복숭아사과'를 물었는데 시세가 '사과 후지' 값이면 그렇다고 밝힌다 (2026-12-25 실제 답 확인).
    물은 이름이 시세 품목 이름으로 끝나고, 그 앞에 붙은 말이 시세 이름에 없을 때만."""
    q = re.sub(r"\s+", "", query or "")
    names = [str(r.get("name") or "") for r in s.get("rows") or []]
    if not q or not names or not names[0].split():
        return None
    item = names[0].split()[0]
    kind = q[: -len(item)] if q.endswith(item) else ""
    if not kind or any(kind in re.sub(r"\s+", "", n) for n in names):
        return None
    shown = " ".join(names[0].split()[:2]) if len(names[0].split()) > 2 else item
    return f"이 시세는 '{shown}' 값이에요. '{query.strip()}' 값은 따로 찾지 못했으니 참고로만 봐 주세요."


def summary_md(s: dict) -> str:
    """시세 본문 (마크다운). 눈에 띄는 점은 checks() 로 따로 — 화면에서는 작은 안내 칸으로 붙인다."""
    day = s["day"][5:].replace("-", "/")
    lines = []
    for r in s["rows"]:
        head = f"{r['cls']} · " if s.get("mixed") else ""
        note = f" ({r['note']})" if r.get("note") else ""
        parts = [f"- {head}{r['name']} **{r['price']:,}원**{note}"]
        if m := _change(r["price"], r.get("month_ago")):
            parts.append(f"한 달 전보다 {m}")
        if y := _change(r["price"], r.get("year_ago")):
            parts.append(f"1년 전보다 {y}")
        lines.append(" · ".join(parts))
    lines += [f"- {x}" for x in s.get("flow") or []]
    # 2026-12-06 GPT 검토: 공개가 늦은 자료(14일 넘음)에 '요즘 시세' 제목은 맞지 않다 → '시세 참고'
    title = "시세 참고" if s.get("late") else "요즘 시세"
    return f"**{title}** {s['org']} {s['source']} ({day} 기준)\n\n" + "\n".join(lines)


# ── 흐름·명절·해마다 이맘때 (2026-12-03 사용자: 전월만큼 전년이 중요, 명절엔 작년 명절과, 오르내림으로 살 때를) ──
HOLIDAYS = ("설날", "추석")
HOLIDAY_AHEAD = 70  # 명절 이만큼(일) 전부터 '작년 명절 이맘때'를 보여 준다 (선물 준비는 한두 달 전부터)
WEEK_TOL = 3  # 주 단위 흐름에서 같은 요일이 없으면 ±3일
STEP_MIN = 1.0  # 한 주에 이만큼(%) 넘게 움직여야 오름·내림으로 센다
SEASON_MIN = 5  # 해마다 같은 방향으로 이만큼(%) 넘게 움직였을 때만 '해마다 오른/내린 시기'


def holidays(path=None) -> list[tuple[str, dt.date]]:
    """data/event_calendar.csv 의 설날·추석 날짜."""
    import csv
    from pathlib import Path

    p = Path(path) if path else Path(__file__).resolve().parents[3] / "data" / "event_calendar.csv"
    if not p.exists():
        return []
    with p.open(encoding="utf-8-sig", newline="") as f:
        return sorted(
            (r["event"], dt.date.fromisoformat(r["date"])) for r in csv.DictReader(f) if r.get("event") in HOLIDAYS
        )


def _name(ev: str) -> str:
    return "설" if ev == "설날" else ev


def _pct(a: int, b: int | None) -> int | None:
    return round((a / b - 1) * 100) if b else None


FLOW_STALE = 14


def flow(series: list[list], today: dt.date, *, basis: str = "", cal: list | None = None) -> list[str]:
    """시세 이력에서 고객이 보는 흐름 — 몇 주째 오름·내림, 1년 중 자리, 명절 앞 작년 견줌, 해마다 이맘때 4주 뒤.
    값이 모자라면 그 줄은 빼고, 원인이나 전망은 말하지 않는다 (지난 사실만)."""
    series = [p for p in series or [] if p[0] <= today.isoformat()]  # 오늘 뒤의 값은 쓰지 않는다
    if not series:
        return []
    last_day, now = dt.date.fromisoformat(series[-1][0]), series[-1][1]
    tag = f" ({basis} 기준)" if basis else ""
    out = []
    # 1) 몇 주째 오름·내림
    pts = [now] + [_at(series, last_day - dt.timedelta(days=7 * k), WEEK_TOL) for k in (1, 2, 3, 4)]
    steps = []
    for a, b in zip(pts, pts[1:]):
        if a is None or b is None:
            break
        ch = (a / b - 1) * 100
        steps.append(0 if abs(ch) < STEP_MIN else (1 if ch > 0 else -1))
    run = 0
    for st in steps:
        if st == 0 or (run and st != steps[0]):
            break
        run += 1
    trend = f"{run}주째 {'오르고' if steps[0] > 0 else '내리고'} 있어요" if run >= 2 else ""
    # 2) 1년 중 자리
    win = [p for d, p in series if (last_day - dt.date.fromisoformat(d)).days < 365]
    pos = ""
    if len(win) >= 30:
        pct = (sum(v < now for v in win) + 0.5 * sum(v == now for v in win)) / len(win)
        pos = "최근 1년 중 낮은 편이에요" if pct <= 0.2 else ("최근 1년 중 높은 편이에요" if pct >= 0.8 else "")
    if trend or pos:
        out.append("흐름: " + " · ".join(x for x in (trend, pos) if x))
    # 3) 명절 앞 — 작년 같은 명절의 같은 날수 전과, 작년 명절 직전 1주
    cal = holidays() if cal is None else cal
    nxt = next(((e, d) for e, d in cal if 0 <= (d - today).days <= HOLIDAY_AHEAD), None)
    if nxt:
        ev, hday = nxt
        prev = [d for e, d in cal if e == ev and d.year == hday.year - 1]
        if prev:
            gap = (hday - today).days
            ly = _at(series, prev[0] - dt.timedelta(days=gap), WEEK_TOL)
            near = [p for d, p in series if 0 <= (prev[0] - dt.date.fromisoformat(d)).days <= 7]
            bits = []
            if ly:
                p = _pct(now, ly)
                # 2026-12-08 GPT 검토(단감): 위 줄의 오늘 값(6,555원)과 견준 값(시세 이력의 마지막 값)이 달라 5%·6.5%가 엇갈렸다 —
                # 무엇과 견줬는지(기준일·값)를 함께 적는다
                base = f"{last_day.month}/{last_day.day} {now:,}원은 " if last_day != today else ""
                bits.append(
                    f"{base}작년 이맘때({_name(ev)} {gap}일 전) {ly:,}원"
                    + ("과 비슷해요" if abs(p) < 3 else f"보다 {abs(p)}% {'높아요' if p > 0 else '낮아요'}")
                )
            if near and ly:
                peak = round(sum(near) / len(near))
                bits.append(f"작년 {_name(ev)} 직전 1주는 평균 {peak:,}원이었어요")
            if bits:
                out.append(f"{_name(ev)} 앞두고: " + " · ".join(bits))
    # 4) 해마다 이맘때부터 4주 뒤
    yrs = []
    for k in (1, 2):
        try:
            b_day = last_day.replace(year=last_day.year - k)
        except ValueError:
            b_day = last_day.replace(year=last_day.year - k, day=28)
        b, f = _at(series, b_day, WEEK_TOL), _at(series, b_day + dt.timedelta(days=28), WEEK_TOL)
        if b and f:
            yrs.append((b_day.year, _pct(f, b)))
    if len(yrs) == 2:
        txt = " · ".join(f"{w} {'+' if p > 0 else ''}{p}%" for w, (_, p) in zip(("작년", "재작년"), yrs))
        same = (
            " — 해마다 오른 시기예요"
            if all(p >= SEASON_MIN for _, p in yrs)
            else (" — 해마다 내린 시기예요" if all(p <= -SEASON_MIN for _, p in yrs) else "")
        )
        out.append(f"이맘때부터 4주 동안: {txt}{same}")
    if out and tag:  # 어느 시세 기준인지는 첫 줄에 한 번만
        k, _, rest = out[0].partition(": ")
        out[0] = f"{k}{tag}: {rest}"
    return out
