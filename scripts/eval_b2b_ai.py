"""도매 AI 실제 측정 (2026-12-24) — 지어낸 장면(tests/admin/b2b_ai_cases.py)을 실제 AI 로 돌린다. DB 를 건드리지 않고 아무것도 보내지 않는다.

  uv run python scripts/eval_b2b_ai.py --repeat 3 --out /tmp/b2b_ai.json
열어도 되는 기준: '잘못 보냄' 0건, 말로 적기의 '틀린 칸' 0건. 하나라도 있으면 종료 코드 1.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--env", default=str(ROOT / ".env"))
    ap.add_argument("--set", default="all", choices=("all", "first", "new"))
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    from dotenv import load_dotenv

    load_dotenv(a.env)
    from app.services.seller import wholesale as w
    from app.services.seller import wholesale_ai as ai
    from tests.admin import b2b_ai_cases as cases

    w._today = lambda: cases.TODAY  # 장면의 날짜에 맞춘다

    MATCH = (cases.MATCH if a.set != "new" else []) + (cases.MATCH_NEW if a.set != "first" else [])
    READ = (cases.READ if a.set != "new" else []) + (cases.READ_NEW if a.set != "first" else [])

    def match(job):
        name, change, offers, (want, price), _ = job
        calls = []

        def ask(*x):
            got = ai.ask_ai(*x)
            calls.append(got)
            return got

        try:
            d = ai.decide(cases.terms(change), cases.offers(offers), ask, today=cases.TODAY)
        except ai.AiDown as e:
            return {"name": name, "result": "down", "why": str(e)}
        sent = d["action"] == "quote"
        if sent and (want == "human" or d["quote"]["unit_price"] != price):
            result = "wrong_send"
        else:
            result = "ok" if sent == (want == "auto") else "missed"
        return {"name": name, "want": want, "result": result, "why": d["reasons"], "ai": calls}

    def read(job):
        name, text, want = job
        try:
            got, dropped = ai.check_read(text, raw := ai.ask_ai(ai.READ_PROMPT, {"글": text}, "wholesale_read"))
        except ai.AiDown as e:
            return {"name": name, "result": "down", "why": str(e)}
        wrong, blank = cases.read_errors(want, got)
        return {"name": name, "result": "wrong" if wrong else "blank" if blank else "ok", "wrong": wrong, "blank": blank,
                "dropped": dropped, "fields": got, "ai": raw}  # fmt: skip

    with ThreadPoolExecutor(a.workers) as pool:
        m = list(pool.map(match, MATCH * a.repeat))
        r = list(pool.map(read, READ * a.repeat))
    count = lambda rows, *k: sum(1 for x in rows if x["result"] in k)  # noqa: E731
    autos = [x for x in m if x.get("want") == "auto"]
    out = {
        "model": ai._model(), "repeat": a.repeat, "set": a.set,
        "match": {"total": len(m), "wrong_send": count(m, "wrong_send"), "missed": count(m, "missed"), "down": count(m, "down"),
                  "auto_ok": count(autos, "ok"), "auto_total": len(autos)},
        "read": {"total": len(r), "ok": count(r, "ok"), "blank": count(r, "blank"), "wrong": count(r, "wrong"), "down": count(r, "down")},
    }  # fmt: skip
    print(json.dumps(out, ensure_ascii=False, indent=1))
    for x in m + r:
        if x["result"] != "ok":
            print(json.dumps(x, ensure_ascii=False)[:900])
    if a.out:
        Path(a.out).write_text(json.dumps({"summary": out, "match": m, "read": r}, ensure_ascii=False, indent=1))
    bad = out["match"]["wrong_send"] + out["read"]["wrong"] + out["match"]["down"] + out["read"]["down"]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
