"""③④⑤ 계획 — 읽은 것(Reading)과 기억(memory)으로 **이번 차례에 할 일**을 정한다. 문장은 만들지 않는다.

2026-12-14 2단계 시작 (GPT 검토: '이해했는데 엉뚱한 기능을 실행하는 문제'를 따로 찾을 수 있게 답 계획을 명시):
Plan = {purpose, dish, targets, need, action, ask, avoid_tries, forbid[], why}
- purpose: summary · ingredient_question · shortage_list · product_search · recipe · prep_plan · prep_start · state_update · consult · none
- ask: 물을 칸 하나 또는 None — 이미 앎·모름·거절이면 묻지 않는다(memory.may_ask), 답에 따라 안내가 달라질 때만
- forbid: 하면 안 되는 일 — 부탁 없는 상품 검색 · 확인 전 재료를 없음으로 · 조건 위반(가루 바꾸기·재료 추가) · 실패한 조치 다시 권하기
지금은 지금 경로와 **같이 계산해 기록**만 한다 (state.kitchen_last.plan). 시험 표에서 지금 경로와 어긋나는 곳이 다음에 옮길 곳.
"""

from __future__ import annotations

from typing import Any

from app.services.kitchen import memory as M

_FAILED = {"worse", "no_change", "hard_outside", "burnt"}
# 증상 상담에서 단계를 모르면 안내가 달라진다 (굽는 중 → 지금 조치 · 다 구움 → 보완 · 다음 → 요령)
_STAGE_MATTERS = {"soggy_start", "soggy_center", "soggy_after", "vague_soggy"}


def make(reading: dict, mem: dict | None) -> dict[str, Any]:
    req = set(reading.get("requests") or [])
    dish = reading.get("dish") or (mem or {}).get("active")
    sess = ((mem or {}).get("sessions") or {}).get(dish or "", {})
    p: dict[str, Any] = {"dish": dish, "ask": None, "forbid": [], "why": []}

    if "summary" in req:
        p["purpose"] = "summary"
    elif "search" in req:
        p["purpose"] = "product_search"
        p["targets"] = ["@shortage"] if "shortage" in req else (reading.get("targets") or [])
        if "shortage" in req:
            p["why"].append("대상 생략 → 지금 요리 기록에서 없음·부족이 확인된 재료")
            p["forbid"].append("treat_unknown_as_none")
    elif (reading.get("stage") == "plan" and req & {"recipe", "buy_list", "shortage"}) or (
        "recipe" in req and req & {"buy_list", "shortage"}
    ):
        # 2026-12-15: '문어무국 레시피랑 살 재료 알려줘' — 시점 말이 없어도 레시피와 살 재료를 함께 부탁하면 준비 계획
        #   (살 재료만 정리하는 shortage_list 로 가면 레시피 없이 '기록된 재료 없음'만 답했다)
        p["purpose"] = "prep_plan"  # 앞으로 만들 요리의 '레시피랑 살 재료' — 살 재료는 레시피·보유를 본 뒤
        if not (reading.get("servings") or sess.get("servings")) and M.may_ask(mem, "servings", dish):
            p["ask"] = "servings"
        p["forbid"].append("product_search")
    elif "shortage" in req or "buy_list" in req:
        p["purpose"] = "shortage_list"
        p["forbid"] += ["product_search", "treat_unknown_as_none"]
    elif "recipe" in req:
        p["purpose"] = "recipe"
    elif any(q[0] == "optional" for q in reading.get("questions") or []):
        p["purpose"] = "ingredient_question"  # '달걀은 선택 재료야?' — 지금 요리 재료에 대한 질문 (검색 아님)
        p["forbid"].append("product_search")
    elif reading.get("inventory") and not (reading.get("symptoms") or reading.get("answers")):
        p["purpose"] = "state_update"
        p["forbid"].append("product_search")
    elif (
        any(reading.get(k) for k in ("symptoms", "answers", "cond", "tried", "history", "unknown", "declined"))
        or reading.get("stage") in ("done", "cooking", "next")
        or reading.get("correction")
    ):
        p["purpose"] = "consult"
        p["forbid"] += ["product_search", "recipe_generate"]
        syms = set(sess.get("symptoms") or []) | set(reading.get("symptoms") or [])
        if syms & _STAGE_MATTERS and not (reading.get("stage") or sess.get("stage")) and M.may_ask(mem, "stage", dish):
            p["ask"] = "stage"
    elif reading.get("stage") == "plan":
        p["purpose"] = "prep_start"
        p["forbid"].append("product_search")
    else:
        p["purpose"] = "none"

    cond = dict(sess.get("cond") or {}, **(reading.get("cond") or {}))
    if cond.get("keep_flour"):
        p["forbid"].append("change_flour")
    if cond.get("no_add"):
        p["forbid"].append("add_ingredient")
    failed = [t["action"] for t in (sess.get("tried") or []) if isinstance(t, dict) and t.get("result") in _FAILED]
    failed += [t["action"] for t in (reading.get("tried") or []) if isinstance(t, dict) and t.get("result") in _FAILED]
    if failed:
        p["avoid_tries"] = sorted(set(failed))
        p["why"].append("해 봤는데 안 된 조치는 다시 권하지 않음")
    if (mem or {}).get("person", {}).get("avoid"):
        p["avoid_items"] = list(mem["person"]["avoid"])
    stage = reading.get("stage") or sess.get("stage")
    if stage:
        p["stage"] = stage
    if dish:
        from app.services.chat import cooking_tip

        if cooking_tip.pan_dish(dish):
            p["family"] = "pan"
    if not p["why"]:
        p.pop("why")
    return p


# 지금 경로(stage) → 계획 목적. 시험 표에서 둘이 어긋나면 '행동 선택 실패' 후보 (GPT 검토 12-14 ③)
ROUTE_PURPOSE = {
    "summary": {"summary"},
    "shortage": {"shortage_list", "product_search"},   # 찾을 대상(없음·부족)이 없으면 기록으로 답한다
    "recipe_products": {"product_search"},
    "recipe_products_none": {"product_search"},
    "shopping": {"product_search"},
    "recipe_shortage_shop": {"state_update", "product_search"},  # [없어요] 버튼: 기록 + 장보기 칸
    "recipe_stock_saved": {"state_update"},
    "recipe_guide": {"recipe", "prep_plan"},
    "recipe_ai_failed": {"recipe", "prep_plan"},
    "dish_plan": {"prep_plan"},
    "dish_start": {"prep_start", "prep_plan"},
    "dish_have": {"state_update"},
    "dish_fix": {"state_update"},
    "dish_exclude": {"state_update"},
    "dish_update": {"state_update", "ingredient_question"},
    "cooking_tip": {"consult"},
}


def aligned(plan: dict, stage: str | None) -> bool | None:
    """지금 경로가 계획 목적과 맞는가 — 표에 없는 경로는 None(판단 안 함)."""
    allowed = ROUTE_PURPOSE.get(stage or "")
    if allowed is None or plan.get("purpose") == "none":
        return None
    return plan.get("purpose") in allowed
