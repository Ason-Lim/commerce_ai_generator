"""수산물 시세 (2026-12-02 사용자: 생선 경매가는 수협·노량진·가락에서 — 대방어가 KAMIS 에 없어 행사 곡선에 가격이 안 보였음).

자료 (모두 공개 자료, 원본 그대로 합계·평균만 낸다)
  data/fish/wipan/*.csv      해수부 위판장별위탁판매현황(data.go.kr 15102792) 월 파일을 품목·상태·일자별로 합친 것
                             — scripts/fetch_mof_wipan.py. 전국 수협 **산지 위판가**, 하루 단위, 원/kg = 위판금액 합 ÷ 위판중량 합.
                             해수부가 다음 달 중순에 올리므로 1~2개월 늦다.
  data/fish/noryangjin.csv   수협 수산경제리포트의 '노량진수산시장 경매가격' 표 (㈜노량진수산시장 일평균 시세의 월·주 평균)
                             — scripts/fetch_suhyup_noryangjin.py. 소비지 **도매 경락가**, 기간 평균이라 기간 안의 날에 같은 값을 펼쳐 계단선으로 그린다.
고르는 순서: 위판(하루 단위) → 없으면 노량진. 가락시장 수산은 서울시농수산식품공사 API 승인이 필요해 아직 없다.
가격은 관측 결과일 뿐 — 키워드 관심과 함께 움직여도 원인이라고 말하지 않는다.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from app.services.trends.forecast import prices as P

FISH_DIR = P.ROOT / "data" / "fish"
WIPAN_DIR = FISH_DIR / "wipan"
NORYANG = FISH_DIR / "noryangjin.csv"
WIPAN_SOURCE = "해수부 위판장별위탁판매현황 (전국 수협 산지 위판장)"
NORYANG_SOURCE = "수협 수산경제리포트 — ㈜노량진수산시장 경락 평균"

# (키워드에 들어 있는 말, 위판 품목, 위판 상태 우선순위, 노량진 품목, 노량진 규격) — 긴 말 먼저 맞춘다
LIVE, FRESH = ("활어", "선어", "냉동"), ("선어", "활어", "냉동")
FISH: list[tuple[str, str, tuple[str, ...], str | None, str]] = [
    ("대방어", "방어", LIVE, "방어", ""), ("방어", "방어", LIVE, "방어", ""),
    ("광어", "넙치", LIVE, "광어", "양식산"), ("넙치", "넙치", LIVE, "광어", "양식산"),
    ("우럭", "조피볼락", LIVE, None, ""), ("조피볼락", "조피볼락", LIVE, None, ""),
    ("참돔", "참돔", LIVE, "참돔", "자연산"), ("감성돔", "감성돔", LIVE, None, ""), ("돌돔", "돌돔", LIVE, None, ""),
    ("옥돔", "옥돔", FRESH, None, ""), ("농어", "농어", LIVE, "농어", "자연산"),
    ("갈치", "갈치류", FRESH, "갈치", ""), ("고등어", "고등어", FRESH, "고등어", ""), ("삼치", "삼치", FRESH, None, ""),
    ("오징어", "살오징어", FRESH, "오징어", ""), ("아귀", "아귀", FRESH, None, ""), ("도루묵", "도루묵", FRESH, None, ""),
    ("전어", "전어", LIVE, None, ""), ("대게", "대게", LIVE, "대게", ""), ("홍게", "붉은대게", LIVE, None, ""),
    ("붉은대게", "붉은대게", LIVE, None, ""), ("꽃게", "꽃게", LIVE, "암꽃게", ""), ("전복", "전복", LIVE, "전복", ""),
    ("주꾸미", "주꾸미", LIVE, None, ""), ("쭈꾸미", "주꾸미", LIVE, None, ""), ("낙지", "낙지", LIVE, None, ""),
    ("문어", "문어", LIVE, None, ""), ("대구", "대구", FRESH, None, ""),
]
# 지명·다른 음식과 겹치는 말은 키워드가 정확히 이 중 하나일 때만 ('대구막창'·'대구 여행' ≠ 생선 대구)
EXACT_ONLY = {"대구": {"대구", "생대구", "대구탕", "대구지리", "대구회"}}


# 2026-12-07 (사용자 메모 '구운 대구 슬라이스'): 가공·조리 상품에 원물(활어·선어) 위판가를 붙이면 오해를 산다 —
#   '오징어채'·'고등어 통조림'·'갈치조림 밀키트'·'구운 오징어'에 원물 시세가 붙었다. 가공 형태 말이 있으면 수산물 시세를 찾지 않는다.
#   탕·지리·회(생물을 사서 끓이거나 써는 말)는 그대로 원물.
PROCESSED_RE = re.compile(
    r"구운|구이|슬라이스|어포|쥐포|육포|진미|통조림|캔(?![디들])|훈제|반건조|말린|건조|조림|밀키트|튀김|까스|가스|스낵|칩|"
    r"젓갈|볶음|양념|무침|게장|어묵|맛살|스틱|포(?=$|\s|\d|[,\])/])|(?<![야생])채(?=$|\s|\d|[,\])/])")


def is_processed(text: str) -> bool:
    return bool(PROCESSED_RE.search(text or ""))


def fish_for(keyword: str) -> dict | None:
    if is_processed(keyword):
        return None
    kw = (keyword or "").replace(" ", "")
    if not kw:
        return None
    for word, item, states, ny_item, ny_spec in sorted(FISH, key=lambda f: -len(f[0])):
        if word not in kw:
            continue
        if word in EXACT_ONLY and kw not in EXACT_ONLY[word]:
            continue
        return {"word": word, "item": item, "states": states, "ny_item": ny_item, "ny_spec": ny_spec}
    return None


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


def _dir_sig(d: Path) -> tuple:
    return tuple(sorted((f.name, _mtime(f)) for f in d.glob("*.csv"))) if d.exists() else ()


# ── 해수부 위판 ─────────────────────────────────────────────
WIPAN_COLS = ["date", "item", "state", "count", "kg", "amount"]


def aggregate_wipan(rows) -> list[dict]:
    """원본 행(dict: 수산물표준코드명·어종상태명·위판일자·위판중량·위판금액) → 품목·상태·일자 합계. 중량 0·숫자 아님은 뺀다."""
    acc: dict[tuple[str, str, str], list[float]] = defaultdict(lambda: [0, 0.0, 0.0])
    for r in rows:
        try:
            kg, amt = float(r["위판중량"]), float(r["위판금액"])
        except (KeyError, TypeError, ValueError):
            continue
        if kg <= 0 or amt <= 0:
            continue
        a = acc[(r["위판일자"].strip()[:10], r["수산물표준코드명"].strip(), r["어종상태명"].strip())]
        a[0] += 1
        a[1] += kg
        a[2] += amt
    return [{"date": d, "item": i, "state": s, "count": int(c), "kg": round(kg, 1), "amount": int(amt)}
            for (d, i, s), (c, kg, amt) in sorted(acc.items())]


@lru_cache(maxsize=2)
def _wipan(_sig: tuple) -> dict[tuple[str, str], dict[str, tuple[float, float]]]:
    """{(품목, 상태): {날짜: (kg, 금액)}} — 같은 날짜가 두 파일에 있으면 뒤(이름순) 파일 값."""
    out: dict[tuple[str, str], dict[str, tuple[float, float]]] = defaultdict(dict)
    for f in sorted(WIPAN_DIR.glob("*.csv")):
        with open(f, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                try:
                    out[(r["item"], r["state"])][r["date"]] = (float(r["kg"]), float(r["amount"]))
                except (KeyError, ValueError):
                    continue
    return dict(out)


def wipan_series(item: str, states: tuple[str, ...], start: str | None, end: str | None) -> tuple[str, list[list]] | None:
    data = _wipan(_dir_sig(WIPAN_DIR))
    have = [s for s in states if (item, s) in data]
    if not have:
        return None
    state = have[0]
    ser = [[d, round(a / kg)] for d, (kg, a) in sorted(data[(item, state)].items())
           if kg > 0 and (not start or d >= start) and (not end or d <= end)]
    return (state, ser) if ser else None


# ── 노량진 (수협 리포트 표) ─────────────────────────────────
NY_COLS = ["start", "end", "item", "spec", "price", "report", "reg"]
_RANGE = re.compile(r"\((\d{1,2})\.(\d{1,2})\s*~\s*(\d{1,2})\.(\d{1,2})\)")
_NUM = r"([\d,]+|-)"
_ROW = re.compile(r"^\s*(?P<name>(?!자연산|양식산)[가-힣()]+?)?\s*(?P<spec>자연산|양식산)?\s*1\s*kg\s+" + r"\s+".join([_NUM] * 4))
_NAME = re.compile(r"^\s*([가-힣()]{1,8})\s*$")


def _year_for(month: int, day: int, not_after: dt.date) -> dt.date:
    """(월, 일)을 not_after 이전의 가장 가까운 날짜로."""
    d = dt.date(not_after.year, month, day)
    return d if d <= not_after else dt.date(not_after.year - 1, month, day)


def _span(r: tuple[int, int, int, int], end_not_after: dt.date) -> tuple[dt.date, dt.date]:
    sm, sd, em, ed = r
    end = _year_for(em, ed, end_not_after)
    return _year_for(sm, sd, end), end


def parse_noryangjin_text(text: str, reg: dt.date, report: str = "") -> list[dict]:
    """리포트 본문 텍스트 → [{start, end, item, spec, price}] — 이번 기간·지난 기간·전년 같은 기간 세 묶음.
    표 머리의 기간은 (전년동기)(지난 기간)(이번 기간) 순서. 이번 기간 끝은 등록일(reg) 이전."""
    i = text.find("노량진수산시장 경매가격")
    if i < 0:
        return []
    j = text.find("출처", i)
    sec = text[i: j if j > 0 else i + 6000]
    ranges = [tuple(int(x) for x in m.groups()) for m in _RANGE.finditer(sec)][:3]
    if len(ranges) < 3:
        return []
    cur = _span(ranges[2], reg)
    prev = _span(ranges[1], cur[0] - dt.timedelta(days=1))
    ly = _span(ranges[0], dt.date(cur[1].year - 1, 12, 31))
    # pypdf 는 '광어 자연산1kg … -0.5% 양식산1kg …'처럼 규격 두 줄을 한 줄로 붙인다 — 규격 앞에서 줄을 나눈다
    sec = re.sub(r"(%)\s+(자연산|양식산)(\s*1\s*kg)", r"\1\n\2\3", sec)
    lines = sec.splitlines()
    out, group = [], ""
    for k, ln in enumerate(lines):
        m = _ROW.match(ln)
        if not m:
            continue
        name = (m.group("name") or "").strip()
        if not name:       # '광어'·'참돔'처럼 규격 두 줄에 걸친 이름은 바로 위·아래 줄에 따로 있다
            for off in (-1, 1, -2, -3):
                n = _NAME.match(lines[k + off]) if 0 <= k + off < len(lines) else None
                if n:
                    name = n.group(1)
                    break
        if not name and m.group("spec"):
            name = group
        if not name:
            continue
        if m.group("spec"):
            group = name
        name = {"꽃게(암)": "암꽃게", "꽃게(수)": "수꽃게"}.get(name, name)
        vals = [m.group(i) for i in range(3, 7)]   # 연평균, 전년동기, 지난 기간, 이번 기간
        for (s, e), v in ((ly, vals[1]), (prev, vals[2]), (cur, vals[3])):
            if v and v != "-":
                out.append({"start": s.isoformat(), "end": e.isoformat(), "item": name, "spec": m.group("spec") or "",
                            "price": int(v.replace(",", "")), "report": report, "reg": reg.isoformat()})
    return out


@lru_cache(maxsize=2)
def _noryang(_mt: float) -> tuple[dict, ...]:
    if not NORYANG.exists():
        return ()
    with open(NORYANG, encoding="utf-8", newline="") as fh:
        return tuple(csv.DictReader(fh))


def noryang_series(item: str, spec: str, start: str | None, end: str | None) -> list[list]:
    """기간 평균을 그 기간의 날마다 펼친다 (겹치면 짧은 기간 = 주간 값, 같으면 늦게 나온 리포트)."""
    rows = [r for r in _noryang(_mtime(NORYANG)) if r["item"] == item and r["spec"] == spec]
    day: dict[str, tuple[int, str, int]] = {}
    for r in rows:
        try:
            s, e, p = dt.date.fromisoformat(r["start"]), dt.date.fromisoformat(r["end"]), int(r["price"])
        except ValueError:
            continue
        length = (e - s).days
        d = s
        while d <= e:
            key, cand = d.isoformat(), (-length, r["reg"], p)
            if key not in day or cand[:2] > day[key][:2]:
                day[key] = cand
            d += dt.timedelta(days=1)
    return [[d, v[2]] for d, v in sorted(day.items()) if (not start or d >= start) and (not end or d <= end)]


def price_series(keyword: str, *, start: str | None = None, end: str | None = None) -> dict | None:
    """수산물 키워드면 price_link.price_series 와 같은 모양, 아니면 None."""
    f = fish_for(keyword)
    if f is None:
        return None
    w = wipan_series(f["item"], f["states"], start, end)
    ny = noryang_series(f["ny_item"], f["ny_spec"], start, end) if f["ny_item"] else []
    # 하루 단위 위판을 먼저 — 다만 위판 백필 전이라 노량진 기록이 두 달 넘게 더 길면 노량진 (지난해 행사 비교가 되도록)
    use_ny = bool(ny) and (not w or ny[0][0] < (dt.date.fromisoformat(w[1][0][0]) - dt.timedelta(days=60)).isoformat())
    if w and not use_ny:
        state, ser = w
        return {"status": "ok", "item": f"{f['item']} ({state})", "kind": state, "rank": "", "unit": "1kg", "cls": "wipan",
                "cls_label": "산지 위판", "source": WIPAN_SOURCE, "via": f"수산물 '{f['word']}'", "series": ser,
                "note": "전국 수협 위판장 거래를 날마다 합친 kg당 값이에요 (작은 것·큰 것이 섞인 평균, 해수부 공개가 1~2개월 늦어요)."}
    if ny:
        label = f["ny_item"] + (f" ({f['ny_spec']})" if f["ny_spec"] else "")
        return {"status": "ok", "item": label, "kind": f["ny_spec"], "rank": "", "unit": "1kg", "cls": "noryangjin",
                "cls_label": "노량진 경락", "source": NORYANG_SOURCE, "via": f"수산물 '{f['word']}'", "series": ny,
                "note": "노량진 월·주 평균을 그 기간에 펼친 계단선이에요 (하루 값 아님, 리포트가 한 달쯤 늦어요)."}
    return {"status": "none", "why": f"'{f['word']}' 수산물 시세 자료가 아직 없어요 "
                                     "(scripts/fetch_mof_wipan.py 로 해수부 위판 자료를 받아 주세요)."}
