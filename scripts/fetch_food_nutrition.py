"""간식 영양 자료 미리 받기 (식약처 식품영양성분DB · 공공데이터포털 15127578) — 2026-12-17.

    uv run python scripts/fetch_food_nutrition.py              # 간식 이름표 전부 (몇 분, 조회 200번 안팎)
    uv run python scripts/fetch_food_nutrition.py 단백질바 구운란   # 이 이름만 더 받기

한 번 조회에 2~11초가 걸려 대화 중에는 부를 수 없다. 그래서 var/nutrition/snacks.csv 에 받아 두고 대화는 그 파일만 읽는다.
파일이 없으면 대화는 예전처럼 '영양 수치는 확인하지 못했어요'라고 답한다.
공공데이터만 담는다 — 쿠팡 상품 정보는 담지 않는다. 키는 .env 에서 읽고 화면에 쓰지 않는다.
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "var/nutrition/snacks.csv"
BASE = "https://apis.data.go.kr/1471000/FoodNtrCpntDbInfo03"
PAGE = 100
NAMES = (
    "단백질바 프로틴바 프로틴 단백질 에너지바 그릭 무가당 구운란 훈제란 맥반석 반숙란 감동란 구운계란 훈제계란 곤약젤리 곤약 "
    "무염 하루견과 견과 말랭이 고구마츄 쌀과자 선과 설병 떡뻥 사과칩 건조사과 약과 저당 닥터유 더단백 심플잇 랩노쉬 누알로 플로에 슈퍼너츠"
).split()
COLS = {
    "code": "FOOD_CD",
    "name": "FOOD_NM_KR",
    "maker": "MAKER_NM",
    "kind": "FOOD_REF_NM",
    "base": "SERVING_SIZE",
    "size": "Z10500",
    "kcal": "AMT_NUM1",
    "protein": "AMT_NUM3",
    "fat": "AMT_NUM4",
    "carb": "AMT_NUM6",
    "sugar": "AMT_NUM7",
    "sodium": "AMT_NUM13",
    "date": "RESEARCH_YMD",
    # 2026-12-18: 품목제조보고번호 — 원재료(식품안전나라 C002)와 같은 제품으로 잇는 열쇠 (이름이 아니라 번호로)
    "report": "ITEM_REPORT_NO",
}


def page(key: str, base: str, name: str, no: int) -> tuple[int, list[dict]]:
    query = urllib.parse.urlencode(
        {"serviceKey": key, "pageNo": no, "numOfRows": PAGE, "type": "json", "FOOD_NM_KR": name}
    )
    for wait in (3, 10, None):  # 느리거나 끊기는 일이 있어 두 번까지 더 묻는다
        try:
            with urllib.request.urlopen(f"{base.rstrip('/')}/getFoodNtrCpntDbInq03?{query}", timeout=60) as r:
                data = json.loads(r.read())
            body = data.get("response", data).get("body") or {}
            items = body.get("items") or []
            items = items.get("item", []) if isinstance(items, dict) else items
            return int(body.get("totalCount") or 0), [items] if isinstance(items, dict) else items
        except (OSError, ValueError):
            if wait is None:
                raise
            time.sleep(wait)
    return 0, []


def row(item: dict) -> dict | None:
    """상용 가공식품만, 100g·100mL 기준이고 단백질·당류 값이 있는 것만."""
    if item.get("DB_GRP_NM") != "가공식품" or item.get("DB_CLASS_NM") != "상용제품":
        return None
    got = {k: " ".join(str(item.get(v) or "").split()) for k, v in COLS.items()}
    return got if got["base"].lower() in ("100g", "100ml") and (got["protein"] or got["sugar"]) else None


def line_names() -> list[str]:
    """2026-12-18: 제품 라인 표(data/product_lines.yaml)의 이름도 받는다 — '비요뜨'처럼 간식 이름표에 없는 제품."""
    import re

    path = ROOT / "data/product_lines.yaml"
    if not path.exists():
        return []
    return [m.group(1) for m in re.finditer(r"^([^#\s][^:]*):\s*$", path.read_text(encoding="utf-8"), re.M)]


def env_values() -> dict:
    try:
        from dotenv import dotenv_values

        return dict(dotenv_values(ROOT / ".env"))
    except ImportError:  # 가상환경 밖에서 돌릴 때 — KEY=값 줄만 읽는다
        out = {}
        for ln in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k, v = ln.split("=", 1)
                out[k.strip()] = v.strip().strip("'\"")
        return out


def main() -> int:
    env = env_values()
    key = urllib.parse.unquote((env.get("MFDS_NUTRITION_API_KEY") or "").strip())
    if not key:
        print(".env 의 MFDS_NUTRITION_API_KEY= 뒤가 비어 있어요.")
        return 1
    base = (env.get("MFDS_NUTRITION_API_BASE_URL") or BASE).strip()
    names = sys.argv[1:] or list(dict.fromkeys(list(NAMES) + line_names()))
    rows: dict[str, dict] = {}
    if OUT.exists():  # 일부만 다시 받아도 나머지는 남긴다
        with OUT.open(encoding="utf-8") as f:
            rows = {r["code"]: r for r in csv.DictReader(f)}
    failed = []
    for name in names:
        try:
            total, items = page(key, base, name, 1)
            with ThreadPoolExecutor(4) as ex:
                for _, more in ex.map(lambda no: page(key, base, name, no), range(2, (total + PAGE - 1) // PAGE + 1)):
                    items = items + more
        except (OSError, ValueError) as e:
            failed.append(name)
            print(f"{name}: 받지 못했어요 ({type(e).__name__})", flush=True)
            continue
        got = [r for r in map(row, items) if r]
        rows.update((r["code"], r) for r in got)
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
