"""대화 평가 실행 (2026-12-17). 고객 대화에는 쓰지 않는 점검 도구다.

    uv run python scripts/dialog_eval.py                      # 가짜 상품으로 전체 (몇 초, 외부 호출 없음)
    uv run python scripts/dialog_eval.py --set holdout         # 보류 세트만
    uv run python scripts/dialog_eval.py --live http://127.0.0.1:8001 --id U05 A03   # 켜진 서버에 실제로 묻기
    uv run python scripts/dialog_eval.py --packet var/dialog_eval/packet.json        # 채점 자료 만들기 (GPT·사람에게 줄 것)
    uv run python scripts/dialog_eval.py --grades var/dialog_eval/grades.json        # 채점 결과를 읽어 점수·통과 계산

AI 를 부르지 않는다. 채점은 tests/dialog_eval/judge_prompt.md 와 packet 을 채점자에게 주고 받은 JSON 을 --grades 로 넣는다.
--live 는 쿠팡 검색을 실제로 쓰므로 차례마다 쉬고, 검색어를 볼 수 없어 검색 검사는 빠진다.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from app.services.evaluation import dialog as ev  # noqa: E402

CASES = ROOT / "tests/dialog_eval/cases.yaml"


class Live:
    def __init__(self, base: str, wait: float):
        self.base, self.wait, self.sid = base.rstrip("/"), wait, None

    def ask(self, say: str) -> dict:
        from tests.dialog_eval.world import observe

        body = json.dumps({"session_id": self.sid, "message": say}).encode()
        req = urllib.request.Request(f"{self.base}/api/chat", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as r:
            got = json.loads(r.read())
        self.sid = got["session_id"]
        time.sleep(self.wait)
        return observe(got, None)


def offline(kind: str):
    import sqlite3

    import tests.conftest  # noqa: F401 — 시험과 같은 설정 (실제 AI·기록 저장을 끈다)
    from app.services.commerce import nutrition
    from app.services.trends import interest
    from tests.dialog_eval.world import World
    from tests.services.chat.conftest import DDL, SqliteDb

    tmp = Path(tempfile.mkdtemp())
    nutrition.PATH = tmp / "none.csv"  # 컴퓨터마다 결과가 달라지지 않게
    interest.today_kst = lambda: dt.date(2026, 12, 17)
    raw = sqlite3.connect(tmp / "eval.sqlite3")
    raw.executescript(DDL)
    raw.close()
    return World(SqliteDb(tmp / "eval.sqlite3"), kind)


def play(case: dict, args) -> dict:
    seen, turns = [], []
    try:
        world = Live(args.live, args.wait) if args.live else offline(case.get("world", "normal"))
    except Exception as e:  # noqa: BLE001 — 평가 도구의 고장은 서비스 실패와 나눈다
        return {
            "id": case["id"],
            "set": case["set"],
            "turns": [ev.decide([], error=f"{type(e).__name__}: {e}")],
            "seen": [],
            "auto": [],
        }
    auto = []
    for i, spec in enumerate(case["turns"], 1):
        try:
            got = world.ask(spec["say"])
        except Exception as e:  # noqa: BLE001
            turns.append(ev.decide([], error=f"{type(e).__name__}: {e}"))
            break
        found = ev.check_turn(spec, got, i, seen)
        auto.append(found)
        turns.append(ev.decide(found))
        seen.append(got)
    return {"id": case["id"], "set": case["set"], "turns": turns, "seen": seen, "auto": auto}


def commit() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10
        )
        dirty = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--", "app", "data"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return out.stdout.strip() + ("+수정 중" if dirty.stdout.strip() else "")
    except OSError, subprocess.SubprocessError:
        return "모름"


def packet(results: list[dict], cases: dict, live: bool) -> dict:
    return {
        "rubric": ev.RUBRIC,
        "evaluated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "code": commit(),
        "data": "운영 서버" if live else "가짜 상품·가짜 검색 자료",
        "conversations": [
            {
                "id": r["id"],
                "set": r["set"],
                "turns": [
                    {
                        "turn": i,
                        "user": cases[r["id"]]["turns"][i - 1]["say"],
                        "answer": s["text"],
                        "conditions_shown": s["conds"],
                        "products_in_shown_order": s["items"],
                        "searched": s["queries"],
                        "auto_findings": t["findings"],
                    }
                    for i, (s, t) in enumerate(zip(r["seen"], r["turns"]), 1)
                ],
            }
            for r in results
        ],
    }


def apply_grades(results: list[dict], raw: object) -> None:
    rows = raw if isinstance(raw, list) else []
    for r in results:
        for i, auto in enumerate(r["auto"], 1):
            mine = [g for g in rows if isinstance(g, dict) and g.get("id") == r["id"] and g.get("turn") == i]
            if len(mine) != 1:
                r["turns"][i - 1] = ev.decide(auto, error="채점 결과가 없거나 둘 이상")
                continue
            grade, error = ev.read_grade(mine[0], len(r["auto"]))
            r["turns"][i - 1] = ev.decide(auto, grade, error)


def main() -> int:
    ap = argparse.ArgumentParser(description="대화 평가")
    ap.add_argument("--set", choices=["dev", "holdout"])
    ap.add_argument("--id", nargs="*")
    ap.add_argument("--live", metavar="URL")
    ap.add_argument("--wait", type=float, default=5.0, help="--live 에서 차례 사이 쉬는 초")
    ap.add_argument("--packet", type=Path)
    ap.add_argument("--grades", type=Path)
    args = ap.parse_args()
    cases = {c["id"]: c for c in yaml.safe_load(CASES.read_text(encoding="utf-8"))}
    picked = [
        c for c in cases.values() if (not args.set or c["set"] == args.set) and (not args.id or c["id"] in args.id)
    ]
    if args.live:
        picked = [c for c in picked if not c.get("world")]  # 자료 고장을 꾸민 대화는 실제 서버에서 만들 수 없다
    results = [play(c, args) for c in picked]
    if args.grades:
        apply_grades(results, json.loads(args.grades.read_text(encoding="utf-8")))
    for r in results:
        r["summary"] = ev.conversation(r["turns"])
        mark = {"fail": "실패", "run_error": "평가 오류", "review_required": "검토 필요", "below_target": "목표 미달"}
        bad = [(i, t) for i, t in enumerate(r["turns"], 1) if t["status"] in mark]
        print(
            f"{'통과' if not bad else '확인'}  {r['id']} ({r['set']})"
            + (" · 뒤에서 회복" if r["summary"]["recovered"] else "")
        )
        for i, t in bad:
            print(
                f"   {i}번째 차례 {mark[t['status']]}: {cases[r['id']]['turns'][i - 1]['say'][:40]}"
                + (f" — {t['why']}" if t.get("why") else "")
            )
            for f in t["findings"]:
                print(f"      [{f['severity']}] {f['tag']} — {f['why']}" + (f" ('{f['quote']}')" if f["quote"] else ""))
    for name in ("dev", "holdout"):
        if group := [r for r in results if r["set"] == name]:
            print(f"\n{name}: " + json.dumps(ev.release(group), ensure_ascii=False))
    if args.packet:
        args.packet.parent.mkdir(parents=True, exist_ok=True)
        args.packet.write_text(
            json.dumps(packet(results, cases, bool(args.live)), ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print(f"\n채점 자료: {args.packet}  (채점 안내: tests/dialog_eval/judge_prompt.md)")
    dev = [r for r in results if r["set"] == "dev"]
    return 1 if dev and ev.release(dev)["gate"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
