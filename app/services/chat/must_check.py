"""필수 조건 판정 3상태 (요리 준비 목록 2단계 · claude/prep_plan_design_2026-12-09.md 2절·3절 ⑦⑧).

조건마다 {result: 충족|미확인|불일치, source: 상품명, checked_at, key, reason} 를 남긴다.
- 상품명에 없다고 불일치가 아니다 — 등급 표기가 없으면 '미확인'(상세·라벨에서 확인되면 충족으로 바뀔 수 있음).
- 상품명이 다른 등급을 말하면 '불일치'. 빼 달라는 말('잼')이 상품명에 있으면 '불일치'.
- 자료끼리 충돌하면 자동 확정하지 않는다 (지금은 상품명 한 가지 자료만 쓴다).
"""

from __future__ import annotations

import time

from app.services.commerce.search import _GRADE, _OTHER_GRADE

RESULTS = ("충족", "미확인", "불일치")


def _one(title: str, cond: dict) -> tuple[str, str]:
    kind, value = cond.get("kind"), str(cond.get("value") or "")
    if kind == "grade" and value == "엑스트라버진":
        if _GRADE.search(title):
            return "충족", "상품명에 엑스트라버진 표기"
        if _OTHER_GRADE.search(title):
            return "불일치", "상품명에 다른 등급(퓨어·포마스 등) 표기"
        return "미확인", "상품명에 등급 표기가 없어요 — 상세·라벨에서 확인"
    if kind == "exclude":
        return ("불일치", f"상품명에 '{value}' 표기") if value and value in title else \
            ("충족", f"상품명에 '{value}' 표기 없음 (상품명 기준)")
    if kind == "include":
        return ("충족", f"상품명에 '{value}' 표기") if value and value in title else \
            ("미확인", f"상품명에 '{value}' 표기가 없어요 — 판매처에서 확인")
    return "미확인", "판정 규칙이 없는 조건"


def check(card: dict, conds: list[dict], now: int | None = None) -> dict:
    """{'result': 전체(불일치 > 미확인 > 충족), 'conds': [조건별 기록]}."""
    title = card.get("title") or ""
    at = now or int(time.time())
    rows = []
    for c in conds or []:
        res, why = _one(title, c)
        rows.append({"kind": c.get("kind"), "value": c.get("value"), "result": res, "source": "상품명",
                     "checked_at": at, "key": card.get("key"), "reason": why})
    if not rows:
        return {"result": "충족", "conds": []}
    overall = "불일치" if any(r["result"] == "불일치" for r in rows) else \
        "미확인" if any(r["result"] == "미확인" for r in rows) else "충족"
    return {"result": overall, "conds": rows}


def summary(checks: list[dict]) -> str | None:
    """'충족 2 · 미확인 1 · 불일치 1' (보여 준 목록의 상품명 기준)."""
    if not checks:
        return None
    n = {r: sum(1 for c in checks if c["result"] == r) for r in RESULTS}
    return " · ".join(f"{r} {n[r]}" for r in RESULTS if n[r])
