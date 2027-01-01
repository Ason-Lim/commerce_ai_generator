"""음식별 열량 표 만들기 — 2027-01-01.

    uv run python scripts/build_calorie_facts.py            # var/nutrition/dishes_raw.csv → data/food_reports/calorie/facts.yaml

사람이 고른 목록(data/food_reports/calorie/foods.txt)에 식약처 자료의 값을 그대로 붙인다. 계산은 '100g당 열량 × 자료에 적힌 중량'뿐이다.
목록의 이름과 중량이 자료에 꼭 하나로 맞지 않으면 멈춘다. 같은 이름의 다른 자료와 크게 다른 값은 이름을 적어 사람이 보게 한다.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path
from statistics import median

import yaml

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "data/food_reports/calorie"
SOURCE = {
    "식약처": {
        "title": "식품의약품안전처 식품영양성분DB (공공데이터포털 15127578, 이용허락범위 제한 없음)",
        "url": "https://www.data.go.kr/data/15127578/openapi.do",
        "read": "2027-01-01",
    },
    "저열량 기준": {
        "title": "식품안전나라 영양표시 안내: 열량 '저' 표시는 100g당 40kcal 미만 또는 100mL당 20kcal 미만",
        "url": "https://foodsafetykorea.go.kr/upload/20180629/nutrition/content/3_2_FAQ.pdf",
        "read": "2027-01-01",
    },
}


def num(v: str | None) -> float | None:
    m = re.match(r"[\d,.]+", v or "")
    return float(m.group().replace(",", "")) if m else None


def lines() -> list[list[str]]:
    text = (HERE / "foods.txt").read_text(encoding="utf-8")
    return [[x.strip() for x in ln.split("|", 6)] for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]


def find(rows: list[dict], want: str) -> dict:
    """'이름@중량' 또는 '이름@중량:100g당 열량'(같은 이름·중량의 자료가 둘일 때)."""
    name, _, size = want.partition(">")[0].partition("@")
    size, _, kcal = size.partition(":")
    hit = [r for r in rows if r["name"] == name and (r["group"] == "음식") == bool(size) and r["base"] == "100g"]
    hit = [r for r in hit if not size or num(r["size"]) == float(size)]
    hit = [r for r in hit if not kcal or num(r["kcal"]) == float(kcal)]
    return hit[0] if len(hit) == 1 else {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, default=ROOT / "var/nutrition/dishes_raw.csv")
    a = ap.parse_args()
    with a.raw.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if num(r["kcal"]) is not None]
    items, bad = {}, []
    for name, want, form, meals, traits, has, say in lines():
        r = find(rows, want)
        if not r or name in items:
            bad.append(name if r else f"{name} ← {want}")
            continue
        gram = float(want.partition(">")[2] or num(r["size"])) if "@" in want else None
        per = num(r["kcal"])
        item = {"form": form, "per100": per, "protein100": num(r["protein"]), "sodium100": num(r["sodium"])}
        if gram:
            item |= {"g": round(gram), "kcal": round(per * gram / 100)}
            if ">" in want:
                item["bowl"] = True  # 자료의 중량이 아니라 한 그릇·한 공기로 셈한 것
            same = [num(x["kcal"]) for x in rows if x["name"] == r["name"] and x["group"] == "음식"]
            if not 0.6 <= per / median(same) <= 1.7:  # 대화에서 '자료마다 차이가 크다'고 밝힌다
                item |= {"range100": [min(same), max(same)], "low": per < median(same)}
                print(f"차이가 큰 것: {name} {per:g} / 같은 이름 가운데값 {median(same):g} ({len(same)}건)")
        item |= {
            "meals": meals.split(),
            "traits": traits.split(),
            "has": has.split(),
            "code": r["code"],
            "date": r["date"],
        }
        own = re.escape(name).replace("\\ ", r"\s*")
        item["say"] = "|".join(dict.fromkeys([own, *([say] if say else [])]))
        items[name] = item
    if bad:
        print("자료와 하나로 맞지 않는 이름:", *bad, sep="\n  ")
        return 1
    head = "# scripts/build_calorie_facts.py 가 만든 파일 — 손으로 고치지 말고 foods.txt 를 고친 뒤 다시 만든다.\n"
    body = yaml.safe_dump(
        {"items": items, "sources": SOURCE}, allow_unicode=True, sort_keys=False, width=200, default_flow_style=None
    )
    (HERE / "facts.yaml").write_text(head + body, encoding="utf-8")
    print(f"{len(items)}가지를 적었어요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
