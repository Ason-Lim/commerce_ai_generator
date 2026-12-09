"""'LA갈비 소스' 같은 요리용 양념 검색 — 구매 대상은 **그 요리를 재울 양념 단품** (2026-12-09 GPT 검토 2차).

사람이 검토하는 표(data/dish_rules.yaml _recipe_shop.<요리>.sauce.must)에 맞는 상품명만 추천 후보로 둔다.
  - 그 요리용 양념(청정원 LA갈비양념 · 샘표 조선LA갈비 양념) → 추천
  - 다른 고기용 양념(돼지갈비양념소스) → 쓸 수 있다는 근거가 없어 추천에서 뺌 (개수만 밝힘)
  - 양념된 고기·밀키트('특제 비법소스의 … 양념LA한입갈비') → 소스가 아니라 뺌 — 상품명의 '소스'만 보고 소스로 보지 않는다
추가 후보(다른 검색어로 더 찾은 상품)에도 같은 기준을 쓴다.
"""

from __future__ import annotations

import re

_ASK = r"\s*(?:소스|양념장|양념\s*소스|양념)"
_LIQUID = re.compile(r"\d+(?:\.\d+)?\s*(?:ml|mL|ML|L|l|리터)(?![a-zA-Z가-힣])|양념장|양념\s*소스|소스\s*$|양념\s*$")


def rule_for(query: str | None) -> tuple[str, dict] | None:
    """검색어가 '<표의 요리> 소스·양념'이면 (요리, sauce 규칙)."""
    from app.services.chat import prep_plan

    flat_q = re.sub(r"\s+", "", query or "")
    for dish, rule in ((prep_plan.rules().get("_recipe_shop") or {}).items()):
        sc = (rule or {}).get("sauce")
        if sc and re.fullmatch(re.escape(re.sub(r"\s+", "", dish)) + re.sub(r"\\s\*", "", _ASK), flat_q):
            return dish, sc
    return None


def asked(text: str | None) -> str | None:
    """문장에 '<표의 요리> 소스·양념'이 있으면 그 검색어 ('LA갈비 소스를 추천해 주세요' → 'LA갈비 소스').
    규칙 검색어 뽑기가 긴 문장에서 '소스'를 떨어뜨려 고기('LA갈비')를 찾던 문제(2026-12-09) — 그대로 두지 않는다."""
    from app.services.chat import prep_plan

    for dish, rule in ((prep_plan.rules().get("_recipe_shop") or {}).items()):
        if not (rule or {}).get("sauce"):
            continue
        rx = r"\s*".join(map(re.escape, re.sub(r"\s+", "", dish))) + r"\s*(소스|양념장|양념\s*소스|양념)(?!\s*(?:LA|된|한|갈비))"
        if m := re.search(rx, text or "", re.IGNORECASE):
            return f"{dish} {re.sub(r'\s+', '', m.group(1))}"
    return None


def split(cards: list[dict], must: str) -> tuple[list[dict], int, int]:
    """(그 요리용 양념, 다른 양념 수, 양념된 고기 등 다른 상품 수)."""
    rx = re.compile(must)
    kept, other_sauce, not_sauce = [], 0, 0
    for c in cards:
        t = c.get("title") or ""
        if rx.search(t):
            kept.append(c)
        elif _LIQUID.search(t) and not re.search(r"\d+(?:\.\d+)?\s*(?:g|kg)\b.*(?:팩|개)", t):
            other_sauce += 1
        else:
            not_sauce += 1
    return kept, other_sauce, not_sauce


def note(dish: str, kept: int, other_sauce: int, not_sauce: int) -> str | None:
    parts = []
    if other_sauce:
        parts.append(f"돼지갈비용 등 다른 용도 양념·소스 {other_sauce}개는 {dish}용이라는 표기가 없어")
    if not_sauce:
        parts.append(f"양념된 고기·밀키트 등 소스 단품이 아닌 상품 {not_sauce}개는")
    if not parts:
        return None
    return (f"{dish}용으로 표시된 양념만 추천 후보로 두었어요 — " + ", ".join(parts) + " 뺐어요")
