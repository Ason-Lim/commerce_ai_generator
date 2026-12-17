#!/usr/bin/env python3
"""홈 카드 미리 보기 — 날짜를 바꿔 가며 하루 4칸이 어떻게 바뀌는지 표로 본다 (2026-12-01, 검증·저장 없음).

    uv run python scripts/preview_home_cards.py --from 2026-12-01 --days 21 [--demo-weather] [--out var/logs/x.md]

- 순위: update_trend_examples 와 같은 네이버 순위 파일(맥). 없으면 저장소의 최근 후보 파일 키워드로 만든 가짜 순위(표시함).
- 날마다 칸의 첫 후보를 그날 카드로 보고, 그 틀·식품을 다음 날 '최근 7일'에 넣는다 (실제는 검증이 후보를 떨어뜨릴 수 있음).
- 행사 달력·스포츠 일정·요일은 그 날짜 기준. 날씨는 저장된 파일이 있는 날만, --demo-weather 면 정해 둔 날에 눈·비·한파를 가정.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEMO_WEATHER = {   # 가정 — 화면에 '(가정)' 표시
    "2026-12-08": {"date": "2026-12-08", "place": "서울", "today_min": -3, "today_max": 1, "today_snow_cm": 3.0},
    "2026-12-15": {"date": "2026-12-15", "place": "서울", "today_min": 4, "today_max": 9, "today_precip_mm": 12.0,
                   "today_precip_prob": 90},
    "2027-01-12": {"date": "2027-01-12", "place": "서울", "today_min": -12, "today_max": -4},
}


def _ute():
    spec = importlib.util.spec_from_file_location("ute", ROOT / "scripts" / "update_trend_examples.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _fake_by_cat(ute) -> dict:
    """최근 후보 파일의 키워드로 만든 가짜 순위 — 칸마다 성격이 남도록 (오름 = 지금 오르는 칸에서 왔으면 큼)."""
    seen: dict[str, str] = {}
    for f in sorted(glob.glob(str(ute.OUT_DIR / "trend_examples_candidates_*.json")))[-10:]:
        for slot, rows in json.loads(Path(f).read_text(encoding="utf-8")).items():
            for r in rows:
                seen.setdefault(r.get("ingredient") or r["keyword"], slot)
    by_cat = {c[0]: [] for c in ute.CATEGORIES}
    for i, (kw, slot) in enumerate(seen.items()):
        cat = ute.CATEGORIES[ute.classify(kw)][0]
        rise = 60 - i if slot == "지금 오르는" else 20 - (i % 15)
        now = 10 + i
        by_cat[cat].append((rise / now ** 0.5, kw, now, now + rise, rise, False))
    return by_cat


def _gaps(days: list[dt.date]) -> list[int]:
    return [(b - a).days for a, b in zip(days, days[1:])]


def stats(shown: list[tuple], n_days: int) -> list[str]:
    """틀별·소재별 노출 횟수, 최단 재등장 간격, 같은 칸 연속 같은 목적, 하루 안 목적 겹침, 규칙 완화 횟수."""
    from collections import Counter, defaultdict

    by_tpl, by_mat, by_kw = defaultdict(list), defaultdict(list), defaultdict(list)
    relax = Counter()
    for day, slot, c in shown:
        by_tpl[(slot, c.get("tpl") or "-")].append(day)
        by_mat[c.get("material") or c["keyword"]].append(day)
        by_kw[c["keyword"]].append(day)
        for r in c.get("relaxed") or []:
            relax[r] += 1
    out = ["## 통계", "", f"- 카드 {len(shown)}장 / {n_days}일", ""]
    out += ["### 틀별 노출 (칸 · 틀 · 횟수 · 최단 재등장 일)", "", "| 칸 | 틀 | 횟수 | 최단 간격 |", "|---|---|---|---|"]
    for (slot, tpl), ds in sorted(by_tpl.items(), key=lambda x: (-len(x[1]), x[0])):
        g = _gaps(ds)
        out.append(f"| {slot} | {tpl} | {len(ds)} | {min(g) if g else '-'} |")
    out += ["", "### 소재별 노출 (상위 20)", "", "| 소재 | 횟수 | 최단 간격 |", "|---|---|---|"]
    for m, ds in sorted(by_mat.items(), key=lambda x: -len(x[1]))[:20]:
        g = _gaps(ds)
        out.append(f"| {m} | {len(ds)} | {min(g) if g else '-'} |")
    kw_gaps = [min(_gaps(ds)) for ds in by_kw.values() if len(ds) > 1]
    soon_back = Counter()          # 2일 안에 같은 키워드가 다시 나온 칸 (어느 칸에서 다시 나왔나)
    last_seen: dict = {}
    for day, slot, c in sorted(shown, key=lambda x: x[0]):
        prev = last_seen.get(c["keyword"])
        if prev is not None and (day - prev).days <= 2:
            soon_back[slot] += 1
        last_seen[c["keyword"]] = day
    mat_gaps = [min(_gaps(ds)) for ds in by_mat.values() if len(ds) > 1]
    by_day_slot = {(d, s): c for d, s, c in shown}
    next_same = Counter(f"{s}·{c.get('purpose')}" for (d, s), c in by_day_slot.items()
                        if (d + dt.timedelta(days=1), s) in by_day_slot
                        and by_day_slot[(d + dt.timedelta(days=1), s)].get("purpose") == c.get("purpose"))
    same_purpose_next = sum(next_same.values())
    same_purpose_day = 0
    for d in {d for d, _, _ in shown}:
        ps = [c.get("purpose") for dd, _, c in shown if dd == d]
        same_purpose_day += len(ps) - len(set(ps))
    out += ["", "### 요약", "",
            f"- 같은 키워드 최단 재등장: {min(kw_gaps) if kw_gaps else '없음'}일 (재등장 키워드 {len(kw_gaps)}개)",
            f"- 2일 안에 같은 키워드가 다시 나온 횟수: {sum(soon_back.values())}번 ("
            + (", ".join(f"{k} {v}" for k, v in soon_back.most_common()) or "없음") + ")",
            f"- 같은 소재 최단 재등장: {min(mat_gaps) if mat_gaps else '없음'}일 (0일 = 같은 날 두 칸 — '오늘 같은 소재' 완화)",
            f"- 같은 칸 이틀 연속 같은 질문 목적: {same_purpose_next}번 ("
            + ", ".join(f"{k} {v}" for k, v in next_same.most_common(6)) + ")",
            f"- 하루 4장 안에서 질문 목적 겹침: {same_purpose_day}번",
            "- 후보가 모자라 규칙을 푼 횟수: " + (", ".join(f"{k} {v}" for k, v in relax.most_common()) or "없음")]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default=dt.date.today().isoformat())
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--demo-weather", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    ute = _ute()
    from app.services.trends import card_plan as cp
    from app.services.trends import home_cards as hc

    data = ute.load_naver()
    if len(data) >= 4:
        dates = sorted(data)
        by_cat, src = ute.candidates(data, dates, dates[-1]), f"네이버 순위 {dates[-1]}"
    else:
        by_cat, src = _fake_by_cat(ute), "가짜 순위 (최근 후보 파일 키워드 — 맥에서는 실제 순위로 돌아요)"
    start = dt.date.fromisoformat(a.start)
    hist: list[dict] = []     # 날마다 {"tpl": set, "food": set, "purpose": {칸: 목적}}
    shown: list[tuple] = []   # (날짜, 칸, 카드)
    lines = [f"# 홈 카드 미리 보기 ({start} 부터 {a.days}일)", "", f"- 순위: {src}",
             "- 날마다 칸의 첫 후보를 그날 카드로 봄 (실제는 검증이 후보를 떨어뜨릴 수 있음). ③ 레시피 칸의 말은 재료 이름"
             " — 실제로는 검증이 요리 이름을 찾아 바꿈", "",
             "| 날짜 | ① | ② | ③ | ④ |", "|---|---|---|---|---|"]
    for i in range(a.days):
        day = start + dt.timedelta(days=i)
        recent = hist[-cp.TEMPLATE_REPEAT_DAYS:]
        ages = {}
        for back, h in enumerate(reversed(recent), start=1):
            for t in h["tpl"]:
                ages.setdefault(t, back)
        history = {"tpl": ages,
                   "food": set().union(*(h["food"] for h in recent)) if recent else set(),
                   "purpose_yesterday": hist[-1]["purpose"] if hist else {}, "age": {}, "asked": {}}
        for d0, _s, c0 in shown:                  # 최근 한 달 (실제 long_history 와 같은 값)
            if (back := (day - d0).days) <= cp.QUESTION_REPEAT_DAYS:
                for k in {c0["keyword"], cp.canon(c0["keyword"])}:
                    history["age"][k] = min(back, history["age"].get(k, 99))
                    history["asked"].setdefault(k, set()).add(c0.get("tpl"))
        weather = DEMO_WEATHER.get(day.isoformat()) if a.demo_weather else None
        demo = weather is not None
        if weather is None:
            weather = hc.load_weather(day) or {}
        slots = ute.build_slots(by_cat, set(), day, today=day, surge=[], weather=weather, history=history)
        cells, used, today_h = [], set(), {"tpl": set(), "food": set(), "purpose": {}}
        for name in hc.SLOTS:
            card = next((r for r in slots.get(name, []) if r["keyword"] not in used and r.get("material") not in used),
                        None) or next((r for r in slots.get(name, []) if r["keyword"] not in used), None)
            if not card:
                cells.append("—")
                continue
            used |= {card["keyword"], card.get("material")}
            today_h["tpl"].add(card.get("tpl") or "")
            today_h["food"] |= {card["keyword"], cp.canon(card["keyword"]), cp.material(card["keyword"])}
            today_h["purpose"][name] = card.get("purpose")
            shown.append((day, name, card))
            q = card["question"].replace("|", "/")
            mark = " (가정)" if demo and name == hc.SLOT_LIFE else ""
            relax = f" _[완화: {', '.join(card['relaxed'])}]_" if card.get("relaxed") else ""
            cells.append(f"**{card['category']}**{mark} {q}{relax}")
        hist.append(today_h)
        lines.append(f"| {day.month}/{day.day}({'월화수목금토일'[day.weekday()]}) | " + " | ".join(cells) + " |")
    lines += [""] + stats(shown, a.days)
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
