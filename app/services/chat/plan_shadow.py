"""이전 중인 요리의 두 경로 비교 기록 (요리 준비 목록 3단계 — 옛 경로를 끄기 전 운영 확인).

저장할 때마다 옛 경로의 조건(wrap_dish·kimchi_ctx)과 준비 목록의 조건을 견줘 한 줄(JSONL)로 남긴다.
고객 문장·상품명은 남기지 않는다 — 요리·조건 값·판정 수만. 끄기: PLAN_SHADOW=0. 파일: data/plan_shadow.jsonl
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "plan_shadow.jsonl"


def _old_conds(state: dict) -> dict:
    wrap, k = state.get("wrap_dish") or {}, state.get("kimchi_ctx") or {}
    if k:
        return {"basis_kg": k.get("main_kg"), "region": k.get("region"), "ready_made": bool(k.get("ready_made")),
                "have": sorted(set(k.get("have") or []) | set(k.get("have_said") or [])),
                "skip": sorted(set(k.get("skip") or []) | set(k.get("skip_said") or [])), "bought": bool(k.get("main_bought"))}
    return {"exclude": sorted(wrap.get("no") or []), "taste": bool(wrap.get("taste"))}


def _plan_conds(plan: dict) -> dict:
    items = plan.get("items") or []
    if plan["dish"]["name"] == "김장":
        st = plan.get("style") or {}
        return {"basis_kg": (plan.get("basis") or {}).get("value"), "region": st.get("region"),
                "ready_made": bool(st.get("ready_made")),
                "have": sorted(x["ingredient"] for x in items if x.get("status") == "have_unknown"),
                "skip": sorted(x["ingredient"] for x in items if x.get("status") == "skipped"),
                "bought": any(x.get("status") == "chosen" for x in items)}
    ex = sorted({str(m.get("value")) for x in items for m in x.get("must") or [] if m.get("kind") == "exclude"})
    taste = any(p.get("kind") == "taste" for x in items for p in x.get("prefer") or [])
    return {"exclude": ex, "taste": taste}


def diff(state: dict) -> dict | None:
    """비교 한 줄 — 준비 목록이 비춘 요리가 아니면 None."""
    plan = state.get("plan")
    if not (plan and plan.get("mirror")):
        return None
    old, new = _old_conds(state), _plan_conds(plan)
    # 김장 있음/빼기는 옛 경로가 낱말('마늘')로, 준비 목록은 표의 재료 이름으로 — 표에 없는 낱말은 비교에서 뺀다
    if "have" in old:
        names = {x["ingredient"] for x in plan.get("items") or []}
        for k in ("have", "skip"):     # 옛 경로 낱말('깐마늘')을 표의 재료 이름('마늘')으로 바꿔 견준다
            old[k] = sorted({n for n in names for w in old[k] if w in n or n in w})
    checks = [r.get("check", {}).get("result") for x in plan.get("items") or [] for s in (x.get("shown") or [])[-1:]
              for r in s.get("rows") or [] if r.get("check")]
    return {"at": int(time.time()), "dish": plan["dish"]["name"],
            "same": old == new if "have" not in old else old["have"] == new["have"] and old["skip"] == new["skip"]
            and old["basis_kg"] == new["basis_kg"] and old["region"] == new["region"] and old["bought"] == new["bought"],
            "old": old, "plan": new,
            "checks": {r: checks.count(r) for r in ("충족", "미확인", "불일치") if checks.count(r)}}


def record(state: dict) -> None:
    if (os.environ.get("PLAN_SHADOW") or "1").strip() == "0":
        return
    try:
        row = diff(state)
        if row is None:
            return
        PATH.parent.mkdir(parents=True, exist_ok=True)
        with PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 — 기록 실패는 대화에 영향 없음
        pass
