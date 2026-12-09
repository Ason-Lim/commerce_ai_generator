"""트렌드 글에 '함께 볼 재료' 붙이기 (2026-12-03 사용자: 파라타 글에 기버터·밀가루도 추천).

    uv run python scripts/add_trend_pairing.py 2026-12-02-파라타 기버터 "기버터" --why "…" --n 2
    uv run python scripts/add_trend_pairing.py 2026-12-02-파라타 밀가루 "중력분" --why "…" --n 2
    uv run python scripts/add_trend_pairing.py 2026-12-02-파라타 기버터 --remove

* 본 상품과 같은 쿠팡 검색(wiring.find_products)으로 찾고, 본 상품 표·비교·'100g당 가장 낮음' 계산에서는 뺀다.
* 같은 이름의 묶음이 있으면 바꾼다. '상품 다시 확인'을 누르면 그 재료 검색어로 다시 찾는다.
* 초안·반려 글에만 — 게시된 글은 '내리기' → '다시 초안으로' 뒤에.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None, find_products=None) -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    from app.services.trend_posts import draft, policy
    from app.services.trend_posts.service import TrendPosts

    ap = argparse.ArgumentParser(description="트렌드 글 함께 볼 재료")
    ap.add_argument("post_id")
    ap.add_argument("label", help="묶음 이름 (글에 그대로 나옴) — 예: 기버터")
    ap.add_argument("query", nargs="?", help="쿠팡 검색어 — 예: 기버터")
    ap.add_argument("--why", default="", help="왜 함께 보면 좋은지 한 줄 (가격 숫자·과장 표현 없이)")
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--remove", action="store_true")
    ap.add_argument("--exclude", action="append", default=[], help="상품명에 이 말이 있으면 빼기 (여러 번 가능) — 예: --exclude 곰표")
    a = ap.parse_args(argv)
    svc = TrendPosts()
    post = svc.get(a.post_id)
    keep = [p for p in post.products if p.pairing != a.label]
    if a.remove:
        svc.update(post.id, {"products": [p.model_dump(mode="json") for p in keep]})
        print(f"'{a.label}' 묶음을 뺐어요.")
        return 0
    if not a.query:
        ap.error("쿠팡 검색어를 적어 주세요.")
    why = " ".join(a.why.split())[:160]
    if why and (policy._PRICE_TEXT.search(why) or policy.CLAIM.search(why)):
        print("이유 한 줄에 가격 숫자·'최저가' 같은 표현은 넣지 않아요.")
        return 1
    if find_products is None:
        from app.services.trend_posts import wiring

        find_products = wiring.find_products
    n = max(1, min(a.n, 4))
    found = draft.products_from_result(find_products(a.query), svc.clock(), a.query, limit=12)
    found = [p for p in found if not any(x and x in p.title for x in a.exclude)][:n]
    if not found:
        print(f"'{a.query}' 로 찾은 쿠팡 상품이 없어요.")
        return 1
    new = [p.model_copy(update={"pairing": a.label, "pairing_why": why or None}) for p in found]
    at = next((i for i, p in enumerate(post.products) if p.pairing == a.label), None)   # 바꿔 끼울 때 자리 그대로
    at = len(keep) if at is None else sum(1 for p in post.products[:at] if p.pairing != a.label)
    post = svc.update(post.id, {"products": [p.model_dump(mode="json") for p in keep[:at] + new + keep[at:]]})
    print(f"'{a.label}' {len(new)}개를 붙였어요:")
    from app.services.trend_posts import frame

    for p in new:
        print(f"  - {p.title} · {p.price_krw:,}원" if p.price_krw else f"  - {p.title}")
        g = frame.grams_total(p.title)
        if g and p.price_krw and p.price_krw * 100 / g < 50:       # 100g당 50원 미만 — 쿠폰가·옵션가가 잡혔을 수 있음
            print("    ! 100g당 값이 너무 낮아요 — 판매 페이지 가격을 확인하고, 이상하면 --exclude 로 빼 주세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
