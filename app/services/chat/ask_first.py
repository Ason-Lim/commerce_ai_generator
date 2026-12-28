"""상품과 함께 질문 하나를 먼저 — 선물 · 여럿이 먹는 식사 · 처음 사는 식품 · 메뉴 고르기 (2026-12-28 사용자 승인 1단계).

'한우를 선물하려고 해. 받는 분과 예산을 확인해서 좁혀 줘'에 상품만 바로 늘어놓고 묻지 않았다. '메뉴 세 가지'를 권한 뒤
'첫 번째 걸로 할게'라고 하면 '첫 번째'라는 상품을 찾았다.

- 질문은 한 번에 하나, 같은 질문은 한 대화에 한 번. 상품은 그대로 함께 보여 준다
- 이미 말한 것은 묻지 않고, '묻지 말고'·'알아서'라고 하면 묻지 않는다
- 버튼 글은 누르면 그대로 손님 말이 된다. 대화가 알아듣는 문장만 쓴다
- AI를 부르지 않는다
"""

from __future__ import annotations

import re

KEY = "ask_first"  # state 에 적는 이미 물은 것들
KEEP = 3  # 질문할 때 펼쳐 보이는 상품 수

_NO_ASK = re.compile(r"(?:묻|물어보|질문하)지\s*(?:말|마|않)|알아서|질문\s*없이")
_GIFT = re.compile(r"선물")
_NOT_GIFT = re.compile(r"선물\S*\s*(?:말고|아니|빼)|선물\s*(?:로\s*|을\s*)?(?:받|들어온)")
# 받는 분을 이미 말했거나(…께·한테·에게), 날 이름만으로 받는 분이 정해지는 때
_WHO = re.compile(
    r"[가-힣]{2,}(?:께|한테|에게)(?![가-힣])|부모님|어머니|아버지|엄마|아빠|시댁|처가|친정|장모|장인|할머니|할아버지|어르신|친구|동료|직장|회사|거래처"
    r"|상사|선생님|남편|아내|이웃|조카|수험생|어버이날|발렌타인|화이트데이|스승의"
)
_MEAL = re.compile(r"가족|식구|모임|손님|집들이|홈\s*파티|여럿이|다\s*같이|나눠\s*먹")
_PARTY = re.compile(r"모임|손님|집들이|파티|여럿이")
_COUNT = re.compile(
    r"\d+\s*(?:~\s*\d+\s*)?(?:명|인분|인용|인\s*가족|식구|분이)|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:명|식구|사람)"
    r"|둘이|셋이|넷이|혼자"
)
_FIRST = re.compile(
    r"처음\s*(?:사|먹|맛|접|드시|구매|도전|이라|이에|인데|이야|이니)|먹어\s*본\s*적\s*(?:이\s*)?없|안\s*먹어\s*봤"
)
_WHAT = re.compile(r"^(?P<food>[가-힣]{2,10}?)(?:이|가|은|는|이란|란)\s*(?:어떤|무슨)\s*(?:식품|음식|재료|맛)")
_MONEY = re.compile(r"\d[\d,]*\s*(?:천|만)?\s*원|[일이삼사오육칠팔구십]\s*만\s*원")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _prices(response: dict) -> list[float]:
    rows = [
        x
        for b in response.get("blocks") or []
        if b.get("type") == "product_list"
        for x in (b.get("data") or {}).get("items") or []
    ]
    return [p for x in rows if isinstance(x, dict) and isinstance(p := x.get("price"), (int, float)) and p > 0]


def _items(response: dict) -> list[dict]:
    for b in response.get("blocks") or []:
        if b.get("type") == "product_list":
            return [x for x in (b.get("data") or {}).get("items") or [] if isinstance(x, dict)]
    return []


def _food(state: dict) -> str:
    seen = state.get("seen") or [{}]
    return _t((state.get("want_food") or {}).get("food") or (seen[-1] or {}).get("query"))


def _budgets(prices: list[float]) -> list[str]:
    """보여 준 상품 가운데 하나라도 들어가는 예산만 — 누르면 0개가 되는 버튼을 주지 않는다."""
    low = min(prices) if prices else 0
    return [f"{n}만원 이하" for n in (3, 5, 10, 20, 30) if n * 10000 >= low][:3]


def question(text: str | None, state: dict, response: dict) -> dict | None:
    """{'kind', 'md', 'chips'} 또는 None — 이 답에 붙일 질문 하나."""
    t, asked = _t(text), state.get(KEY) or []
    stage = str(response.get("stage") or "")
    if not t or _NO_ASK.search(t) or any(b.get("type") == "clarify_form" for b in response.get("blocks") or []):
        return None
    food = _food(state)
    if stage == "fr_explain":
        named = _WHAT.match(t)
        food = food or (named["food"] if named else "")
        if food and "first_buy" not in asked and ("first" in asked or named or _FIRST.search(t)):
            return {"kind": "first_buy", "md": f"이제 **{food}** 상품을 볼까요?", "chips": [f"{food} 찾아줘"]}
        return None
    items = _items(response)
    if stage != "shopping" or not items:
        return None
    conds, who, talk = state.get("buy_conds") or {}, state.get("cond_who") or {}, state.get("talk_read") or {}
    gift = bool(_GIFT.search(t)) and not _NOT_GIFT.search(t)
    knows_who = bool(who.get("who") or _WHO.search(t))
    if gift and not knows_who and "gift_who" not in asked:
        return {
            "kind": "gift_who",
            "md": "**누구께 드리는 선물인가요?**",
            "chips": ["부모님께 드릴 선물이야", "직장 동료에게 드릴 선물이야", "친구에게 줄 선물이야"],
        }
    answering = asked[-1:] == ["gift_who"] and _WHO.search(t)
    if (gift or answering) and knows_who and "gift_budget" not in asked:
        known = conds.get("budget") or (state.get("brief") or {}).get("budget") or _MONEY.search(t)
        if not known and (chips := _budgets(_prices(response))):
            return {"kind": "gift_budget", "md": "**예산은 어느 정도로 생각하세요?**", "chips": chips}
    if gift or answering:
        return None
    if _MEAL.search(t) and "people" not in asked:
        if not (_COUNT.search(t) or talk.get("people") or conds.get("people") or conds.get("solo")):
            ns = (4, 6, 10) if _PARTY.search(t) else (2, 4, 6)
            return {"kind": "people", "md": "**몇 분이 드시나요?**", "chips": [f"{n}명이 먹을 거야" for n in ns]}
        return None
    if _FIRST.search(t) and food and "first" not in asked:
        return {
            "kind": "first",
            "md": f"**{food}**, 처음이시면 무엇부터 알려 드릴까요?",
            "chips": [f"{food} 어떤 맛인지 알려줘", f"{food} 고르는 법 알려줘", f"{food} 맛있게 먹는 법 알려줘"],
        }
    return None


def attach(response: dict, ask: dict, shortlist) -> dict:
    """질문과 버튼을 첫 상품 목록 바로 위에. 예산 안내·정렬 버튼은 뺀다 — 한 번에 하나만 묻는다."""
    from app.services.chat import blocks as B

    add = [B.text(ask["md"]), B.chips(ask["chips"])]
    blocks = list(response.get("blocks") or [])
    if not any(b.get("type") == "product_list" for b in blocks):
        return dict(response, blocks=blocks + add)
    blocks = [b for b in blocks if not (b.get("type") in ("text", "chips") and (b.get("data") or {}).get("refine"))]
    at = next(i for i, b in enumerate(blocks) if b.get("type") == "product_list")
    return dict(response, blocks=shortlist(blocks[:at] + add + blocks[at:], KEEP))


# ── '첫 번째 걸로 할게' — 방금 권한 메뉴를 순서로 짚는 말 ─────────────────────────────────────────────────────────────
_KO = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
_NTH = re.compile(
    r"^(?:그럼|그러면|음|네|응|좋아)?[\s,.]*(?:(?P<ko>첫|두|세|네|다섯)\s*번?\s*째|(?P<n>[1-5])\s*번(?:\s*째)?)\s*"
    r"(?P<what>거|것|걸|게|메뉴|요리)?\s*(?:으로|로|을|를|은|는|이|가)?\s*(?P<tail>.*)$"
)
_BUY = re.compile(r"상품|제품|살래|살게|사고|구매|주문|링크|판매처|가격|얼마|빼|말고")
_TAIL = re.compile(
    r"^(?:할게|할래|하자|해\s*줘|해\s*볼게|해\s*볼래|만들래|만들게|만들어\s*볼게|만들어\s*볼래|만드는\s*법|어떻게\s*만들어|레시피|알려\s*줘|보여\s*줘|골라\s*줘"
    r"|좋아|좋겠어|좋네|갈게|가자|부탁해|정할게|선택|요|주세요|[\s.!?~])*$"
)


def dish(text: str | None, state: dict) -> str | None:
    """바로 앞 답에서 권한 메뉴의 이름. 상품을 사겠다는 말이면 None (상품 순서로 읽는다)."""
    last = ((state.get("turns") or [{}])[-1] or {}).get("stage")
    names = (state.get("menu_plan") or {}).get("dishes") or []
    bought = (state.get("dish_purchase") or {}).get("dishes") or []
    t = _t(text)
    if last != "recipe_dish_purchase" or not names or not set(bought) <= set(names) or len(t) > 30 or _BUY.search(t):
        return None
    m = _NTH.match(t)
    if not m or not _TAIL.match(m["tail"]):
        return None
    if m["n"] and m["what"] not in ("메뉴", "요리") and not re.search(r"만들|만드는|레시피", m["tail"]):
        return None  # '1번'만으로는 상품 번호일 수 있다
    n = int(m["n"]) if m["n"] else _KO[m["ko"]]
    return names[n - 1] if n <= len(names) else None
