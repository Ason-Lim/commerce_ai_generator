"""판매자 찾기용 표 만들기 — 관리자 'B2B 입찰 > 판매자 찾기' 화면이 쓰는 작은 표 (2026-12-24).

    uv run python scripts/build_b2b_seller_index.py                        # 공급사 근거 DB + var/nutrition/ingredients.csv
    uv run python scripts/build_b2b_seller_index.py --products C006.csv.gz  # 누리집에서 받은 품목제조보고 파일도 함께 (여러 번 가능)

읽기만 하고, 결과는 data/b2b_evidence/seller_index.sqlite3 한 파일이다 (git 제외). 명부나 품목 자료를 새로 받으면 다시 돌린다.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import sqlite3
import sys
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.admin.b2b import seller_index  # noqa: E402
from app.services import b2b_evidence  # noqa: E402

PRODUCTS = ROOT / "var/nutrition/ingredients.csv"


def rows(path: Path) -> Iterator[dict]:
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--products", type=Path, action="append", default=[])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    files = [p for p in (PRODUCTS, *a.products) if p.exists()]
    missing = [p for p in a.products if not p.exists()]
    if missing:
        print(f"파일이 없어요: {', '.join(map(str, missing))}")
        return 1
    if not files:
        print("품목제조보고 자료가 없어요. 제품명으로는 찾지 못하고 지역·업종으로만 찾게 돼요.")
    try:
        sellers = b2b_evidence.supplier_candidates("전체", include_unknown=True)
        got = seller_index.build(
            sellers,
            (r for p in files for r in rows(p)),
            a.out,
            built_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )
    except (ValueError, OSError, sqlite3.Error) as e:
        why = "공급사 근거 DB 가 없어요" if str(e) == "B2B_DB_NOT_INSTALLED" else str(e)
        print(f"만들지 못했어요 ({why}). 앞서 만든 표가 있으면 그대로 둬요.")
        return 1
    print(
        f"업체 {got['sellers']:,}곳 · 제품 {got['products']:,}개 · 제조사 {got['makers']:,}곳 중 "
        f"{got['makers_linked']:,}곳이 명부 이름과 이어져요."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
