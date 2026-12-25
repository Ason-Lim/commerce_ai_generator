"""처음 만드는 레시피의 시간을 단계별로 재고, 작성 AI(Claude)의 생각 정도를 바꿔 견준다 (2026-12-25).

DB 를 쓰지 않고 저장한 AI 답도 쓰지 않는다(매번 새로 부른다). 요리 이름은 시험용이라 손님 문장은 나가지 않는다.
실행: uv run python scripts/measure_recipe_speed.py --env /경로/.env --out /tmp/recipe_speed.json --efforts "high,medium,low,off"
  결과에 단계별 초, 다시 쓴 횟수, 규칙 검사에서 걸린 점, 다른 AI 의 의견, 만든 레시피 글이 담긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DISHES = ["까르보나라", "해산물 까르보나라", "감바스", "닭볶음탕", "김치볶음밥", "소고기 미역국", "라자냐", "티라미수"]
MORE = ["잡채", "마파두부", "제육볶음", "팬케이크"]


THREAD = threading.local()


def watch_checks() -> None:
    """규칙 검사가 초안을 떨어뜨린 까닭을 요리마다 모은다."""
    from app.services.recipe_chat import ai_recipe

    real = ai_recipe.validate

    def validate(*a, **k):
        record, problems = real(*a, **k)
        if problems:
            THREAD.why.append(problems)
        return record, problems

    ai_recipe.validate = validate


def one(dish: str, effort: str, env: dict) -> dict:
    from app.services.recipe_chat import ai_recipe

    made = ai_recipe.from_env({**env, "RECIPE_AI_EFFORT": effort})
    spent: list[tuple[str, float]] = []

    def timed(name, fn):
        def call(text):
            t0 = time.monotonic()
            try:
                return fn(text)
            finally:
                spent.append((name, round(time.monotonic() - t0, 1)))

        return call

    made.identifier = timed("확인", made.identifier)
    made.generator = timed("작성", made.generator)
    if made.reviewer:
        made.reviewer = timed("검토", made.reviewer)
    why: list[list[str]] = []
    THREAD.why = why
    t0 = time.monotonic()
    known = made.identify(dish)
    record, problems = made.create(dish, what=known.get("what"), basis=known.get("basis"))
    row = {
        "dish": dish,
        "effort": effort,
        "model": made.model,
        "total": round(time.monotonic() - t0, 1),
        "steps": spent,
        "rejected": why,
    }
    if record is None:
        return {**row, "failed": problems}
    gen = record["generated"]
    return {
        **row,
        "attempts": gen["attempts"],
        "review": gen.get("review"),
        "servings": gen.get("servings"),
        "ingredients": [f"{i['name']} {i['amount']}" for i in record["ingredients"]],
        "text": [s["text"] for s in record["steps"]],
        "tips": record.get("tips"),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--env", default=".env")
    p.add_argument("--out", required=True)
    p.add_argument("--efforts", default="high,medium,low,off")
    p.add_argument("--dishes", default=",".join(DISHES + MORE))
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()

    from dotenv import dotenv_values

    # 저장한 답·비용 기록이 운영 자료와 섞이지 않게 임시 폴더로
    os.environ["AI_CACHE"] = "off"
    os.environ["AI_CACHE_DB"] = str(Path(tempfile.mkdtemp()) / "ai.sqlite3")
    watch_checks()
    env = {k: v for k, v in dotenv_values(a.env).items() if v}
    jobs = [(d.strip(), e.strip()) for e in a.efforts.split(",") for d in a.dishes.split(",")]
    with ThreadPoolExecutor(a.workers) as pool:
        rows = list(pool.map(lambda j: one(*j, env), jobs))
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in dict.fromkeys(j[1] for j in jobs):
        mine = [r for r in rows if r["effort"] == e]
        write = [s for r in mine for n, s in r["steps"] if n == "작성"]
        print(
            f"{e:7} 전체 중앙 {statistics.median(r['total'] for r in mine):5.1f}초 (최대 {max(r['total'] for r in mine)})"
            f" · 작성 한 번 {statistics.median(write):5.1f}초 · 규칙에서 떨어짐 {sum(len(r['rejected']) for r in mine)} · 다시 씀 {sum(r.get('attempts', 2) > 1 for r in mine)}/{len(mine)}"
            f" · 의견 남음 {sum((r.get('review') or {}).get('status') == 'notes' for r in mine)} · 실패 {sum('failed' in r for r in mine)}"
        )


if __name__ == "__main__":
    main()
