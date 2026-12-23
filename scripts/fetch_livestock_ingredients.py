"""축산물 원재료 자료 더하기 (식품안전나라 C006 '축산물품목제조보고(원재료)') — 2026-12-23.

    uv run python scripts/fetch_livestock_ingredients.py --csv C006.csv.gz   # 처음 한 번: 누리집에서 내려받은 전체 파일
    uv run python scripts/fetch_livestock_ingredients.py                      # 그 뒤: 최근 7일에 바뀐 것만 API 로

요거트·우유·햄·구운란 같은 축산물은 C002(fetch_food_ingredients.py)에 없다. 같은 파일 var/nutrition/ingredients.csv 에 더하고,
영양 자료(snacks.csv)에 있는 **품목제조보고번호**만 담는다 — 대화가 그 번호로만 잇기 때문 (전체는 57만 건).
C006 API 는 이름으로 찾을 수 없고 변경일자로는 7일 앞까지만 준다. 그래서 처음은 파일로 받는다.
키는 .env 의 FOODSAFETY_API_KEY (화면에 쓰지 않음).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from app.services.commerce.ingredients import items as split_items  # noqa: E402
from fetch_food_ingredients import BASE, COLS, OUT, PAGE  # noqa: E402
from fetch_food_ingredients import row as base_row  # noqa: E402
from fetch_food_nutrition import env_values  # noqa: E402


def ordered(raw: str, order: str | None) -> str:
    """'우유, 유산균' + '4,3' → 표시 순서대로. 개수가 맞지 않으면 그대로 둔다."""
    names = [x.strip() for x in split_items(raw)]
    try:
        nums = [int(x) for x in (order or "").split(",")]
    except ValueError:
        return raw
    if len(names) != len(nums) or len(set(nums)) != len(nums):
        return raw
    return ", ".join(n for _, n in sorted(zip(nums, names, strict=True)))


def row(item: dict) -> dict | None:
    got = base_row(item)
    return {**got, "raw": ordered(got["raw"], item.get("RAWMTRL_ORDNO"))} if got else None


def changed(key: str, since: date) -> Iterable[dict]:
    start = 1
    while True:
        url = f"{BASE}/{key}/C006/json/{start}/{start + PAGE - 1}/CHNG_DT={since:%Y%m%d}"
        with urllib.request.urlopen(url, timeout=120) as r:
            data = json.loads(r.read()).get("C006") or {}
        code = (data.get("RESULT") or {}).get("CODE")
        if code == "INFO-200":  # 해당하는 데이터가 없음
            return
        if code != "INFO-000":
            raise ValueError(f"{code} {(data.get('RESULT') or {}).get('MSG')}")
        rows = data.get("row") or []
        yield from rows
        start += PAGE
        if not rows or start > int(data.get("total_count") or 0):
            return


def main(argv: list[str] | None = None) -> int:
    from fetch_food_recalls import from_csv

    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args(argv)
    snacks = OUT.with_name("snacks.csv")
    if not snacks.exists():
        print("영양 자료(snacks.csv)가 없어요 — scripts/fetch_food_nutrition.py 를 먼저 돌려 주세요.")
        return 1
    with snacks.open(encoding="utf-8", newline="") as f:
        want = {r["report"] for r in csv.DictReader(f) if r.get("report")}
    rows: dict[str, dict] = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8", newline="") as f:
            rows = {r["report"]: r for r in csv.DictReader(f)}
    key = (env_values().get("FOODSAFETY_API_KEY") or "").strip()
    if not a.csv and not key:
        print(".env 의 FOODSAFETY_API_KEY= 뒤가 비어 있어요.")
        return 1
    seen = new = 0
    try:
        for it in from_csv(a.csv) if a.csv else changed(key, date.today() - timedelta(days=6)):
            seen += 1
            if it.get("PRDLST_REPORT_NO") in want and (got := row(it)):
                new += got["report"] not in rows
                rows[got["report"]] = got
    except (OSError, ValueError) as e:
        print(
            f"받지 못했어요 ({type(e).__name__}: {e if isinstance(e, ValueError) else ''}) — 앞서 받은 자료를 그대로 써요."
        )
        return 1
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows[c] for c in sorted(rows))
    tmp.replace(OUT)
    print(f"축산물 {seen:,}건을 보고 새 제품 {new:,}건을 더했어요. 원재료 자료는 모두 {len(rows):,}건이에요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
