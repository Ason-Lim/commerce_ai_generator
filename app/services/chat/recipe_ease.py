"""레시피를 고르던 중의 '집에서 하기 쉬운 방법으로' · '재료는 어디서 사는 게 좋아?' (2026-12-21).

'하기'·'재료는 어디서'로 상품을 검색했다. 쉬운 정도는 원문에 적혀 있지 않다 — 조리 순서 수와 재료 수만 세어 말한다.
매장 재고·가격은 볼 수 없으니 어느 가게가 낫다고 하지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_EASY = re.compile(
    r"(?:하기|만들기|따라\s*하기)?\s*(?:제일\s*|가장\s*|더\s*)?(?:쉬운|간단한|간편한|쉽게|간단하게|초보)"
)
_WHERE = re.compile(r"재료\S{0,2}\s*(?:는\s*)?(?:어디서?|어디에서)\S{0,2}\s*(?:사|구|파)")
_OTHER = re.compile(r"상품|제품|추천|찾아|쇼핑|간식|안주")


def _options(state: dict) -> list:
    p = state.get("pending") or {}
    return p.get("options") or [] if p.get("type") == "choose_recipe" else []


def read(text: str, state: dict, last: str) -> str | None:
    t = " ".join((text or "").split())
    if not 4 <= len(t) <= 40:
        return None
    if _WHERE.search(t):
        return "where"
    if last in ("recipe_clarify", "recipe_easy") and _options(state) and _EASY.search(t) and not _OTHER.search(t):
        return "easy"
    return None


def answer(kind: str, state: dict, resolver) -> tuple[str, list[str]]:
    if kind == "where":
        return (
            "어느 매장이 나은지는 매장별 재고와 가격을 볼 수 없어서 말씀드리지 못해요. "
            "고기·채소처럼 상태를 보고 고를 재료는 직접 보고 사고, 양념·소스처럼 오래 두는 재료는 온라인으로 사는 방법이 있어요. "
            "사실 **재료 이름**을 말씀해 주시면 온라인 상품을 찾아서 가격과 양으로 견줘 드릴게요."
        ), []
    rows = []
    for rid, title in _options(state):
        r = resolver.get(rid)
        steps, ings = len(getattr(r, "steps", None) or []), len(getattr(r, "ingredients", None) or [])
        if steps and ings:
            rows.append((steps + ings, steps, ings, title))
    if not rows:
        return "어느 쪽이 쉬운지는 원문에 적혀 있지 않아요. 위 레시피 중 하나를 골라 주시면 순서를 보여 드릴게요.", [
            f"{t} 만드는 법" for _r, t in _options(state)[:3]
        ]
    rows.sort()
    md = "쉬운 정도는 원문에 적혀 있지 않아서 **조리 순서와 재료 수**로 견줬어요.\n" + "\n".join(
        f"- **{t}**: 순서 {s}단계 · 재료 {i}가지" for _n, s, i, t in rows
    )
    return md + f"\n\n가장 짧은 것은 **{rows[0][3]}**예요. 이 레시피로 볼까요?", [f"{r[3]} 만드는 법" for r in rows[:3]]
