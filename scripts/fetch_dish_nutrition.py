"""음식(요리)과 원재료의 열량 자료 받기 (식약처 식품영양성분DB · 공공데이터포털 15127578) — 2027-01-01.

    uv run python scripts/fetch_dish_nutrition.py                 # 음식과 원재료성 식품 전부 (몇 분)
    uv run python scripts/fetch_dish_nutrition.py --env 경로 --out 경로

var/nutrition/dishes_raw.csv 에 받은 그대로 둔다. 대화는 이 파일을 읽지 않고, 여기서 고른 data/food_reports/calorie/facts.yaml 만 읽는다.
키는 .env 에서 읽고 화면에 쓰지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://apis.data.go.kr/1471000/FoodNtrCpntDbInfo03"
PAGE = 100
# 조건 가운데 DB_GRP_NM(음식·원재료성)은 먹지 않고 DB_CLASS_NM 은 먹는다 (2027-01-01 확인) — 대표 자료를 모두 받아 여기서 고른다
CLASS = "품목대표"
MOST = 20000  # 이보다 많으면 조건이 먹지 않은 것이라 멈춘다
COLS = {
    "code": "FOOD_CD", "name": "FOOD_NM_KR", "group": "DB_GRP_NM", "class": "DB_CLASS_NM", "maker": "MAKER_NM",
    "cat1": "FOOD_CAT1_NM", "ref": "FOOD_REF_NM", "cat2": "FOOD_CAT2_NM", "cat3": "FOOD_CAT3_NM", "cat4": "FOOD_CAT4_NM",
    "base": "SERVING_SIZE", "size": "Z10500", "one": "DISH_ONE_SERVING", "amount": "NUTRI_AMOUNT_SERVING", "kcal": "AMT_NUM1", "protein": "AMT_NUM3", "fat": "AMT_NUM4",
    "carb": "AMT_NUM6", "sugar": "AMT_NUM7", "sodium": "AMT_NUM13", "source": "SUB_REF_NAME", "origin": "FOOD_OR_NM",
    "date": "RESEARCH_YMD", "updated": "UPDATE_DATE",
}  # fmt: skip


def read_key(path: Path) -> tuple[str, str]:
    got = {}
    for ln in path.read_text(encoding="utf-8").splitlines():
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            got[k.strip()] = v.strip().strip("'\"")
    return urllib.parse.unquote(got.get("MFDS_NUTRITION_API_KEY", "")), got.get("MFDS_NUTRITION_API_BASE_URL") or BASE


def page(key: str, base: str, no: int, size: int = PAGE) -> tuple[int, list[dict]]:
    ask = {"serviceKey": key, "pageNo": no, "numOfRows": size, "type": "json", "DB_CLASS_NM": CLASS}
    for wait in (3, 10, 30, None):
        try:
            url = f"{base.rstrip('/')}/getFoodNtrCpntDbInq03?{urllib.parse.urlencode(ask)}"
            with urllib.request.urlopen(url, timeout=60) as r:
                data = json.loads(r.read())
            body = data.get("response", data).get("body") or {}
            items = body.get("items") or []
            items = items.get("item", []) if isinstance(items, dict) else items
            return int(body.get("totalCount") or 0), [items] if isinstance(items, dict) else items
        except OSError, ValueError:
            if wait is None:
                raise
            time.sleep(wait)
    return 0, []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", type=Path, default=ROOT / ".env")
    ap.add_argument("--out", type=Path, default=ROOT / "var/nutrition/dishes_raw.csv")
    a = ap.parse_args()
    key, base = read_key(a.env)
    if not key:
        print(".env 의 MFDS_NUTRITION_API_KEY= 뒤가 비어 있어요.")
        return 1
    try:
        total, items = page(key, base, 1)
        print(f"{CLASS}: 전체 {total}건", flush=True)
        if not items or total > MOST:
            print("조건이 먹지 않아 멈춰요.")
            return 1
        with ThreadPoolExecutor(4) as ex:
            for n, (_, more) in enumerate(ex.map(lambda no: page(key, base, no), range(2, -(-total // PAGE) + 1))):
                items = items + more
                if n % 20 == 0:
                    print(f"  {len(items)}건", flush=True)
    except (OSError, ValueError) as e:  # 오류 문구에 주소(키)가 섞일 수 있어 종류만 쓴다
        print(f"받지 못했어요 ({type(e).__name__} {getattr(e, 'code', '')})")
        return 1
    rows = {}
    for x in items:
        got = {k: " ".join(str(x.get(v) or "").split()) for k, v in COLS.items()}
        if got["group"] != "가공식품":
            rows[got["code"]] = got
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows[c] for c in sorted(rows))
    print(f"모두 {len(rows)}건을 받았어요.")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
