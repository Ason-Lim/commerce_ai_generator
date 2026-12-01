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
    "2026-12-08": {"place": "서울", "today_min": -3, "today_max": 1, "today_snow_cm": 3.0},
    "2026-12-15": {"place": "서울", "today_min": 4, "today_max": 9, "today_precip_mm": 12.0, "today_precip_prob": 90},
    "2027-01-12": {"place": "서울", "today_min": -12, "today_max": -4},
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
    hist: list[dict] = []     # 날마다 {"tpl": set, "food": set}
    lines = [f"# 홈 카드 미리 보기 ({start} 부터 {a.days}일)", "", f"- 순위: {src}",
             "- 날마다 칸의 첫 후보를 그날 카드로 봄 (실제는 검증이 후보를 떨어뜨릴 수 있음)", "",
             "| 날짜 | ① | ② | ③ | ④ |", "|---|---|---|---|---|"]
    for i in range(a.days):
        day = start + dt.timedelta(days=i)
        recent = hist[-cp.TEMPLATE_REPEAT_DAYS:]
        history = {"tpl": set().union(*(h["tpl"] for h in recent)) if recent else set(),
                   "food": set().union(*(h["food"] for h in recent)) if recent else set()}
        weather = DEMO_WEATHER.get(day.isoformat()) if a.demo_weather else None
        demo = weather is not None
        if weather is None:
            weather = hc.load_weather(day) or {}
        slots = ute.build_slots(by_cat, set(), day, today=day, surge=[], weather=weather, history=history)
        cells, used, today_h = [], set(), {"tpl": set(), "food": set()}
        for name in hc.SLOTS:
            card = next((r for r in slots.get(name, []) if r["keyword"] not in used), None)
            if not card:
                cells.append("—")
                continue
            used.add(card["keyword"])
            today_h["tpl"].add(card.get("tpl") or "")
            today_h["food"] |= {card["keyword"], cp.canon(card["keyword"])}
            q = card["question"].replace("|", "/")
            cells.append(f"**{card['category']}**{' (가정)' if demo and name == hc.SLOT_LIFE else ''} {q}")
        hist.append(today_h)
        lines.append(f"| {day.month}/{day.day}({'월화수목금토일'[day.weekday()]}) | " + " | ".join(cells) + " |")
    text = "\n".join(lines) + "\n"
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
