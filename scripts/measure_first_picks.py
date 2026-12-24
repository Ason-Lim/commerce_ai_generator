"""첫 추천 재기 — 식품 이름을 말했을 때 무엇이 1번으로 나오는지 (2026-12-24, '복숭아 추천해줘'에 병조림).

    uv run python scripts/measure_first_picks.py --cache /tmp/picks_cache.json --out /tmp/picks_before.json

쿠팡에서 받은 상품을 --cache 에 두고 다시 쓴다. 그래서 규칙을 고친 뒤 같은 파일로 다시 재면 같은 상품으로 전후를 견줄 수 있다.
순위를 쌓아 두는 도구가 아니다: 받은 상품은 이름 순으로 섞어 두고, 다 잰 뒤에는 파일을 지운다. 저장소에 넣지 않는다.
한 문장마다 쉬어 가며(--pause) 쿠팡 검색 한도(1분 50번)를 운영 서버와 나눠 쓴다.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FOODS = (
    "복숭아|딸기|사과|망고|블루베리|파인애플|체리|고구마|감자|옥수수|토마토|마늘|양파|버섯|배추|브로콜리|무|단호박|"
    "냉장 삼겹살|삼겹살|목살|항정살|한우 등심|한우 안심|닭가슴살|닭다리살|소갈비|새우|오징어|고등어|연어|전복|굴|"
    "계란|두부|쌀|우유|밤|아몬드|밀키트"
).split("|")
SAYS = [f"{x} 추천해줘" for x in FOODS] + ["한과 3만 원 이하", "사과 2만 원 이하", "유기농 토마토 추천해줘", "냉동 새우 추천해줘"]


class Kept:
    """받은 상품을 파일에 두는 쇼핑 — 같은 검색어는 다시 부르지 않는다."""

    def __init__(self, shopping, path: Path):
        self.shopping, self.path, self.calls = shopping, path, 0
        self.data = json.loads(path.read_text()) if path.exists() else {}

    def __call__(self, q, priority=None, session_id=None):
        if q not in self.data:
            self.calls += 1
            got = self.shopping(q, priority, session_id) or {}
            items = sorted(got.get("items") or [], key=lambda it: str(it.get("product_name") or it.get("title") or ""))
            self.data[q] = {"items": items, "recommendation_path": got.get("recommendation_path")}
            self.path.write_text(json.dumps(self.data, ensure_ascii=False, default=str))
        return self.data[q]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--pause", type=float, default=12.0)
    ap.add_argument("--says", type=Path, help="한 줄에 한 문장")
    a = ap.parse_args()
    from app.domain.commerce.requests import SearchRequest
    from app.mcp_adapter.server import _service
    from app.services.commerce.search import collect

    svc = _service()
    shop = Kept(svc.shopping, a.cache)
    out = []
    for say in a.says.read_text().split("\n") if a.says else SAYS:
        if not say.strip():
            continue
        n = shop.calls
        got = collect(SearchRequest(text=say, limit=10), shopping=shop, keyword_extractor=svc.keyword_extractor,
                      annotate_prices=False)  # fmt: skip
        picked = got["picked"] or {"picks": [], "others": []}

        def rows(cards):
            return [{"title": c["title"], "price": c.get("price")} for c in cards]

        out.append({"say": say, "query": got["query"], "error": bool(got["error"]), "picks": rows(picked["picks"]),
                    "others": rows(picked["others"]), "frozen": rows(got["frozen_list"]), "more": rows(got["more_list"]),
                    "note": got["search_note"]})  # fmt: skip
        first = out[-1]["picks"][0]["title"] if out[-1]["picks"] else "(없음)"
        print(f"{say} → {first}", flush=True)
        if shop.calls > n:
            time.sleep(a.pause)
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"쿠팡 호출 {shop.calls}번")


if __name__ == "__main__":
    main()
