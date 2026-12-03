"""참가격(한국소비자원) 신선식품 가격을 1년치 받아 둔다 (2026-12-03).

시세 조회·고객 '요즘 시세'의 참가격 줄은 받아 둔 조사일만 읽는다 — 처음 한 번 이 스크립트로 1년(격주 26번)을 받고,
그 뒤에는 2주마다 돌리면 새 조사일만 받는다 (이미 받은 조사일·상품은 건너뜀).

    uv run python scripts/backfill_chamga_fresh.py            # 1년
    uv run python scripts/backfill_chamga_fresh.py --surveys 3 # 최근 3번(약 6주)

인증키: .env 의 CHAMGA_SERVICE_KEY (없으면 같은 공공데이터포털 키 KAT_REALTIME_API_KEY·G2B_SERVICE_KEY·NTS_SERVICE_KEY).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--surveys", type=int, default=27, help="최근 조사 몇 번 (격주, 27 = 1년+)")
    args = ap.parse_args()
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    except ImportError:
        pass
    from app.services.public_price import chamga

    gs = chamga.goods()
    fresh = {g["id"]: g for word, _ in chamga.FRESH for g in chamga.fresh_goods(word, gs)}
    # 냉동 갈치·오징어처럼 검색어에 따라 고르는 다른 상품도
    fresh.update({g["id"]: g for g in gs if any(g["name"].startswith(pre) for _, pre in chamga.FRESH)})
    days = chamga.survey_days(args.surveys)
    print(f"신선식품 {len(fresh)}개 × 조사일 {len(days)}번 ({days[-1]}~{days[0]})", flush=True)
    t0, calls = time.time(), 0
    for day in days:
        book = chamga._read(f"prices_{day}.json", 400 * 86400) or {}
        for gid, g in fresh.items():
            if gid in book:
                continue
            try:
                chamga.prices(gid, day)
                calls += 1
            except chamga.ChamgaError as e:
                print(f"  {day} {g['name']}: {e}", flush=True)
        print(f"{day} 끝 · 지금까지 {calls}번 받음 · {time.time() - t0:.0f}초", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
