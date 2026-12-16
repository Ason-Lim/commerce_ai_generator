"""요리 준비 목록 3단계 — 이전 중인 요리(생딸기 인절미·김장)의 두 경로 비교 요약.

    uv run python scripts/plan_shadow_report.py [--days 14]

옛 경로를 끄는 기준(사용자 결정 전 제안): 요리마다 비교 30줄 이상, 조건 불일치 0줄.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.chat import plan_shadow  # noqa: E402

MIN_ROWS = 30


def summarize(rows: list[dict]) -> dict:
    out: dict = {}
    for r in rows:
        d = out.setdefault(r["dish"], {"rows": 0, "same": 0, "diff": [], "checks": {}})
        d["rows"] += 1
        d["same"] += 1 if r.get("same") else 0
        if not r.get("same") and len(d["diff"]) < 5:
            d["diff"].append({"old": r.get("old"), "plan": r.get("plan")})
        for k, v in (r.get("checks") or {}).items():
            d["checks"][k] = d["checks"].get(k, 0) + v
    for d in out.values():
        d["ready"] = d["rows"] >= MIN_ROWS and d["same"] == d["rows"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    args = ap.parse_args()
    since = time.time() - args.days * 86400
    rows = []
    if plan_shadow.PATH.exists():
        for line in plan_shadow.PATH.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("at", 0) >= since:
                rows.append(r)
    report = summarize(rows)
    if not report:
        print(f"최근 {args.days}일 비교 기록이 없어요 ({plan_shadow.PATH}).")
        return
    for dish, d in report.items():
        state = "옛 경로 끄기 가능(제안 기준 충족)" if d["ready"] else f"아직 — 비교 {d['rows']}줄 중 같음 {d['same']}줄 (기준 {MIN_ROWS}줄·불일치 0)"
        print(f"■ {dish}: {state} · 판정 {d['checks'] or '-'}")
        for x in d["diff"]:
            print(f"   다름: 옛 {x['old']} / 준비 목록 {x['plan']}")


if __name__ == "__main__":
    main()
