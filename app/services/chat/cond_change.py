"""이어지는 말에서 바뀐 조건만 고치고 나머지는 지킨다 — '예산만 올려줘'·'유과로 바꿔줘'·'아까 걸로 돌아가자' (2026-12-24 사용자 요청).

상품을 찾던 대화에서 조건이 여럿 쌓인 뒤 하나만 바꾸는 말을 새 검색어로 읽거나('되돌려줘' 검색) 못 알아들었다.
이번 말을 '바뀐 것' 목록(patches)으로 읽고, 그것만 고쳐 다시 찾는다.

    ask_budget  얼마로 올릴지 말하지 않은 예산      budget      물어본 뒤 들은 금액
    no_budget   예산을 풀기                         old_budget  앞서 말한 예산으로
    food        찾는 식품만 바꾸기                  who         드릴 분 바꾸기 (앞사람의 입맛은 비우고 예산은 둔다)
    allow       피하던 맛을 풀기                    again       조건 그대로 다시 찾기
    open        지금 이야기를 두고 다른 것 찾기     back        앞에 하던 이야기로
    undo        방금 바꾼 것 되돌리기               reset       모든 조건 지우기          show  조건 말해 주기

- 문장에 풀이하지 못한 말이 남으면 받지 않는다 (하던 길이 받는다). 짐작해서 조건을 바꾸지 않는다.
- 차례마다 조건을 적어 둔다(state['cond_hist']). 돌아갈 때 그때의 식품·예산·취향을 함께 편다.
- 빼 달라고 한 식품은 이야기를 옮겨도 그대로 뺀다. 푸는 것은 손님이 말할 때만이다.
AI 호출 없음.
"""

from __future__ import annotations

import re

HIST_MAX = 12
ASKED = "cond_ask_budget"
# 상품을 찾던 중에만 받는다 — 요리·간식 종류·요청서 대화는 저마다의 길이 조건을 고친다
_STAGES = ("shopping", "buy_", "consult_", "arrive_", "price_", "follow_unclear", "clarify_product", "out_fixed")
_STAGES += ("want_ask", "talk_", "cond_", "summary", "budget_no_base", "confirm_search", "item_taste", "list_", "pair_")

_WHO = (
    r"시부모님|부모님|어머니|아버지|할머니|할아버지|장모님|장인어른|엄마|아빠|친구|직장\s?동료|동료|선생님|상사|거래처"
    r"|남편|아내|조카|동생|언니|누나|오빠|이모|삼촌|고모"
)
_WHO_SAID = re.compile(rf"(?P<who>{_WHO})(?:께|한테|에게)?\s*(?:드릴|줄|보낼|선물)")
_DO = r"(?:\s*(?:줘|주세요|주라|봐|볼래|볼게|할래|할게|해))?[가-힣]{0,2}"
_FIND = r"(?:보여|찾아|추천|골라)[가-힣]{0,2}"
_MONEY = r"(?:예산|가격|금액)"

_OPEN = re.compile(
    r"^(?P<it>그건|이건|그거|이거|그\s*얘기는|그\s*이야기는|[가-힣]{1,8}(?:은|는))\s*(?:잠깐|잠시|일단|우선)?\s*"
    r"(?:두고|놔두고|놔\s*두고|접어\s*두고|미뤄\s*두고|제쳐\s*두고|보류하고)[,.\s]+(?P<rest>.{4,})$"
)
_OLD_BUDGET = re.compile(
    rf"(?:아까|처음|이전|원래|전에?)\s*(?:말한\s*)?{_MONEY}\S?으로\s*(?:다시\s*)?(?:되돌려|돌려|돌아가|바꿔|맞춰|할게|할래|해|가자){_DO}"
)
_BACK = re.compile(
    r"(?P<mark>(?:아까|앞에서|앞에|처음에?|다시|원래|먼저)\s*)?(?:(?:보던|말한|본|찾던|하던)\s*)?"
    r"(?P<to>[가-힣]{1,10}?)\s*(?:얘기|이야기|쪽)?(?:으로|로)\s*(?P<again>다시\s*)?(?P<go>되?돌아가|되?돌아갈|가자|갈래|이어\s*가)[가-힣]{0,3}"
)
_NO_BUDGET = re.compile(
    rf"{_MONEY}(?:\s*(?:조건|제한))?\S{{0,2}}\s*(?:이제\s*|그냥\s*)?(?:상관\s*없|신경\s*(?:쓰지|안)|안\s*봐도|없던|없애|풀어|빼|취소|무제한)[가-힣]*"
    r"(?:\s*(?:걸로|마|말고|써도|돼|해|줘|주세요)[가-힣]{0,2})*"
)
_MOVE_BUDGET = re.compile(
    rf"{_MONEY}(?:만|은|을|도)?\s*(?:좀\s*|조금\s*|약간\s*|살짝\s*)?(?:더\s*)?"
    r"(?P<way>올려|올릴|올리|늘려|늘릴|높여|높일|내려|내릴|줄여|줄일|낮춰|낮출)[가-힣]{0,3}(?:\s*(?:돼|되|괜찮|줘|주세요|볼까|있)[가-힣]{0,3})*"
)
_TO_WHO = re.compile(
    rf"(?P<who>{_WHO})(?:께|한테|에게)?\s*(?:(?:드릴|줄|보낼)\s*)?(?:거|것|걸|선물|용)?(?:으로|로)\s*(?:바꿀|바꿔|변경|할래|할게|볼게|볼래){_DO}"
)
_ALLOW = {
    "too_sweet": r"(?:단\s*맛|단\s*(?:거|것|건)|달달한\s*(?:거|것|건)|달콤한\s*(?:거|것|건))",
    "spicy": r"(?:매운\s*맛|매운\s*(?:거|것|건))",
    "greasy": r"(?:느끼한|기름진)\s*(?:거|것|건)",
}
_ALLOW_TAIL = (
    r"(?:은|는|도|이)?\s*(?:조금|약간|좀|살짝)?(?:은|만)?\s*(?:있어도|들어가도|들어\s*있어도|이어도|이라도)?\s*"
    r"(?:이제\s*)?(?:돼|되|괜찮|상관\s*없)[가-힣]*"
)
_ALLOW_SHORT = {
    "too_sweet": r"(?:좀\s*|조금\s*)?달아도\s*(?:돼|되|괜찮|상관\s*없)[가-힣]*",
    "spicy": r"(?:좀\s*|조금\s*)?매워도\s*(?:돼|되|괜찮|상관\s*없)[가-힣]*",
}
_RESET = re.compile(
    r"(?:지금까지\s*)?(?:말한\s*)?조건\S{0,2}\s*(?:(?:싹|다|전부|모두)\s*)+(?:지우|지워|빼|취소|초기화|풀|없애|리셋)[가-힣]*(?:\s*(?:줘|주세요|해))?"
    r"|조건\S{0,2}\s*(?:초기화|리셋)[가-힣]*(?:\s*(?:줘|주세요))?"
)
_UNDO = re.compile(
    r"(?:방금|직전|마지막)(?:에)?\s*(?:말한|바꾼|추가한|더한)?\s*(?:조건|거|건|것)?\S?\s*(?:취소|없던|되돌려|무시|빼)[가-힣]*"
    r"(?:\s*(?:걸로|줘|주세요|해)[가-힣]{0,2})*"
)
_SHOW = re.compile(
    r"^(?:지금까지|여태|지금)?\s*(?:말한\s*|내\s*)?조건\S{0,2}\s*(?:좀\s*)?(?:다시\s*)?(?:말해|알려|읊어|불러|요약해)\s*(?:줘|주세요|봐)?[.!?]*$"
)
_AGAIN = re.compile(
    rf"(?:앞에서\s*|아까\s*)?(?:(?:빼자고|빼라고|말)\s*한\s*)?조건\S{{0,2}}\s*(?:다시\s*)?(?:적용|반영)[가-힣]*(?:\s*(?:다시\s*)?{_FIND})?{_DO}"
    rf"|(?:그|같은|지금|이|아까)\s*조건(?:으로|대로|\s*그대로)\s*(?:다시\s*)?{_FIND}{_DO}"
)
_DROP = re.compile(r"치아라|치워|아웃|패스")
_KEEP = re.compile(
    rf"(?:다른\s*|나머지\s*)?(?:조건|{_MONEY}|건|거)?\S?\s*그대로\s*(?:두고|유지하고|하고|두고서)?"
    rf"|(?:같은|그|아까|아까\s*말한|말한)\s*(?:조건|{_MONEY})(?:으로|에서|대로)?(?:\s*안(?:에서|으로))?"
)
_SWAP = re.compile(
    rf"(?P<food>[가-힣]+?(?:\s[가-힣]+?)?)(?:으로|로)\s*(?:다시\s*)?(?:바꿔|바꿀|변경|할래|할게|볼게|볼래|갈래|{_FIND}){_DO}"
)
_FIND_FOOD = re.compile(rf"(?P<food>[가-힣]+(?:\s[가-힣]+)?)(?:을|를|도)?\s*{_FIND}{_DO}")
_MARK = re.compile(
    r"(?P<m>무가당|무설탕|저당|국내산|유기농|개별\s?포장|냉동|냉장)(?:으로만|으로|로|인\s*걸로|인\s*거)?(?![가-힣])"
)
_NOT_FOOD = re.compile(
    r"^(?:무가당|무설탕|저당|국내산|국산|수입산|유기농|개별\s?포장|냉동|냉장|소포장|소량|대용량|묶음|낱개|선물|세트|배송|로켓|직구|최저가|가격|예산|조건"
    r"|간단|저녁|아침|점심|혼자|다른|이거|그거|저거|이걸|그걸|저걸|하나|둘|처음|나중|번째|상품|제품|후보|식품|종류|맛|쪽)"
)
# 식품 표에 없는 이름('유과'·'프레첼')도 '…로 바꿔줘'면 받는다 — 보기 방식·순서·꾸밈말은 아니다
_NOT_NEW = re.compile(
    r"(?:표|사진|카드|그림|글|순|순서|번|번째|링크|한눈|목록|버전|거|것|걸|기준|위주|정도|대신|방식|방법|단위|개|병|봉|팩|박스|쪽|곳|데|용|대|원|은|는|한|운|른|린|간|던|이하|이내|안|밖|식)$"
    r"|^(?:바로|따로|새로|별로|서로|진짜|정말|제대로|그대로|이대로|마음|요즘|인기|리뷰|후기|평점|검색|추천|비교|정리|선택|결정|주문|구매|한국어|영어|일본어|중국어)|배송|레시피|브랜드|가게|매장"
)
_ONE_FOOD = {"떡", "엿", "김", "빵", "죽", "차", "잼"}
_LEAD_IN = re.compile(
    r"^(?:(?:아니|아냐|음|아|어|그럼|그러면|근데|그런데|그냥|이제|이번엔|이번에는|그리고|역시|생각해\s*보니(?:까)?)[\s,]+)+"
)
_SMALL = re.compile(
    r"(?:^|\s)(?:좀|더|그냥|이제|다시|만|은|는|도|줘|주세요|요|그럼|그리고|근데|처음부터|찾아|보여|봐줘|볼게|볼래|해줘|피하고|피해|피하자|피할래|한|건|것|거|걸)(?=\s|$)"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _flat(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "")


def _same(a: str | None, b: str | None) -> bool:
    a, b = _flat(a), _flat(b)
    return bool(a and b) and (a in b or b in a)


def _is_food(name: str) -> bool:
    from app.services.chat import search_gate, taste_pref, want_food

    if name in _ONE_FOOD:
        return True
    if _NOT_FOOD.match(name) or name.endswith("배송") or taste_pref.read(name) or want_food._TASTY.match(name):
        return False
    last = name.split()[-1]
    return last in want_food._GENERIC or bool(last in _ONE_FOOD or search_gate.known_food(last))


def _is_new_name(name: str) -> bool:
    """표에 없지만 식품 이름일 수 있는 한 낱말."""
    from app.services.chat import search_gate, taste_pref, want_food

    head = name.split()[0]
    if " " in name and (_is_new_name(head) or _is_food(head)) and head not in want_food._NOT_NAME:  # '사골 곰탕'
        return _is_new_name(name.split()[-1])
    return bool(re.fullmatch(r"[가-힣]{2,6}", name)) and not (
        _NOT_FOOD.match(name)
        or _NOT_NEW.search(name)
        or search_gate._meta_word(name)
        or taste_pref.read(name)
        or want_food._TASTY.match(name)
        or re.fullmatch(_WHO, name)
    )


def clean_name(food: str) -> str:
    """기억할 식품 이름 — '젤리로' → 젤리 · '밀키트 봐줘 2인분' → 밀키트 · '약과 쪽이 궁금해' → 약과."""
    t = re.sub(
        r"\s*쪽\S*\s+궁금\S*|\s*\d+\s*인분\S*|\s*(?:봐|보여|찾아|추천해)\s?(?:줘|주세요)", "", food or ""
    ).strip()
    if (m := re.fullmatch(r"(?P<w>[가-힣\s]+?)(?:으로|로)", t)) and _is_food(m["w"]):
        t = m["w"]
    return t or food


def asked_name(text: str | None, query: str | None) -> bool:
    """손님이 바로 '○○ 찾아줘'라고 한 이름인가 — 식품 표에 없어도('시리얼') 찾던 식품으로 적는다."""
    q = _t(query)
    said = re.sub(r"\s+(?:이하|이내|정도|안쪽|안|아래|까지|미만)[가-힣]{0,2}(?=\s)", " ", _budget_off(_t(text)))
    return _is_new_name(q) and bool(re.search(rf"{re.escape(q)}(?:을|를|도)?\s*(?:좀\s*|하나\s*)?{_FIND}", said))


def told_food(text: str | None) -> str | None:
    """'한과는 4만 원까지 볼게' — 찾아 달라는 말 대신 '볼게'라고 한 식품."""
    m = re.search(r"(?P<w>[가-힣]{1,8})(?:은|는)\s.*(?:볼게|볼래|살게|살래)", _t(text))
    return m["w"] if m and _is_food(m["w"]) else None


# ── 지금 조건 ──────────────────────────────────────────────────────────────────────────────────────────────────────
def food_of(state: dict | None) -> str | None:
    """지금 찾는 식품 — 상품이 없었어도 찾던 이름이 먼저다."""
    s = state or {}
    if name := (s.get("want_food") or {}).get("food"):
        return name
    seen = s.get("seen") or []
    return (seen[-1] or {}).get("query") if seen else None


def taste_of(state: dict | None) -> dict:
    """지금 찾는 식품의 맛·식감 — 두 곳(want_food · buy_conds.item)에 적힌 것을 합친다."""
    from app.services.chat import item_talk, taste_pref

    s = state or {}
    item = {k: v for k, v in item_talk.conds(s).items() if k != "food"}
    mine = (s.get("want_food") or {}).get("taste") or {}
    return taste_pref.merge(item, mine) if item else dict(mine)


def _conds(state: dict) -> dict:
    return {k: v for k, v in (state.get("buy_conds") or {}).items() if k != "said" and not k.startswith("_")}


TALK = ("avoid", "keep", "place", "people", "kinds", "named", "hide")  # 첫 문장 읽기 시험판이 적은 것 (first_read.py)


def snapshot(state: dict) -> dict:
    """돌아올 수 있게 적어 둘 한 장 — 식품 · 구매 조건 · 취향 · 드릴 분. 손님 말은 담지 않는다."""
    want = state.get("want_food") or {}
    who = state.get("cond_who") or {}
    snap = {
        "food": food_of(state),
        "conds": _conds(state),
        "taste": taste_of(state),
        "feel": want.get("feel"),
        "who": who.get("who"),
    }
    snap |= {"marks": want.get("marks"), "gift": who.get("gift")}
    snap["talk"] = {k: v for k in TALK if (v := (state.get("talk_read") or {}).get(k))}
    return {k: v for k, v in snap.items() if v}


def note_who(state: dict, text: str) -> dict:
    """드릴 분과 선물이라는 것을 적는다. 바꾸거나 돌아가자는 말은 read 가 읽는다."""
    t = _t(text)
    if _TO_WHO.search(t) or _BACK.search(t) or _OPEN.match(t):
        return state
    if m := _WHO_SAID.search(t):
        return dict(state, cond_who={"who": _t(m["who"]), "gift": "선물" in t or "드릴" in t})
    if "선물" in t and not re.search(r"선물\S*\s*(?:\S+\s*)?(?:말고|빼)", t):
        return dict(state, cond_who=dict(state.get("cond_who") or {}, gift=True))
    return state


def record(state: dict, stage: str) -> dict:
    """차례를 적을 때(_log_turn) — 조건이 바뀌었으면 한 장 남긴다."""
    if not str(stage or "").startswith(_STAGES):
        return state
    out = dict(state)
    hist = list(out.get("cond_hist") or [])
    q = ((out.get("seen") or [{}])[-1] or {}).get("query")
    want = (out.get("want_food") or {}).get("food")
    if str(stage).startswith("shopping") and q and q != out.get("cond_seen") and want and not _same(want, q):
        out["want_food"] = {"food": q, "taste": {}}  # 새로 보여 준 식품이 지금 찾는 식품이다
    if q:
        out["cond_seen"] = q
    snap = snapshot(out)
    if snap.get("food") or snap.get("conds"):
        if not hist or hist[-1] != snap:
            rows = [*hist, snap]
            while len(rows) > HIST_MAX:  # 같은 식품의 옛 장부터 버린다 — 긴 대화에서 앞 식품으로 돌아갈 수 있게
                foods = [h.get("food") for h in rows]
                rows.pop(next((i for i, f in enumerate(foods[:-2]) if f in foods[i + 1 :]), 0))
            out["cond_hist"] = rows
    return out


# ── 읽기 ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def ready(state: dict | None) -> bool:
    """상품을 찾던 대화이고, 바꿀 조건이나 식품이 있나."""
    s = state or {}
    last = str(((s.get("turns") or [{}])[-1] or {}).get("stage") or "")
    return last.startswith(_STAGES) and bool(s.get("cond_hist"))


def _avoids(state: dict) -> set[str]:
    c = state.get("buy_conds") or {}
    out = set(taste_of(state).get("avoid") or [])
    out |= {"spicy"} if c.get("not_hot") or _follow_out(state, "매운 것") else set()
    return out | ({"too_sweet"} if c.get("not_sweet") else set())


def _follow_out(state: dict, word: str) -> bool:
    return any(
        x.get("kind") == "exclude" and x.get("word") == word for x in (state.get("followup") or {}).get("conds") or []
    )


def find_back(state: dict, to: str) -> dict | None:
    """돌아갈 이야기 — 이름을 말했으면 그 식품(선물·드릴 분), '아까 걸로'면 지금과 다른 바로 앞 식품."""
    hist, now = list(state.get("cond_hist") or []), food_of(state)
    past = [h for h in reversed(hist) if _flat(h.get("food")) != _flat(now)]
    if re.fullmatch(r"거|걸|것|그거|그걸|이전|전|보던\s*거|처음|앞", to):
        return past[-1] if to == "처음" and past else past[0] if past else None
    if to == "선물":
        return next((h for h in past if h.get("gift")), None)
    if hit := next((h for h in past if _same(h.get("food"), to) or h.get("who") == to), None):
        return hit
    from app.services.chat import first_read

    if to in (
        "고기",
        "과일",
        "채소",
        "야채",
        "해산물",
        "수산물",
        "간식",
    ):  # '다시 고기로 돌아가서' — 갈래가 같은 앞 식품 (2026-12-30)
        g = {"야채": "채소", "해산물": "수산물"}.get(to, to)
        return next((h for h in past if h.get("food") and first_read.group_of(h["food"]) == g), None)
    return None


def _amount(t: str) -> bool:
    from app.services.chat.budget import parse_budget

    b = parse_budget(t)
    return bool(b and b.get("max") and not b.get("none"))


def _nothing_left(t: str) -> bool:
    """풀이한 말을 떼고 남은 것이 이음말뿐인가."""
    from app.services.chat import search_gate, want_food

    t = _SMALL.sub(" ", _SMALL.sub(" ", re.sub(r"[.,!?~…]", " ", t)))
    if want_food.leftover(t):
        return False
    return not any(w not in want_food._NOT_NAME and search_gate._food(w) for w in re.findall(r"[가-힣]{2,}", t))


def read(text: str | None, state: dict) -> dict | None:
    """{'ops': {이름: 값}, 'out': [뺄 식품], 'taste': 더한 취향, 'rest': 새 이야기}. 받지 않는 말이면 None."""
    from app.services.chat import taste_pref, want_food

    t = re.sub(r"(?<=\d),(?=\d{3})", "", _LEAD_IN.sub("", _t(text)))
    if not 2 <= len(t) <= 70 or not ready(state):
        return None
    now = food_of(state)
    asked = str((state["turns"][-1] or {}).get("stage")) == ASKED
    if asked and _amount(t) and _nothing_left(_budget_off(t)):
        return {"ops": {"budget": True}, "out": [], "taste": {}}
    if (m := _OPEN.match(t)) and (re.match(r"그|이", m["it"]) or _same(now, re.sub(r"[은는]$", "", m["it"]))):
        return {"ops": {"open": True}, "out": [], "taste": {}, "rest": m["rest"]}
    if _SHOW.match(t):
        return {"ops": {"show": True}, "out": [], "taste": {}}
    ops: dict = {}

    def take(rx: re.Pattern | str, name: str, value=True) -> None:
        nonlocal t
        if m := re.search(rx, t):
            ops[name] = value(m) if callable(value) else value
            t = f"{t[: m.start()]} {t[m.end() :]}"

    if not _amount(t):
        take(_UNDO, "undo")
    take(_RESET, "reset")
    take(_OLD_BUDGET, "old_budget")
    if (m := _BACK.search(t)) and (m["mark"] or m["again"] or "돌아" in m["go"]):
        take(_BACK, "back", lambda m: m["to"])
    if not _amount(t):
        take(_NO_BUDGET, "no_budget")
        take(_MOVE_BUDGET, "ask_budget", lambda m: "down" if m["way"][0] in "내줄낮" else "up")
    take(_TO_WHO, "who", lambda m: _t(m["who"]))
    allow = []
    for key in _avoids(state):
        for rx in (_ALLOW.get(key, "(?!)") + _ALLOW_TAIL, _ALLOW_SHORT.get(key, "(?!)")):
            if m := re.search(rx, t):
                allow.append(key)
                t = f"{t[: m.start()]} {t[m.end() :]}"
    if allow:
        ops["allow"] = allow
    for x in (state.get("want_food") or {}).get("marks") or []:
        take(rf"{x}\s*(?:이\s*|은\s*)?(?:아니어도|안\s*돼도|없어도|상관)\s*(?:돼|되|괜찮|없)[가-힣]*", "unmark", x)
    take(_AGAIN, "again")
    kept = bool(_KEEP.search(t))
    out, t = want_food.split(_KEEP.sub(" ", t))
    for rx in (_SWAP, _FIND_FOOD) if kept else (_SWAP,):
        if "food" not in ops and (m := rx.search(t)):
            tries = (m["food"], m["food"].split()[-1])
            name = next((n for n in tries if _is_food(n)), None) or (
                tries[0] if rx is _SWAP and _is_new_name(tries[0]) else None
            )
            if name and _flat(name) != _flat(now):
                ops["food"] = name
                t = f"{t[: m.start('food')]}{m['food'][: -len(name)]} {t[m.end() :]}"
    if (
        not ops and now and _amount(t) and (out or taste_pref.read(t))
    ):  # '새우는 빼고 예산은 만 원 더 올려줘' — 둘 다 고친다
        ops["budget"] = True
    if not ops and now and (out or taste_pref.read(t)) and _DROP.search(_t(text)):  # '매운 거는 치아라'
        ops["again"] = True
    more = _amount(t) or bool(out) or bool(taste_pref.read(t))
    if (
        now and more and "food" not in ops and (m := _MARK.search(t))
    ):  # '만 원 이하로 무가당으로' — 앞 식품에 붙이는 표기
        ops["mark"] = _t(m["m"])
        t = f"{t[: m.start()]} {t[m.end() :]}"
    if not ops or (set(ops) & {"undo", "reset", "back"} and not _nothing_left(_budget_off(t))):
        return None
    if re.search(r"[?？]", _t(text)) or not _nothing_left(_budget_off(t)):
        return None
    taste = {k: v for k, v in (taste_pref.read(t) or {}).items() if k in ("want", "avoid", "strong", "weak", "prefer")}
    return {"ops": ops, "out": out, "taste": taste}


def _budget_off(t: str) -> str:
    from app.services.chat import want_food

    t = re.sub(
        r"(?:넘지|넘기지)\s*(?:는\s*)?(?:않|마|말)[가-힣]*|넘으면\s*안\s*(?:돼|되)[가-힣]*",
        " ",
        want_food._BUDGET.sub(" ", t),
    )
    return re.sub(r"(?<![가-힣])(?:올려|올릴|늘려|늘릴|높여|내려|내릴|줄여|줄일|낮춰)[가-힣]{0,2}", " ", t)


# ── 고치기 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def apply(state: dict, got: dict, text: str) -> tuple[dict, list[str]]:
    """바뀐 것만 고친 새 state 와, 무엇을 고쳤는지 한 문장씩."""
    from app.services.chat import cond_state, taste_pref
    from app.services.chat.query_norm import ro

    ops, said = got["ops"], []
    # 보던 목록에 건 '빼기'는 다시 찾으면 사라진다 — 대화의 조건으로 옮긴다
    conds, taste, want = dict(state.get("buy_conds") or {}), taste_of(state), dict(state.get("want_food") or {})
    food, who = food_of(state), dict(state.get("cond_who") or {})
    hist = list(state.get("cond_hist") or [])
    words = [
        x["word"]
        for x in (state.get("followup") or {}).get("conds") or []
        if x.get("kind") == "exclude" and x.get("word")
    ]
    if "매운 것" in words:
        conds["not_hot"] = True
    _more_out(conds, [w for w in words if w != "매운 것"])
    marks, feel = list(want.get("marks") or []), list(want.get("feel") or [])
    talk = state.get("talk_read")

    def spread(snap: dict, keep_out: bool) -> None:
        nonlocal conds, taste, food, who, marks, feel, talk
        if talk is not None or snap.get("talk"):
            talk = {k: v for k, v in (talk or {}).items() if k not in TALK} | dict(snap.get("talk") or {})
        was = list(conds.get("out") or [])
        said_before = conds.get("said")
        conds = dict(snap.get("conds") or {})
        if keep_out:
            _more_out(conds, was)
        if said_before:
            conds["said"] = said_before
        taste, food, marks = dict(snap.get("taste") or {}), snap.get("food"), list(snap.get("marks") or [])
        feel = list(snap.get("feel") or [])
        who = {k: snap[k] for k in ("who", "gift") if snap.get(k)}

    if "undo" in ops:
        now_food = food
        spread(hist[-2] if len(hist) > 1 else {"food": food}, keep_out=False)
        food = food or now_food
        hist = hist[:-1]
        said.append(
            "방금 말씀하신 것을 취소하고 **그 앞의 조건**으로 돌려놓았어요."
            if len(hist)
            else "방금 말씀하신 **조건을 지웠어요.**"
        )
    if "reset" in ops:
        spread({"food": food}, keep_out=False)
        hist = []
        said.append("앞에서 말씀하신 **조건을 모두 지웠어요.**")
    if freed := [w for w in (state.get("buy_conds") or {}).get("out") or [] if w not in (conds.get("out") or [])]:
        said.append(f"빼 달라고 하셨던 **{'·'.join(freed)}**도 다시 함께 볼게요.")
    if "back" in ops:
        snap = find_back(state, ops["back"]) or {}
        spread(snap, keep_out=True)
        conds = dict(cond_state.remember({"buy_conds": conds}, text)["buy_conds"])
        said.append(f"{f'**{food}**' if food else '앞의'} 이야기로 돌아왔어요. 그때 말씀하신 조건을 다시 폈어요.")
    if "who" in ops:
        had = bool(taste or conds.get("not_sweet") or conds.get("not_hot"))
        old = who.get("who")
        who = {"who": ops["who"], "gift": True}
        if old != ops["who"]:  # 앞사람의 입맛은 새 사람에게 옮기지 않는다
            taste, feel = {}, []
            for k in ("not_sweet", "not_hot", "item", "trial", "solo", "low_sodium"):
                conds.pop(k, None)
        said.append(
            f"**{ops['who']}** 선물로 바꿨어요."
            + (" 앞에 말씀하신 맛 취향은 비웠어요." if had and old != ops["who"] else "")
        )
    if "food" in ops:
        food = ops["food"]
        said.append(f"찾는 것만 **{food}**{ro(food)} 바꿨어요.")
    if "old_budget" in ops:
        cur = conds.get("budget")
        old = next((c for h in reversed(hist) if (c := h.get("conds") or {}).get("budget") not in (None, cur)), {})
        if old:
            conds["budget"] = old["budget"]
            said.append(f"예산을 앞서 말씀하신 **{old['budget']}**{ro(old['budget'])} 되돌렸어요.")
    if "no_budget" in ops:
        for k in ("budget", "budget_prev", "budget_total", "with_ship", "unit_cap"):
            conds.pop(k, None)
        said.append("**예산 조건**을 풀었어요.")
    if "budget" in ops and conds.get("budget"):
        conds["budget"] = conds["budget"].replace(" 정도", " 이하")
        only = "을" if got["out"] or got["taste"] else "만"
        said.append(f"예산{only} **{conds['budget']}**{ro(conds['budget'])} 바꿨어요.")
    for key in ops.get("allow") or []:
        taste = {k: v for k, x in taste.items() if (v := [y for y in x if y != key] if isinstance(x, list) else x)}
        conds.pop({"too_sweet": "not_sweet", "spicy": "not_hot"}.get(key, ""), None)
        said.append(f"**{taste_pref.AVOIDS[key]['label'].removeprefix('너무 ')}** 피하기는 풀었어요.")
    if "unmark" in ops:
        marks = [m for m in marks if m != ops["unmark"]]
        said.append(f"**{ops['unmark']}** 조건은 풀었어요.")
    if "mark" in ops:
        marks = list(dict.fromkeys([*marks, ops["mark"]]))
        said.append(f"**{ops['mark']}** 조건을 더했어요.")
    if got["out"]:
        _more_out(conds, got["out"])
        said.append(f"**{'·'.join(got['out'])}** 빼기를 더했어요.")
    if got["taste"]:
        taste = taste_pref.merge(taste, got["taste"])
        said.append(f"**{taste_pref.label(got['taste'])}** 조건을 더했어요.")
    conds.pop("item", None)  # 맛은 want_food 한 곳에
    new = dict(state, buy_conds=conds, cond_who=who or None, cond_hist=hist, followup=None, pending=None)
    new["want_food"] = {
        k: v
        for k, v in {"food": food, "taste": taste, "feel": feel, "marks": marks}.items()
        if v or k in ("food", "taste")
    }
    if talk is not None:
        new["talk_read"] = talk
    return new, said


def _more_out(conds: dict, words: list[str]) -> None:
    if words:
        conds["out"] = list(dict.fromkeys([*(conds.get("out") or []), *words]))[-12:]


def shelve(state: dict) -> dict:
    """지금 이야기를 두고 새 이야기를 연 state — 사람에 대한 조건과 빼 달라고 한 식품만 함께 간다."""
    from app.services.chat import topics

    c = state.get("buy_conds") or {}
    keep = {k: c[k] for k in (*topics.SHARED, "out") if c.get(k)}
    return dict(state, buy_conds=keep, want_food=None, cond_who=None, followup=None, pending=None)


# ── 답 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def lines(state: dict) -> list[str]:
    from app.services.chat import cond_state

    return cond_state.lines(state, with_food=False)


def lead(state: dict, said: list[str]) -> str:
    now = lines(state)
    head = " ".join(said) or "말씀하신 조건 그대로 다시 찾아봤어요."
    md = head + (f"\n\n지금 조건: {' · '.join(now)}" if now else "\n\n지금은 따로 정한 조건이 없어요.")
    return md + ("\n\n맛과 식감은 상품명에 적힌 것만 볼 수 있어요." if taste_of(state) else "")


def ask_budget(state: dict, way: str) -> tuple[str, list[str]]:
    """얼마로 바꿀지 묻는 말과 누를 말."""
    from app.services.chat import consult
    from app.services.chat.budget import _man

    cap = consult.cap_of(state.get("buy_conds") or {})
    if not cap:
        return "아직 정해 둔 예산이 없어요. **얼마까지** 쓰실지 말씀해 주시면 그 안에서 볼게요.", []
    step = 5_000 if cap < 20_000 else 10_000 if cap < 100_000 else 50_000
    tops = [cap + step, cap + step * 2] if way == "up" else [x for x in (cap - step, cap - step * 2) if x >= 3_000]
    rest = [x for x in lines(state) if "예산" not in x]
    keep = f" 나머지 조건({' · '.join(rest)})은 그대로 둘게요." if rest else ""
    word = "올릴까요" if way == "up" else "내릴까요"
    return f"지금 예산은 **{_man(cap)}**까지예요. **얼마까지** {word}?{keep}", [f"{_man(x)}까지" for x in tops]


def show_md(state: dict) -> str:
    from app.services.chat import cond_state

    rows = cond_state.lines(state)
    if not rows:
        return "아직 따로 말씀하신 조건은 없어요."
    return (
        "**지금 조건 정리**\n"
        + "\n".join(f"- {x}" for x in rows)
        + "\n\n바꿀 것만 말씀해 주시면 나머지는 그대로 둘게요."
    )
