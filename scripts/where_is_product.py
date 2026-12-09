"""쿠팡 상품 하나가 우리 추천에서 몇 위인지 (읽기 전용, 2026-12-04).

    uv run python scripts/where_is_product.py 9332766509 "대방어 회" "대방어 필렛" "방어회" "겨울 제철 회"

검색어마다 ① 쿠팡 파트너스 검색 원본 상위 10개에서의 순위, ② 우리 추천(natural_language_recommendations — 채팅이
쓰는 그 경로) 최종 순위·점수를 보여 준다. 쿠팡 검색은 검색어당 1번 (1분 한도 coupang_rate 를 따름).
파트너스 검색 응답에는 판매자(업체) 이름이 오지 않는다 — 상품번호로만 대조한다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _has(obj, pid: str) -> bool:
    return pid in json.dumps(obj, ensure_ascii=False, default=str)


def main(pid: str, queries: list[str]) -> None:
    from app.services.coupang_api import is_coupang_available, search_coupang_products
    from app.services.chat.service import default_shopping

    print(f"쿠팡 API 켜짐: {is_coupang_available()}")
    for q in queries:
        print(f"\n■ {q}")
        try:
            raw = search_coupang_products(q, limit=10) or []
        except Exception as exc:  # noqa: BLE001
            raw = []
            print(f"  쿠팡 검색 오류: {type(exc).__name__}")
        hit = [i for i, it in enumerate(raw, 1) if _has(it, pid)]
        print(f"  ① 쿠팡 검색 원본 {len(raw)}개 중: {hit[0] if hit else '없음'}위")
        for i, it in enumerate(raw[:10], 1):
            mark = " ◀" if i in hit else ""
            print(f"     {i:>2}. {it.get('product_id')} {int(it.get('price') or 0):>8,}원 {str(it.get('name'))[:46]}{mark}")
        try:
            res = default_shopping(q, "balanced", None) or {}
        except Exception as exc:  # noqa: BLE001
            print(f"  ② 추천 오류: {type(exc).__name__}: {exc}")
            continue
        items = res.get("items") or res.get("recommendations") or []
        print(f"  ② 우리 추천 {len(items)}개 (경로: {res.get('recommendation_path')})")
        for i, it in enumerate(items, 1):
            if _has(it, pid):
                keys = {k: it.get(k) for k in ("rank", "score", "final_score", "price", "platform", "seller_name") if k in it}
                print(f"     → {i}위 {keys} {str(it.get('name') or it.get('product_name'))[:50]}")
                break
        else:
            print("     → 우리 추천 목록에 없음")
        for i, it in enumerate(items[:5], 1):
            print(f"     {i}. {it.get('platform') or it.get('source')} {str(it.get('name') or it.get('product_name'))[:46]}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
