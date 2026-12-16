"""검색할지, 보여 준 목록을 다시 쓸지 — 판정 함수 (2026-12-10 · claude/dialog_algorithm_design_2026-12-10.md 6절).

GPT 검토('후속 말이면 다시 찾지 않는다'로 고정하지 말 것)를 우리 시스템 조건에 맞췄다:
- 쿠팡 상품은 상세 페이지를 읽지 않는다(긁기 없음) → 상품명으로 '미확인'이면 상세 조회 대신 **보충 검색**(조건을 검색어에 넣어)
  또는 '확인 필요' 칸. 업체 제공 상품(partner)은 산지·원재료 칸이 있어 그 칸으로 판정할 수 있다.
- 쿠팡 검색 결과는 메모리 캐시 10분(2026-11-23 결정) → 보여 준 지 10분이 지난 목록으로 담기·결제 인계를 하지 않고 다시 확인.
- 필수 조건은 결과가 부족해도 **자동으로 풀지 않는다** — 풀기는 고객이 말할 때만(prep_plan.relax).
- 조회 실패는 '결과 없음'과 다르다 — 실패를 없음으로 말하지 않는다.

순수 함수: 상태·목록을 읽기만 하고 아무것도 호출하지 않는다. 서비스 경로 연결은 다음 단계(설계 문서 9절).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

STALE_SEC = 600          # 쿠팡 검색 메모리 캐시와 같게 (2026-11-23)
MIN_MATCH = 1            # 필수 조건을 채운 후보가 이만큼 있으면 다시 쓴다 (재료당 1개 먼저 보여 주기 — 5단계)

# 고객 말이 바꾸는 것 (설계 문서 3절 연산 이름과 같게)
EXPLAIN = "question"          # '넣어도 돼?' · '뭐가 달라?' — 설명만, 상태 바꾸지 않음
SORT = "sort"                 # '싼 순으로' · '양 많은 순'
ADD_MUST = "add_must"         # '국내산만' · '잼은 빼' · '엑스트라버진으로'
ADD_PREFER = "add_prefer"     # '덜 단 거' — 확인 못 하는 선호
RELAX = "relax"               # '아무거나 괜찮아' — 고객이 푼 조건
NEW_ITEM = "new_item"         # 새 재료·다른 어종·다른 상품 종류
EXPAND = "expand"             # '다른 것도 보여줘'
SELECT = "select"             # '2번으로 할게' (준비 목록 선택 — 주문 아님)
CART = "cart"                 # '바구니에 담아 줘'
CHECKOUT = "checkout"         # '결제 전에 총액' (직구 인계)
RESTORE = "restore"           # '김장 이어서' · 새로고침 뒤 이어 가기


@dataclass(frozen=True)
class Decision:
    action: str      # reuse · reuse_filter · supplement_search · new_search · info · recheck · restore_unfiltered · report_failure
    reason: str
    keep_must: bool = True


def _counts(rows: list[dict]) -> dict:
    out = {"충족": 0, "미확인": 0, "불일치": 0}
    for r in rows or []:
        res = ((r.get("check") or {}).get("result")) or "미확인"
        out[res] = out.get(res, 0) + 1
    return out


def _stale(rows: list[dict], now: float) -> bool:
    seen = [r.get("seen_at") for r in rows or [] if r.get("seen_at")]
    return bool(seen) and now - min(_ts(s) for s in seen) > STALE_SEC


def _ts(v) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    try:
        from datetime import datetime

        return datetime.fromisoformat(str(v)).timestamp()
    except ValueError:
        return 0.0


def decide(op: str, rows: list[dict] | None = None, *, lookup_failed: bool = False,
           unfiltered: list[dict] | None = None, field_source: str = "title", now: float | None = None) -> Decision:
    """op: 위 연산 이름 · rows: 지금 조건으로 판정을 마친 보여 준 목록(check.result 포함) ·
    unfiltered: 조건을 걸기 전 목록(조건을 풀 때 되살릴 수 있는지) · field_source: 'title'(쿠팡 상품명) | 'partner'(업체 칸)."""
    now = now or time.time()
    rows = rows or []
    if lookup_failed:
        return Decision("report_failure", "조회 실패 — '결과 없음'으로 말하지 않고 기존 상태 유지")
    if op == EXPLAIN:
        return Decision("info", "질문 — 설명만, 조건·선택을 바꾸지 않음")
    if op == NEW_ITEM:
        return Decision("new_search", "새 재료·다른 종류 — 그 재료만 검색")
    if op == EXPAND:
        return Decision("supplement_search", "다른 것도 — 보여 준 후보는 두고 더 찾음")
    if op in (CART, CHECKOUT):
        if not rows or _stale(rows, now):
            return Decision("recheck", "담기·결제 인계 전 가격·재고·옵션을 다시 확인 (보여 준 지 10분 넘음)")
        return Decision("reuse", "보여 준 그 상품·옵션으로")
    if op == SELECT:
        return Decision("reuse", "선택은 보여 준 목록 번호로 — 다시 찾지 않음 (담기는 따로)")
    if op == RESTORE:
        if rows and _stale(rows, now):
            return Decision("reuse", "보관본 그대로 되살림 — 가격·재고는 담기 전에 다시 확인 표시")
        return Decision("reuse", "보관본 그대로 되살림")
    if op == SORT:
        return Decision("reuse", "보여 준 후보를 다시 정렬") if rows else Decision("new_search", "정렬할 목록이 없음")
    if op == ADD_PREFER:
        return Decision("reuse", "선호는 확인 못 해도 순서만 — 거르지 않음") if rows else Decision("new_search", "목록 없음")
    if op == RELAX:
        if unfiltered:
            return Decision("restore_unfiltered", "고객이 푼 조건 — 거르기 전 후보를 되살림", keep_must=False)
        return Decision("supplement_search", "고객이 푼 조건 — 되살릴 후보가 없어 다시 찾음", keep_must=False)
    if op == ADD_MUST:
        if not rows:
            return Decision("new_search", "목록 없음 — 조건을 넣어 검색")
        c = _counts(rows)
        if c["충족"] >= MIN_MATCH:
            return Decision("reuse_filter", f"보여 준 후보 중 조건 충족 {c['충족']}개 — 불일치 빼고 수를 밝힘")
        if c["미확인"] and field_source == "partner":
            return Decision("reuse_filter", "업체 칸으로 판정 — 미확인은 '확인 필요' 칸")
        return Decision("supplement_search", f"충족 0개(미확인 {c['미확인']}·불일치 {c['불일치']}) — 조건을 지킨 채 더 찾음, "
                                             "그래도 없으면 '확인된 상품 없음'과 이유")
    return Decision("info", f"알 수 없는 연산 '{op}' — 상태를 바꾸지 않음")
