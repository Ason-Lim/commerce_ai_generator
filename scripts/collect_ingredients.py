"""자주 찾는 상품의 원재료 후보를 모은다 (2026-12-30 사용자 결정, app/services/commerce/ingredient_saved.py).

    uv run python -m scripts.collect_ingredients names.txt --out found.jsonl --max 150   # 유료, 한 번에 약 30원

names.txt 는 한 줄에 상표와 상품 이름 하나. 쿠팡 상품명을 옮겨 오지 않고 널리 팔리는 가공식품을 사람이 적는다
(쿠팡 상품명은 24시간 뒤 지우는 규칙이라 대화 기록에서 셀 수 없다). 이미 out 에 있는 이름은 건너뛰므로 끊겨도 이어서 돌린다.
이름마다 두 번까지 찾고 --max 번에서 멈춘다. 결과는 사람이 페이지와 대조한 뒤 facts.yaml 에 옮긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from app.services.commerce import ingredient_search as web


def one(name: str, tries: int = 2) -> dict:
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


def look(path: str, out: str, most: int) -> None:
    done = set()
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            done = {json.loads(line)["name"] for line in f if line.strip()}
    with open(path, encoding="utf-8") as f:
        todo = [x for x in dict.fromkeys(web.clean(line) for line in f) if x and x not in done]
    left = most
    with ThreadPoolExecutor(3) as pool, open(out, "a", encoding="utf-8") as f:
        while todo and left >= 2 * len(todo[:3]):
            now, todo = todo[:3], todo[3:]
            for got in pool.map(one, now):
                left -= got["asked"]
                if not got.get("error"):
                    f.write(json.dumps(got, ensure_ascii=False) + "\n")
                    f.flush()
                print(got.get("product") or got.get("error") or "못 찾음", "|", got["name"], flush=True)
    print(f"검색 {most - left}번, 남은 이름 {len(todo)}개", file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="상품 원재료 후보 모으기")
    ap.add_argument("path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max", type=int, default=150)
    a = ap.parse_args(argv)
    if not (os.getenv("OPENAI_API_KEY") or "").strip():
        print("OPENAI_API_KEY 가 없습니다", file=sys.stderr)
        return 1
    look(a.path, a.out, a.max)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
