"""자주 찾는 상품의 원재료 후보를 모은다 (2026-12-30 사용자 결정, app/services/commerce/ingredient_saved.py).

    uv run python -m scripts.collect_ingredients names                      # 대화에 자주 나온 상품 이름 (무료, 손님 문장은 읽지 않음)
    uv run python -m scripts.collect_ingredients look names.txt --max 150   # 한 줄에 이름 하나 → 후보 JSONL (유료, 한 번에 약 30원)

look 은 이름마다 두 번까지 찾고 --max 번에서 멈춘다. 결과는 사람이 페이지와 대조한 뒤 facts.yaml 에 옮긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from app.services.commerce import ingredient_search as web


def names(limit: int) -> None:
    """대화 상태에 남은 상품 카드의 이름을 대화 수로 센다. 카드 말고 다른 칸은 읽지 않는다."""
    from sqlalchemy import create_engine, text

    from app.core.config import resolve_database_url

    count: Counter[str] = Counter()
    with create_engine(resolve_database_url()).connect() as conn:
        for (state,) in conn.execution_options(stream_results=True).execute(
            text("SELECT state_json FROM recipe_chat_session")
        ):
            doc = json.loads(state) if isinstance(state, str) else state
            cards = [c for s in doc.get("seen") or [] for c in (s.get("cards") or [])[:5]]
            count.update({n for c in cards if (n := web.clean(c.get("title")))})
    for name, n in count.most_common(limit):
        print(f"{n}\t{name}")


def one(name: str, tries: int) -> dict:
    seen: list[str] = []
    for i in range(tries):
        try:
            urls = [u for u in web._urls(web.ask(name if i == 0 else f"{name} 원재료명 및 함량")) if u not in seen][:12]
        except Exception as e:  # noqa: BLE001
            return {"name": name, "asked": i + 1, "error": type(e).__name__}
        seen += urls
        if got := web.from_pages(urls, name):
            return {"name": name, "asked": i + 1, **got}
    return {"name": name, "asked": tries, "seen": seen}


def look(path: str, most: int) -> None:
    with open(path, encoding="utf-8") as f:
        todo = list(dict.fromkeys(x for line in f if (x := web.clean(line))))
    left = most
    with ThreadPoolExecutor(3) as pool:
        while todo and left > 0:
            now, todo = todo[:3], todo[3:]
            tries = 2 if left >= 2 * len(now) else 1
            for got in pool.map(lambda n: one(n, tries), now[:left]):
                left -= got["asked"]
                print(json.dumps(got, ensure_ascii=False), flush=True)
    print(f"검색 {most - left}번, 남은 이름 {len(todo)}개", file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="상품 원재료 후보 모으기")
    sub = ap.add_subparsers(dest="what", required=True)
    a = sub.add_parser("names")
    a.add_argument("--limit", type=int, default=400)
    b = sub.add_parser("look")
    b.add_argument("path")
    b.add_argument("--max", type=int, default=150)
    got = ap.parse_args(argv)
    if got.what == "names":
        names(got.limit)
    elif not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY 가 없습니다", file=sys.stderr)
        return 1
    else:
        look(got.path, got.max)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
