"""원인을 아직 모르는 급상승 키워드 목록 (2026-12-03 사용자: '원인을 모르는 것은 같이 찾아 보아요').

가장 최근 급상승 리포트(var/trends/surge_*.json)에서 data/keyword_events.csv 에 확인된 출처가 없는 키워드를
배수 큰 순으로 보여 준다. 이 목록을 Claude 에게 보내면 보도·SNS·방송을 찾아보고, 출처가 확인된 것만 CSV 에 적는다.

    uv run python scripts/list_unexplained_surges.py            # 최신 리포트
    uv run python scripts/list_unexplained_surges.py --all      # 출처가 있는 키워드도 함께 (표시만 다름)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def latest(surge_dir: Path) -> tuple[Path, dict] | None:
    for p in sorted(surge_dir.glob("surge_????-??-??.json"), reverse=True):
        try:
            return p, json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return None


def rows(report: dict, csv_path: Path | None = None) -> list[dict]:
    from app.services.trend_posts import keyword_events

    out = []
    for it in report.get("items") or []:
        kw = it.get("keyword")
        if not kw:
            continue
        out.append({"keyword": kw, "status": it.get("status"), "ratio": it.get("ratio_recent"),
                    "onset": it.get("onset"), "sources": len(keyword_events.for_keyword(kw, csv_path))})
    out.sort(key=lambda r: (r["sources"] > 0, -(r["ratio"] or 0)))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="원인을 아직 모르는 급상승 키워드")
    ap.add_argument("--all", action="store_true", help="출처가 있는 키워드도 보여 주기")
    args = ap.parse_args(argv)
    got = latest(Path(os.environ.get("TREND_SURGE_DIR") or ROOT / "var" / "trends"))
    if not got:
        print("급상승 리포트가 없어요.")
        return 1
    path, report = got
    rs = rows(report)
    todo = [r for r in rs if not r["sources"]]
    print(f"{path.name} (데이터랩 {report.get('data_until') or '?'}까지) · 원인 모름 {len(todo)}개 / {len(rs)}개")
    for r in (rs if args.all else todo):
        mark = f"출처 {r['sources']}" if r["sources"] else "원인 모름"
        ratio = f"{r['ratio']:.1f}배" if r["ratio"] else "새로 등장"
        print(f"  - {r['keyword']}  {ratio}  ({mark}{', 시작 ' + r['onset'] if r['onset'] else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
