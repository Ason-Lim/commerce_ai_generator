"""많이 묻는 재료의 메뉴 추천을 미리 만들어 저장한다 (2026-12-29). 손님은 저장된 목록을 바로 받는다.

처음 묻는 재료는 AI 가 요리를 고르고 네이버 블로그로 확인하느라 몇 초가 걸린다. 서비스와 같은 길(menu_check.ideas)로
미리 만들어 둔다. 이미 저장된 재료는 부르지 않는다 (30일). 재료 이름만 보내고 손님 문장은 쓰지 않는다.
재료: 아래 고정 목록 + 네이버 식품 순위의 신선 원물 (warm_food_knowledge.py 와 같은 분류).

  uv run python -m scripts.warm_menu_ideas            # 저장 안 된 것만
  uv run python -m scripts.warm_menu_ideas --top 0    # 고정 목록만
매주 일요일 새벽 scripts/run_warm_food_knowledge.sh 가 함께 부른다.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FOODS = (
    "고구마 감자 두부 무 배추 양배추 애호박 단호박 호박 가지 시금치 콩나물 버섯 토마토 봄동 매생이 전복 오징어 굴 고등어 꽃게 새우 "
    "바지락 닭가슴살 닭고기 삼겹살 소고기 돼지고기 달걀 계란 사과 딸기 귤 호두 밤 고추 토란 연근 도라지 콩 명태 미나리 오이 당근 양파 "
    "대파 부추 깻잎 상추 브로콜리 우엉 더덕 냉이 달래 쑥 미역 꼬막 홍합 낙지 문어 주꾸미 갈치 대구 연어 참치 오리고기 떡 어묵 김치 배"
).split()


def foods(top: int) -> list[str]:
    from app.services.nlu.llm_client import LLMClient
    from scripts import warm_food_knowledge as wf

    out = list(FOODS)
    if top > 0:
        _name, words = wf.latest_ranking()
        if words:
            ai = LLMClient(
                wf.CLASSIFY_PROMPT,
                provider="deepseek",
                cache=wf.CLASSIFY_TASK,
                cache_days=30,
                timeout=60.0,
                thinking=False,
            )
            picked = wf.ranked_foods(words[:500], lambda t: ai.chat_json(t, temperature=0), top)
            out += [f.replace(" ", "") for _kw, f, kind in picked if kind == "fresh"]
    return list(dict.fromkeys(out))


def warm(recipe, names: list[str]) -> dict:
    from app.services.recipe_chat import menu_check, menu_plan

    done = {"made": 0, "kept": 0, "few": 0}
    for name in names:
        core = menu_plan.core_of(name)
        if recipe.menu_store.get(core) is not None:
            done["kept"] += 1
            continue
        t = time.time()
        rows = menu_check.ideas(
            recipe.menu_ideas, core, menu_plan._key(core), recipe.menu_count, None, store=recipe.menu_store
        )
        ok = len(recipe.menu_store.get(core) or []) >= 2
        done["made" if ok else "few"] += 1
        print(
            f"  {core} {time.time() - t:.1f}초 · {', '.join(d['dish'] for d in rows) if ok else '권할 메뉴가 모자람'}",
            flush=True,
        )
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=60, help="순위에서 더할 식품 수 (0 이면 고정 목록만)")
    a = ap.parse_args()
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app.api.chat_routes import build_default_service
    from scripts.verify_trend_examples import _bind

    _bind()
    recipe = build_default_service().recipe
    if getattr(recipe, "menu_ideas", None) is None or getattr(recipe, "menu_count", None) is None:
        print("AI 나 네이버 검색 설정이 없어 만들지 않았어요")
        return 1
    got = warm(recipe, foods(a.top))
    print(f"새로 저장 {got['made']} · 이미 있음 {got['kept']} · 메뉴 모자람 {got['few']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
