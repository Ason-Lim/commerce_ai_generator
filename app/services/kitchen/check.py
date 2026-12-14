"""⑦ 최종 검사 — 답이 계획의 금지(부탁 없는 검색·조건 위반·실패한 조치 되풀이·이미 아는 것 묻기)를 어기지 않았는지.

2026-12-14 3단계 시작: 지금은 시험 표와 기록(turn_metrics)에서만 쓴다 — 어긋남을 찾는 도구. 다음에 답을 내보내기 전
걸러 내는 자리로 옮긴다.
"""

from __future__ import annotations

import json
import re

from app.services.kitchen import advice

_ASK_SLOT = {
    "sizzle": "answer:sizzle",
    "center_cause": "answer:center_cause",
    "cook_when": "stage",
    "sogginess_stage": "stage",
}
_ADVICE_RX = {
    "recook": re.compile(r"다시\s*(?:달궈|구워|부쳐)|앞뒤로\s*다시"),
    "dilute": re.compile(r"물이나\s*간하지\s*않은\s*육수"),
    "season": re.compile(r"간을\s*아주\s*조금|국간장\(또는\s*소금\)"),
    "heat_up": re.compile(r"센\s*불(?:로|에서)\s*(?:볶|구워|날려)"),
}


def violations(blocks: list[dict], plan: dict, memory: dict | None = None) -> list[str]:
    """[어긴 것 설명] — 빈 목록이면 통과."""
    out: list[str] = []
    forbid = set(plan.get("forbid") or [])
    if "product_search" in forbid and any(b.get("type") == "product_list" for b in blocks):
        out.append("부탁 없는 상품 검색")
    if "recipe_generate" in forbid and any(b.get("type") == "recipe_card" for b in blocks):
        out.append("부탁 없는 레시피 생성")
    text = " ".join(json.dumps(b.get("data") or {}, ensure_ascii=False) for b in blocks if b.get("type") == "text")
    avoid = advice.avoid_set(list(plan.get("avoid_tries") or []))
    for act, rx in _ADVICE_RX.items():
        if act in avoid and rx.search(text) and "또 권하지는 않을게요" not in text:
            out.append(f"실패한 조치 되풀이: {advice.ACTION.get(act, act)}")
    if "add_ingredient" in forbid and re.search(r"양념장을\s*곁들|재료를\s*더해", text):
        out.append("재료 추가 없음 조건 위반")
    for b in blocks:
        ask = ((b.get("data") or {}).get("ask") or {}) if b.get("type") == "chips" else {}
        if ask.get("qid") and memory is not None:
            from app.services.kitchen import memory as M

            slot = _ASK_SLOT.get(ask["qid"], f"answer:{ask['qid']}")
            if not M.may_ask(memory, slot, ask.get("dish")):
                out.append(f"이미 알거나 모른다고 한 것을 다시 물음: {ask['qid']}")
    return out
