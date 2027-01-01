"""저녁 야식 카드의 후보와 '요즘 찾는 야식' 검색 배수를 만든다 (2026-12-31, app/services/trends/night.py).

매일 10시 scripts/run_trend_examples.sh 가 낮 카드 다음에 실행하고, 이어서 verify_trend_examples.py --night 가 실제로 물어보고 고른다.
검색량을 못 받으면 '요즘' 없이 철에 맞는 야식만으로 후보를 만든다.

사용: uv run python scripts/update_night_examples.py [--dry-run] [--trend-only]
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def datalab():
    from dotenv import dotenv_values

    from app.services.trends.surge import DataLab

    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    cid, secret = (env.get("NAVER_CLIENT_ID") or "").strip(), (env.get("NAVER_CLIENT_SECRET") or "").strip()
    return DataLab(cid, secret) if cid and secret else None


def write(path: Path, data) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    print(f"저장: {path}")


def main(argv: list[str], lab=None) -> int:
    from app.services.trends import card_plan, examples, home_cards, night

    today, folder, dry = date.today(), examples.folder(), "--dry-run" in argv
    lab = lab or datalab()
    got = night.measure(lab, today - timedelta(days=1)) if lab else {"rows": []}
    if not got["rows"]:
        print(f"-- 야식 검색량 없음 ({'; '.join(lab.errors[:2]) if lab else '네이버 키 없음'})", file=sys.stderr)
    elif not dry:
        write(folder / f"night_trend_{today}.json", got)
    for r in got["rows"][:8]:
        print(f"  {r['name']} {r['ratio']}배 (작년 이맘때 {r['last_year']}배)")
    if "--trend-only" in argv:
        return 0
    up = {"rows": [r for r in got["rows"] if r["ratio"] >= night.RISE]}
    weather = home_cards.notable_weather(home_cards.load_weather(today))
    slots = night.build(
        today, up, night.recent_names(today, folder), (weather or {}).get("kind"), card_plan.sports_on(today)
    )
    for slot, rows in slots.items():
        print(f"{slot}: " + ", ".join(f"{r['keyword']}({r['tpl'][6:]})" for r in rows))
    if not dry:
        write(folder / f"night_examples_candidates_{today}.json", slots)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
