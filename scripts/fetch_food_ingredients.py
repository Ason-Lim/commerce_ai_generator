"""원재료 자료 미리 받기 (식품안전나라 C002 '식품(첨가물)품목제조보고(원재료)') — 2026-12-18.

    uv run python scripts/fetch_food_ingredients.py            # 영양 자료와 같은 이름표 전부
    uv run python scripts/fetch_food_ingredients.py 비요뜨      # 이 이름만 더 받기
    uv run python scripts/fetch_food_ingredients.py --tteok    # 떡 (commerce/raw_facts.py 가 회사와 종류로 본다, 2026-12-30)

영양 자료(var/nutrition/snacks.csv)와 **품목제조보고번호**로 잇는다 — 이름이 비슷한 다른 제품의 원재료를 붙이지 않으려고.
그래서 대화는 '영양 자료와 같은 제품으로 확인된 상품'에만 원재료를 말한다 (commerce/ingredients.py).
공공데이터만 담는다 — 쿠팡 상품 정보는 담지 않는다. 키는 .env 의 FOODSAFETY_API_KEY (화면에 쓰지 않음).
축산물(우유·발효유·햄 등)은 이 자료에 없다 → scripts/fetch_livestock_ingredients.py 가 같은 파일에 더한다 (C006).
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_food_nutrition import NAMES, env_values, line_names  # noqa: E402

OUT = ROOT / "var/nutrition/ingredients.csv"
BASE = "http://openapi.foodsafetykorea.go.kr/api"
# 한 번에 하나씩만 부른다 — 동시에 부르면 INFO-500(접속 중인 인증키)
TTEOK = ("떡국떡", "떡국 떡", "조랭이", "떡볶이떡", "떡볶이 떡", "가래떡", "찹쌀떡", "인절미")
PAGE = 1000  # 한 번에 받을 수 있는 최대 줄 수
COLS = {
    "report": "PRDLST_REPORT_NO",
    "name": "PRDLST_NM",
    "maker": "BSSH_NM",
    "kind": "PRDLST_DCNM",
    "raw": "RAWMTRL_NM",
    "permit": "PRMS_DT",
    "changed": "CHNG_DT",
}


def page(key: str, name: str, start: int) -> tuple[int, list[dict]]:
    url = f"{BASE}/{key}/C002/json/{start}/{start + PAGE - 1}/PRDLST_NM={urllib.parse.quote(name)}"
    for wait in (3, 10, None):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = json.loads(r.read()).get("C002") or {}
            code = (data.get("RESULT") or {}).get("CODE")
            if code == "INFO-200":  # 해당하는 데이터가 없음
                return 0, []
            if code != "INFO-000":
                raise ValueError(f"{code} {(data.get('RESULT') or {}).get('MSG')}")
            return int(data.get("total_count") or 0), data.get("row") or []
        except OSError, ValueError:
            if wait is None:
                raise
            time.sleep(wait)
    return 0, []


def row(item: dict) -> dict | None:
    got = {k: " ".join(str(item.get(v) or "").split()) for k, v in COLS.items()}
    return got if got["report"] and got["raw"] else None


def main() -> int:
    key = (env_values().get("FOODSAFETY_API_KEY") or "").strip()
    if not key:
        print(".env 의 FOODSAFETY_API_KEY= 뒤가 비어 있어요.")
        return 1
    names = list(TTEOK) if sys.argv[1:] == ["--tteok"] else sys.argv[1:] or list(dict.fromkeys(list(NAMES) + line_names()))
    rows: dict[str, dict] = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8") as f:
            rows = {r["report"]: r for r in csv.DictReader(f)}
    failed = []
    for name in names:
        try:
            total, items = page(key, name, 1)
            for start in range(PAGE + 1, total + 1, PAGE):
                items += page(key, name, start)[1]
        except (OSError, ValueError) as e:
            failed.append(name)
            print(f"{name}: 받지 못했어요 ({e})", flush=True)
            continue
        got = [r for r in map(row, items) if r]
        rows.update((r["report"], r) for r in got)
        print(f"{name}: 전체 {total}건 중 {len(got)}건", flush=True)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, COLS)
            w.writeheader()
            w.writerows(rows[c] for c in sorted(rows))
        tmp.replace(OUT)
    print(
        f"모두 {len(rows)}건을 {OUT.relative_to(ROOT)} 에 두었어요."
        + (f" 다시 받을 이름: {' '.join(failed)}" if failed else "")
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
