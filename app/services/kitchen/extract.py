"""① 읽기 — 손님 말 한 줄에서 요리·단계·증상·조건·재료·질문·요청·금지를 꺼낸다 (상태는 바꾸지 않는다).

2026-12-14 1단계: 지금 흩어진 판정 규칙(cooking_tip·soup_tip·dish_tip·dish_ctx·kitchen_gate)을 **읽기 전용**으로 모아
Reading 하나로 돌려준다. 답을 고르지 않는다 — 기억 갱신(memory.apply)과 회귀 시험 표의 재료.
"""

from __future__ import annotations

import re
from typing import Any

_STAGE_NEXT = re.compile(r"다음에\s*(?:는|엔)?\s*(?:잘|더|제대로)|다음번|담에")
_QUESTION = re.compile(r"\?|(?:나요|까요?|ㄹ까|야\??|죠|어때|돼\??|되나|인가)$")
_RECIPE_REQ = re.compile(r"레시피|만드는\s*(?:법|방법)")
# 상품 찾기 부탁 — '부족한 재료만 보여줘'·'살 재료 알려줘'는 재료 정리 부탁이지 상품 검색이 아니다 (2026-12-14 시험 표)
_SEARCH_REQ = re.compile(
    r"추천\s*해|(?:상품|제품|파는\s*곳|최저가)\S*\s*(?:찾아|보여|알려)|사\s*(?:려고|고\s*싶)|살\s*(?:래|게)|주문할|구매할\s*(?:래|게)|"
    r"최저가|어디서\s*사"
)
_BUY_LIST = re.compile(r"(?:살|사야\s*(?:할|하는|될)|구매할|준비할|필요한)\s*(?:재료|것|거)|장\s*(?:볼|봐야)|장보기")
# 2026-12-14 사용자 PDF('주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘'): 앞으로 만들 계획 · 시점 · 여유
_PLAN = re.compile(
    r"(?:해|만들어|끓여|부쳐|구워|볶아)\s*먹(?:으려|을\s*(?:거|건데|래|까)|고\s*싶)|만들(?:려|려고|\s*(?:거|건데|예정))|"
    r"끓이(?:려|려고)|준비(?:하려|할\s*(?:거|건데|래|게|예정)|해\s*(?:보려|두려))|할\s*(?:거|건데|예정)"
)
_WHEN = re.compile(
    r"(?:이번\s*)?(?:주말|내일|모레|오늘|다음\s*주|명절|추석|설날|생일)(?:\s*(?:저녁|점심|아침))?|손님\s*올\s*때"
)
_PACE = [
    ("여유 있게", re.compile(r"여유\s*(?:있게|롭게)|천천히|시간\s*(?:들여|여유)")),
    ("간단하게", re.compile(r"간단(?:히|하게)|빨리|후다닥|바쁘|금방")),
]
_SERVINGS = re.compile(r"(\d{1,2})\s*(?:인\s*분|인|명|사람)")
_SERVINGS_WORD = {"혼자": 1, "둘이": 2, "셋이": 3, "넷이": 4}


def _dish(t: str, anchor: str | None) -> tuple[str | None, bool]:
    from app.services.chat import cooking_tip, dish_ctx, dish_tip, soup_tip

    named = soup_tip.dish_in(t) or dish_tip.dish_in(t) or dish_ctx.find(t) or cooking_tip._dish_of(t)
    if named in ("전",) and anchor and cooking_tip.pan_dish(anchor):
        named = None  # '전'만 말하면 지금 전 요리
    if not named:
        return anchor, False
    switch = bool(anchor) and named != anchor and not dish_ctx.same(named, anchor)
    return named, switch


def _symptoms(t: str, dish: str | None) -> list[str]:
    from app.services.chat import cooking_tip, soup_tip

    out = [code for code, rx, *_ in cooking_tip._SYMPTOMS if rx.search(t)]
    if dish and soup_tip.soup_dish(dish):
        out = [code for code, rx in soup_tip._SYM if rx.search(t)]
    return out


def _stage(t: str, dish: str | None) -> str | None:
    from app.services.chat import cooking_tip, soup_tip

    if _STAGE_NEXT.search(t):
        return "next"
    if _PLAN.search(t):
        return "plan"
    st = cooking_tip.now_stage(t)
    if st:
        return st
    if dish and soup_tip.soup_dish(dish) and soup_tip._DONE.search(t):
        return "done"
    return None


def read(text: str | None, state: dict | None = None) -> dict[str, Any]:
    """Reading = {text, dish, switch, stage, symptoms[], cond{}, history, inventory[], correction, questions[],
    requests[], prohibits[]} — 빈 칸은 뺀다(읽은 것만 남겨 시험 표를 읽기 쉽게)."""
    from app.services.chat import cooking_tip, dish_ctx, kitchen_gate, soup_tip

    t = " ".join((text or "").split())
    state = state or {}
    if not t:
        return {"text": ""}
    # 이 기억의 지금 요리가 먼저 — 옛 기억(cook_tip)은 국으로 바꾼 뒤에도 앞 전 요리를 들고 있다 (12-14 시험 표에서 확인)
    anchor = (state.get("kitchen") or {}).get("active") or state.get("cook_focus") or kitchen_gate.anchor(state)
    dish, switch = _dish(t, anchor)
    r: dict[str, Any] = {"text": t, "dish": dish}
    if switch:
        r["switch"] = True
    if st := _stage(t, dish):
        r["stage"] = st
    if sy := _symptoms(t, dish):
        r["symptoms"] = sy
    cond = dict(cooking_tip.constraints(t))
    if dish and soup_tip.soup_dish(dish):
        cond.update({c: True for c in soup_tip._hits(soup_tip._COND, t)})
        if tried := soup_tip._hits(soup_tip._TRIED, t):
            r["tried"] = tried
    if cooking_tip.keeps_flour(t):
        cond["keep_flour"] = True
    if cond:
        r["cond"] = cond
    if dish and cooking_tip.pan_dish(dish) and (fa := cooking_tip.free_answer(t, {"dish": dish})):
        r["answers"] = {fa[0]: fa[1]}  # 원인 답('바로 지글지글'·'한동안 조용') — 기다리는 질문이 없어도 읽는다
    if dish and (h := cooking_tip.history(t, dish)):
        r["history"] = h
    ctx = dish_ctx.current(state)
    if ctx and (pt := dish_ctx.parse_turn(t, ctx)):
        r["inventory"] = [[kind, list(names), extra] for kind, names, extra in pt["changes"]]
        r["questions"] = [[k, n] for k, n in pt["questions"]]
        if pt["dont"]:
            r["prohibits"] = ["search"]
    elif dish_ctx._DONT.search(t):
        r["prohibits"] = ["search"]
    if cooking_tip.is_fix(t):
        r["correction"] = True
    if w := _WHEN.search(t):
        r["when"] = re.sub(r"\s+", " ", w.group(0)).strip()
    if pace := next((k for k, rx in _PACE if rx.search(t)), None):
        r["pace"] = pace
    if n := servings(t):
        r["servings"] = n
    req = []
    if kitchen_gate._SUMMARY.search(t) and len(t) <= 30:
        req.append("summary")
    if _RECIPE_REQ.search(t):
        req.append("recipe")
    if _BUY_LIST.search(t):
        req.append("buy_list")
    if _SEARCH_REQ.search(t) and "search" not in (r.get("prohibits") or []):
        req.append("search")
    if req:
        r["requests"] = req
    if not r.get("questions") and _QUESTION.search(t):
        r["questions"] = [["ask", None]]
    return r


def servings(text: str | None) -> int | None:
    """'2인분이야'·'둘이 먹을 거야'·'4명' → 인분 수 (1~20)."""
    t = text or ""
    if m := _SERVINGS.search(t):
        n = int(m.group(1))
        return n if 0 < n <= 20 else None
    return next((v for k, v in _SERVINGS_WORD.items() if k in t), None)


def plan_request(reading: dict) -> bool:
    """앞으로 만들 요리의 레시피·살 재료 부탁인가 — 증상·완성 단계가 없고, 계획 말이거나 '살 재료'를 부탁했을 때.
    '해물파전 레시피 알려줘'(계획 말 없음)는 레시피 경로가 그대로 받는다."""
    from app.services.recipe_chat.service import plausible_dish

    req = set(reading.get("requests") or [])
    return (
        bool(reading.get("dish"))
        and plausible_dish(reading["dish"])
        and not reading.get("symptoms")
        and reading.get("stage") in (None, "plan")
        and bool(req & {"recipe", "buy_list"})
        and (reading.get("stage") == "plan" or "buy_list" in req)
        and "search" not in req
    )
