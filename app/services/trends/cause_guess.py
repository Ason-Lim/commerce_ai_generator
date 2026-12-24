"""비어 있는 계기 칸에 적는 '추정' (2026-12-24 사용자: "비워 있는 것보다는 추정이라도").

근거가 있을 때만 적고, 그 근거를 함께 남긴다.
  ① 이름이 이어지는 식품이 같은 날 함께 뛰었는가 ('서울우유생크림' ↔ '생크림')
  ② 며칠 안에 그 식품을 많이 찾는 행사가 있는가 (data/event_calendar.csv 의 식품 메모)
여기서 채운 계기(cause)는 public=False 라서 그대로는 손님 화면·글에 나가지 않고, 사람이 적는 '확인된 원인'과도 따로다.
손님에게는 season 칸만 '추정'이라고 밝혀 보인다 (2026-12-24 사용자: "추정 표시로 보여주세요") — 행사 달력과 이어지는
계절·명절 수요뿐이다. 방송·연예인·영상 이야기는 지금처럼 출처가 확인된 것만 나간다.
"""

from __future__ import annotations

import datetime as dt

from app.services.trends import cause_candidates

LABEL = "추정 · 함께 뛴 검색어 기준"
AHEAD = 10  # 행사가 뛴 날부터 며칠 안에 있어야 하는가
SAME = {"크리스마스": ("성탄",), "동지": ("동짓",), "설날": ("설 ", "설을")}  # 같은 행사를 부르는 다른 말
EVENT_TYPES = ("fixed", "lunar", "computed", "solar_term")
RELATED_ROWS = 3
UNKNOWN = "불명"
SEASON_KINDS = ("선물·시즌", "할인·행사")


def _flat(text: str | None) -> str:
    return "".join((text or "").split()).lower()


def _spikes(item: dict) -> list[str]:
    return (item.get("cause_candidates") or {}).get("spikes") or cause_candidates.spike_days(item.get("series") or [])


def _shared_day(a: dict, b: dict) -> str | None:
    """두 식품이 같은 날 뛰었으면 그날(가장 최근)."""
    days = set(_spikes(a)) & set(_spikes(b))
    return max(days) if days else None


def relatives(item: dict, items: list[dict]) -> list[tuple[dict, str]]:
    """이름이 이어지고(한쪽이 다른 쪽을 품음, 두 글자 이상) 같은 날 뛴 식품. 이름이 긴 것부터."""
    me, out = _flat(item.get("keyword")), []
    for other in items:
        name = _flat(other.get("keyword"))
        if other is item or min(len(me), len(name)) < 2 or name == me or not (name in me or me in name):
            continue
        day = _shared_day(item, other)
        if day:
            out.append((other, day))
    return sorted(out, key=lambda x: -len(_flat(x[0]["keyword"])))


def _foods(row: dict) -> list[str]:
    return [_flat(w) for w in (row.get("note") or "").split("—")[0].split("·") if w.strip()]


def _fits(item: dict, row: dict) -> bool:
    name = _flat(item.get("keyword"))
    return _flat(row["event"]) in name or any(f == name or (len(f) >= 2 and f in name) for f in _foods(row))


def _names(event: str, text: str) -> bool:
    return any(w in text for w in (event, *SAME.get(event, ())))


def _event(
    item: dict, items: list[dict], day: str, rows: list[dict], texts: list[str]
) -> tuple[dict, list[str]] | None:
    """(행사, 함께 뛴 행사 식품 이름). 식품 이름이 그 행사와 이어지면 그것이 먼저다. 아니면 짐작한 계기(texts)가
    그 행사를 말하고, 그 행사 식품도 같은 날 뛰었을 때만 (12-24 실제 목록: 팥죽에 크리스마스, 케이크시트에 동지가 붙었다)."""
    d, best = dt.date.fromisoformat(day), None
    for row in rows:
        if row.get("type") not in EVENT_TYPES or row["event"].endswith(("연휴 시작", "연휴 끝")):
            continue
        if not 0 <= (dt.date.fromisoformat(row["date"]) - d).days <= AHEAD:
            continue
        movers = [x["keyword"] for x in items if x is not item and _fits(x, row) and _shared_day(item, x)]
        own = _fits(item, row)
        if not own and not (movers and any(_names(row["event"], t) for t in texts)):
            continue
        key = (own, len(movers), -len(row["event"]))  # 같으면 이름이 짧은 쪽 ('크리스마스이브'보다 '크리스마스')
        if best is None or key > best[0]:
            best = (key, row, movers)
    return (best[1], best[2]) if best else None


def _j(word: str, with_final: str, without: str) -> str:
    last = word[-1:]
    return with_final if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else without


def _md(day: str) -> str:
    return f"{int(day[5:7])}월 {int(day[8:10])}일"


def _before(event: str) -> str:
    return f"{event}{_j(event, '을', '를')} 앞두고 찾는 사람이 늘어난 것으로 보여요"


def _around(event: str) -> str:
    return f"{event} 무렵에 찾는 사람이 늘어난 것으로 보여요"


def retell(items: list[dict], today: dt.date) -> None:
    """행사가 지났으면 '앞두고'를 '무렵에'로 — 리포트는 그대로 두고 읽을 때마다 고친다 (2026-12-24 동지가 지난 뒤에도
    팥죽에 '동지를 앞두고'가 나왔다). 행사 날짜(event_date)가 없는 옛 리포트는 적힌 문장 그대로."""
    for it in items:
        for box, key in ((it.get("season"), "text"), (it.get("cause"), "cause")):
            day = (box or {}).get("event_date")
            if day:
                box[key] = (_around if today.isoformat() > day else _before)(box["event"])


def guess(item: dict, items: list[dict], rows: list[dict]) -> dict | None:
    spikes = _spikes(item)
    if not spikes:
        return None
    known = [(o, d) for o, d in relatives(item, items)
             if (o.get("cause") or {}).get("kind") not in (None, UNKNOWN) and (o["cause"].get("label") != LABEL)]  # fmt: skip
    found = _event(
        item, items, spikes[-1], rows, [o["cause"]["cause"] for o, _d in known if o["cause"]["kind"] in SEASON_KINDS]
    )
    if not known and not found:
        return None
    basis = []
    if known:
        other, day = known[0]
        basis.append(f"'{other['keyword']}'도 같은 날({_md(day)}) 뛰었어요")
    if found:
        row, movers = found
        name = row["event"]
        text, kind = _before(name), "선물·시즌"
        basis.append(f"{name}{_j(name, '이', '가')} {_md(row['date'])}이에요")
        if movers:
            basis.append(f"{', '.join(movers[:3])}도 함께 뛰었어요")
    else:
        text, kind = known[0][0]["cause"]["cause"], known[0][0]["cause"]["kind"]
    return {"cause": text, "kind": kind, "confidence": "low", "label": LABEL, "public": False, "hidden": "guess",
            "basis": basis, **({"event": found[0]["event"], "event_date": found[0]["date"]} if found else {})}  # fmt: skip


def season(item: dict, items: list[dict], rows: list[dict]) -> dict | None:
    """손님에게 '추정'으로 보일 계절·명절 수요 {'text', 'event', 'with'} — 다른 계기(방송·출시 등)가 짐작되면 적지 않는다."""
    spikes, kind = _spikes(item), (item.get("cause") or {}).get("kind")
    if not spikes or kind not in (None, UNKNOWN, *SEASON_KINDS):
        return None
    found = _event(item, items, spikes[-1], rows, [item["cause"]["cause"]] if kind in SEASON_KINDS else [])
    if not found:
        return None
    row, movers = found
    return {"text": _before(row["event"]), "event": row["event"], "event_date": row["date"], "with": movers[:3]}


def fill(items: list[dict], rows: list[dict] | None = None) -> None:
    """계기가 비었거나 AI 가 '불명'이라고 한 식품에만 적는다. 후보가 없는 식품에는 친척 식품의 후보도 붙인다."""
    if rows is None:
        from app.services.trends.forecast import calendar

        rows = calendar.load()
    got = {id(it): guess(it, items, rows) for it in items if (it.get("cause") or {}).get("kind") in (None, UNKNOWN)}
    for it in items:
        if got.get(id(it)):
            it["cause"] = got[id(it)]
    for it in items:
        it["season"] = season(it, items, rows)
        found = it.get("cause_candidates")
        if not found or found.get("rows"):
            continue
        near = next(((o, d) for o, d in relatives(it, items) if (o.get("cause_candidates") or {}).get("rows")), None)
        if near:
            other, day = near
            found["related"] = {"keyword": other["keyword"], "day": day,
                                "rows": other["cause_candidates"]["rows"][:RELATED_ROWS]}  # fmt: skip
