"""권하는 메뉴·살 재료·상품 이름이 얼마나 맞는지 여러 식품으로 잰다 (2026-12-28). 손님 대화·통계에는 남지 않는다.

맥에서: uv run python -m scripts.measure_menu_names --out /tmp/menu_names.json [--old 2f440ac] [--shop]
- 메뉴: 재료마다 AI 가 낸 요리를 네이버 블로그 글 수로 센다. --old 를 주면 그 커밋의 지시문으로 낸 요리도 함께 센다.
- 살 재료: 저장된 AI 레시피 가운데 '전복 + 전복 내장'처럼 한 재료를 두 번 사라고 한 것 (읽기만 한다).
- 상품 이름(--shop, 쿠팡 검색 한 번씩): '재료 + 요리'로 찾은 상품 가운데 그 재료가 이름에 없는데 맞는 상품으로 본 것.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FOODS = (
    "고구마 감자 두부 무 배추 양배추 애호박 단호박 가지 시금치 콩나물 버섯 토마토 봄동 매생이 전복 오징어 굴 고등어 꽃게 새우 "
    "바지락 닭가슴살 삼겹살 소고기 달걀 사과 딸기 호두 밤"
).split()
DISHES = (
    "고구마 된장국|전복죽|소고기 미역국|감자전|호박죽|굴국밥|새우볶음밥|시래기 된장국|닭가슴살 샐러드|바지락 칼국수|오징어 볶음밥|고구마 맛탕"
).split("|")


def menus(service, old: str | None) -> list[dict]:
    from app.services.nlu.llm_client import LLMClient
    from app.services.recipe_chat import menu_check, menu_plan

    recipe, count = service.recipe, service.recipe.menu_count
    before = None
    if old:
        src = subprocess.run(
            ["git", "show", f"{old}:app/services/recipe_chat/menu_plan.py"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        prompt = re.search(r'MENU_PROMPT = """(.*?)"""', src, re.S)[1]
        before = LLMClient(
            prompt, provider="deepseek", timeout=40.0, cache="menu_plan", cache_days=90, task="menu_plan"
        )
    out = []
    for food in FOODS:
        key, row = menu_plan._key(food), {"food": food}
        if before:
            raw = before.chat_json(
                json.dumps({"재료": food, "끼니": "한 끼", "인분": 2}, ensure_ascii=False), temperature=0.2
            )
            got = menu_plan.validate(raw, food)
            row["old"] = list(zip([d["dish"] for d in got], menu_check.count_all(got, food, key, count)))
        raw = recipe.menu_ideas(json.dumps({"재료": food}, ensure_ascii=False))
        every = [{"dish": re.sub(r"\s", "", str(d.get("dish") or ""))} for d in raw.get("dishes") or []]
        row["ideas"] = list(zip([d["dish"] for d in every], menu_check.count_all(every, food, key, count)))
        row["new"] = [d["dish"] for d in menu_check.varied(menu_check.ideas(recipe.menu_ideas, food, key, count), 3)]
        out.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return out


def parts(service) -> dict:
    from app.services.recipe_chat import whole_food

    with service.db.read() as conn:
        rows = conn.execute(service.db.sql("SELECT * FROM recipe_easy_view"), {}).mappings().all()
    seen, hit = 0, []
    for r in rows:
        for v in dict(r).values():
            if isinstance(v, str) and v.startswith("{"):
                try:
                    v = json.loads(v)
                except ValueError:
                    continue
            if not (isinstance(v, dict) and isinstance(v.get("ingredients"), list) and v.get("steps")):
                continue
            seen += 1
            names = [i.get("name") or "" for i in v["ingredients"] if isinstance(i, dict)]
            left = [i.get("name") for i in whole_food.merge(v)["ingredients"]]
            if len(left) < len(names):
                hit.append({"dish": v.get("name"), "merged": [n for n in names if n not in left]})
    return {"recipes": seen, "with_part": hit}


def shop(service) -> list[dict]:
    from app.services.chat.service import relevant
    from app.services.commerce import main_food

    out = []
    for q in DISHES:
        titles = [
            str(i.get("product_name") or i.get("title") or "")
            for i in (service.shopping(q, "ranking", None) or {}).get("items") or []
        ]
        ok = [t for t in titles if relevant(t, [q])]
        keep = [c["title"] for c in main_food.only(q, [{"title": t} for t in ok])[0]]
        row = {
            "query": q,
            "received": len(titles),
            "before": len(ok),
            "after": len(keep),
            "dropped": [t for t in ok if t not in keep],
        }
        out.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--old")
    ap.add_argument("--shop", action="store_true")
    a = ap.parse_args()
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app.api.chat_routes import build_default_service
    from app.services.chat import turn_metrics

    service = build_default_service()
    if service.recipe.menu_count is None:
        print("네이버 검색 설정이 없어 글 수를 셀 수 없어요", file=sys.stderr)
        return 1
    token = turn_metrics.INTERNAL.set(True)
    try:
        got = {"menus": menus(service, a.old), "parts": parts(service), "shop": shop(service) if a.shop else None}
    finally:
        turn_metrics.INTERNAL.reset(token)
    Path(a.out).write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(got["parts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
