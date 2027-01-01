"""첫 답에서 하나만 묻고, 고른 답으로 추천을 바꾼다 (2026-12-28 사용자 '고객과 대화해서 상품 선택을 유도할 수 있는 대화가 중요').

무엇이 잘못됐나 (첫 화면 카드 여섯 문장을 실제 사이트에서 두 번씩 물어봄)
- '받는 분과 예산을 확인해서 좁혀 줘'·'인원을 확인해 줘'라고 해도 묻지 않고 상품만 네 개 보였다.
- '부모님께 드릴 거야'·'곁들임도 알려줘'·'첫 번째 걸로 할게'를 알아듣지 못했다.

원칙
- 질문은 한 번에 하나, 버튼과 함께. 상품도 세 개까지 같이 보여 준다 — 답하지 않아도 고를 수 있게.
- 답이 추천을 바꿀 수 있을 때만 묻는다. 인분 표기가 없는 상품뿐이면 몇 명인지 묻지 않는다.
- 상품명에 적힌 것만 근거로 쓴다. 받는 분이 좋아할지, 포장이 어떤지는 모른다고 말한다.
- 같은 식품으로 같은 것을 두 번 묻지 않는다. 새 검색·AI 호출 없음 (보던 상품에서 다시 고른다).
상태: state['ask1'] = {kind: gift·family·first, food, step, who, mark} · state['listed'] = 방금 보여 준 메뉴 이름
"""

from __future__ import annotations

import re

from app.services.chat import gift_talk, kit_compare, kit_first
from app.services.trends import use_pick

_NO_ASK = re.compile(r"(?:묻|물어보|질문하)지\s*(?:말|마|않)|알아서|질문\s*없이")
SHOW = 3  # 묻는 답에 함께 보여 줄 상품 수

# ── 받는 분 ──────────────────────────────────────────────────────────────────────────────────────────────────────
WHO = {
    "부모님": r"시?부모님|어머니|아버지|엄마|아빠|할머니|할아버지|장모님?|장인어른|시?어머님|시?아버님",
    "어른": r"집안\s*어른|어르신|어른",
    "직장": r"(?:직장|회사)\s*(?:동료|상사|사람|분)?(?:들)?|동료(?:들)?|상사|거래처|사무실",
    "친구": r"친구(?:들)?|지인",
}
_WHO_ANY = "|".join(WHO.values())
WHO_CHIPS = ["부모님", "직장", "친구"]
TO = {"부모님": "부모님께 드릴", "어른": "어른께 드릴", "직장": "직장 분께 드릴", "친구": "친구에게 줄"}
_FOR = re.compile(rf"(?<![가-힣])(?:{_WHO_ANY})(?:\s*분)?(?:들)?(?:께|한테|에게)\s*(?:(?:드릴|드리는|보낼|보내는|줄|주는|선물할)(?![가-힣])\s*)?")
_AS_GIFT = re.compile(r"(?<![가-힣])(?:(?:설날?|추석|명절|생일|새해|연말|감사)\s*)?선물(?:로|용으로)\s*(?:드릴|보낼|줄|할|좋은)(?![가-힣])\s*")
_WHO_ANSWER = re.compile(
    rf"^(?:음|아|네|응)?[\s,]*(?P<w>{_WHO_ANY})(?:\s*분)?(?:들)?(?:께|한테|에게|이랑|이|가)?\s*(?:드릴|드리려고|드려|보낼|보내려고|줄|주려고|선물할|선물)?"
    r"\s*(?:거|것|건데|예정|선물)?\s*(?:야|이야|예요|이에요|에요|요|입니다|이요|로|으로)?\s*(?:할게|할래|생각)?\S{0,2}$"
)
_FAMILY_MEAL = re.compile(r"^\s*(?P<food>[가-힣]{2,10}?)(?:으로|로)\s+(?:온\s*)?가족\s*(?:식사|저녁|한\s*끼)\S*\s*(?:준비\S*|하려\S*|먹으려\S*)?\s*")
_GIFT = re.compile(r"선물")
_NOT_GIFT = re.compile(r"선물\s*(?:받|들어\s*온|말고|빼)|나(?:한테|에게)\s*(?:주는\s*)?선물|레시피|만드는\s*법|뜻|차이")
_ELDER = "드시기 편한 크기인지, 냉장·냉동 보관할 자리가 있는지"
CHECK = {
    "부모님": _ELDER,
    "어른": _ELDER,
    "직장": "나눠 드리기 쉬운 개별 포장인지, 받는 곳에서 냉장·냉동 보관이 되는지",
    "친구": "혼자 드시기에 많지 않은 양인지",
}
_EACH = re.compile(r"개별\s*포장|낱개\s*포장|소포장|\d+\s*(?:봉|팩|포|스틱)(?![가-힣])")
LIGHT_G = 1000
LADDER = (20000, 30000, 50000, 100000, 150000, 200000, 300000)

# ── 처음 사는 식품 ───────────────────────────────────────────────────────────────────────────────────────────────
_FIRST = re.compile(r"(?:처음|첨)\s*(?:으로\s*)?(?:사|먹|구매|주문|접|요리|해)\S*|(?:사|먹어)\s*본\s*적\S*\s*없|안\s*(?:사|먹어)\s*봤")
# 여러 번 사 본 분·용도로 고르려는 분 — 어떤 식품인지 설명하지 않고 고를 것만 묻는다 (2026-12-28 사용자)
_KNOWS = re.compile(r"(?:여러\s*번|자주|종종|몇\s*번|많이)\s*(?:사|먹어)\s*(?:봤|본|먹|서|는|요|\s)|늘\s*사\s*(?:먹|는)|(?:나|저)한테\s*맞는")
CHEAP = "가격 낮은 순으로"
_CARD = re.compile(r"^요즘 많이 찾는 (?P<f>[가-힣A-Za-z0-9 ]{1,14}), 나한테 맞는 걸로 보여줘$")      # 첫 화면 카드 문장 (card_plan r_use)
_KNOWS_SAID = re.compile(
    r"^(?:음|아|네|응|아니|아뇨|아니요)?[\s,]*(?:(?:나는?|저는?|전|난)\s+)?(?:(?P<f>[가-힣]{1,10}?)(?:은|는|을|를)?\s+)?(?:이미\s*)?(?:여러\s*번|자주|종종|몇\s*번|많이)\s*(?:사|먹어)\s*"
    r"(?:봤\S{0,4}|본\s*적\s*(?:이\s*)?있\S{0,4}|먹어\S{0,3}|먹는\S{0,3}|서|요)(?=[\s.!,~]|$)[\s.!,~]*(?P<rest>.*)$"
)
# 뒤에 붙은 말이 '어떤 걸 살까'처럼 넓은 부탁뿐인가
_ANY_ONE = re.compile(
    r"^(?:이번에?[는엔]?\s*|그럼\s*|그냥\s*)*(?:(?:어떤|어느)\s*(?:걸|거|게|것|상품)\S?|뭘|뭐|상품|괜찮은\s*(?:거|걸|것|상품))?(?:만|을|를|이|으로)?\s*"
    r"(?:살까|사지|좋을까|좋아|사면\s*좋\S*|(?:추천|보여|골라|찾아)\S*(?:\s*(?:줘|주세요|줄래))?)?(?:요)?[\s?.!~]*$"
)
_WANTS = re.compile(r"추천|보여|골라|찾아|살까|좋을까")
# 이름 → (버튼, 손님 말, 상품명 표기, 상품명에 있을 때 부를 말)
MARKS: dict[str, tuple[str, str, str, str]] = {
    "손질": ("손질된 걸로 볼래", r"손질|자숙|데친|편한", r"손질(?!\s*(?:도구|용|법))|세척(?!\s*(?:솔|용|브러))|절단|자숙|순살|데친", "손질"),
    "구이": ("구이용으로 볼래", r"구이|구워|구울", r"구이", "구이"),
    "국": ("국거리로 볼래", r"국거리|국\s*(?:용|끓|으로)|탕|찌개", r"국거리|국용|탕용|찌개", "국·탕"),
    "죽": ("죽용으로 볼래", r"죽(?:용|\s*끓|으로|\s*쑬|\s*해)?", r"죽용|죽\s*재료", "죽"),
    "회": ("횟감으로 볼래", r"회로|횟감|회\s*(?:떠|먹)", r"횟감|회용|사시미", "횟감"),
    "말린": ("말린 걸로 볼래", r"말린|건조|마른", r"건조|말린|마른|동결|건매생이", "건조"),
}  # fmt: skip
SMALL = "적은 양부터 볼래"
_SMALL = re.compile(r"(?:적은|작은|조금|소량|맛만|맛보)\s*(?:양|걸|거|것|구성|용량|만|기|으로)?\S{0,3}")
_ANSWER_END = re.compile(
    r"(?:으로|로|를|을|부터|만)?\s*(?:볼래|볼게|먹을|먹으|할래|할게|해|끓일|구울|쓸|사고\s*싶|보여|골라|부탁|줘|주세요)?[가-힣\s]{0,8}[.!~]*$"
)

# ── 가족 식사 ────────────────────────────────────────────────────────────────────────────────────────────────────
PEOPLE = ["2명이에요", "3명이에요", "4명이에요", "5명이에요"]
SIDES_CHIP = "곁들임도 알려줘"
_SIDES = re.compile(r"^(?:그럼|그러면|그리고|네|응|좋아)?[\s,]*(?:같이\s*먹을\s*|어울리는\s*)?(?:곁들임|곁들일\s*(?:거|것|반찬|음식)|사이드|반찬)\S{0,3}\s*(?:좀\s*)?(?:알려|추천|골라|보여|뭐|어떤|제안|도)\S*(?:\s*(?:줘|주세요|좋아|좋을까|있어))?\S{0,2}$")
_SOUP = re.compile(r"나베|전골|탕|찌개|국(?!수)|샤브|우동|칼국수|짬뽕|수제비")
_MEAT = re.compile(r"한우|소고기|돼지|삼겹|갈비|등심|불고기|스테이크|족발|보쌈|수육|오리|닭")

# ── 메뉴 고르기 ──────────────────────────────────────────────────────────────────────────────────────────────────
_ROW = re.compile(r"^\s*(?:[-•]|\d+[.)])\s*\*\*(?P<n>[^*\n]{2,20})\*\*", re.M)
_COOK_CHIP = re.compile(r"^(?P<n>[가-힣A-Za-z ]{2,20}?)\s*(?:레시피\s*(?:알려|보여)\S*(?:\s*줘)?|만드는\s*법)$")
_MENU_ASK = re.compile(r"메뉴|요리|(?:뭐|뭘|무엇을)\s*(?:해|만들)|해\s*먹|만들\s*수|반찬")
_NTH = re.compile(
    r"^(?:그럼|음|네|좋아|저는|난|나는)?[\s,]*(?:(?P<o>첫|두|세|네)\s*번째|(?P<n>[1-4])\s*번(?:째)?|(?P<w>처음|마지막))\s*(?:거|것|걸|메뉴|요리)?\s*"
    r"(?:으로|로|가|이|를|을)?\s*(?:할게|할래|해\s*줘|해\s*볼게|해\s*볼래|만들\S*|좋아|좋겠\S*|정할게|갈게|부탁\S*|알려\s*줘|레시피\S*(?:\s*(?:알려|보여)\s*줘)?)?(?:요)?[\s.!~]*$"
)
_ORD = {"첫": 0, "처음": 0, "두": 1, "세": 2, "네": 3, "마지막": -1}
# 보여 준 목록을 스스로 기억하고 번호를 받는 길 — 여기서 바꾸지 않는다
_OWN = ("meal_", "dish_ideas", "occ_", "kinds_", "menu_", "list_", "guess", "hot", "trend_snack", "snack_", "broad")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _flat(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "")


def core(text: str) -> str:
    """검색할 말에서 누구에게 드리는지는 뗀다 ('어른께 드릴 한우 선물'을 '어른께'로 찾았다). 남는 말이 없으면 받은 그대로."""
    out = _t(_FAMILY_MEAL.sub(r"\g<food> ", _AS_GIFT.sub("", _FOR.sub("", text or ""))))
    return out if len(out) >= 2 else text


def knows_ask(text: str | None) -> str | None:
    """'전복 자주 사 먹어요. 추천해 줘' → '전복 추천해 줘' (경험담까지 읽어 전복죽을 찾았다). 아니면 None.

    '이번엔 구이용으로 추천해 줘'처럼 따로 바라는 것이 있으면 경험담만 뗀다."""
    if m := _CARD.match(_t(text)):
        return f"{m['f']} 추천해 줘"
    m = _KNOWS_SAID.match(_t(text))
    if not m or not m["f"] or m["f"] in ("그거", "이거", "이건", "그건", "이것", "그것"):
        return None
    if _ANY_ONE.match(m["rest"]):
        return f"{m['f']} 추천해 줘"
    return f"{m['f']} {m['rest']}" if _WANTS.search(m["rest"]) else None


def who_in(text: str | None) -> str | None:
    m = _FOR.search(_t(text))
    return next((k for k, rx in WHO.items() if m and re.match(rx, m[0])), None)


def who_answer(text: str | None) -> str | None:
    m = _WHO_ANSWER.match(_t(text))
    return next((k for k, rx in WHO.items() if m and re.fullmatch(rx, m["w"])), None)


# ── 무엇을 물을까 ────────────────────────────────────────────────────────────────────────────────────────────────
def start(said: str | None, food: str, cards: list[dict], state: dict) -> dict | None:
    """첫 상품 답에 붙일 질문 {'kind','food','step','q','chips'}. 물을 것이 없거나 이미 물었으면 None."""
    t, old = _t(said), state.get("ask1") or {}
    if len(cards) < 2 or not food or _NO_ASK.search(t) or _same(old.get("food"), food):
        return None
    has_cap = bool((state.get("buy_conds") or {}).get("budget"))
    if _GIFT.search(t) and not _NOT_GIFT.search(t):
        base = {"kind": "gift", "food": food}
        if (who := who_in(t)) is None:
            return dict(base, step="who", q="**누구께 드리나요?** 고르시면 그에 맞춰 다시 골라 드릴게요.", chips=WHO_CHIPS)
        chips = [] if has_cap else budget_chips(cards)
        return dict(base, step="budget", who=who, q=f"**{TO[who]} 선물**이군요. {ASK_BUDGET}", chips=chips) if chips else None
    if kit_first._read(t).get("family") and sum(bool(kit_compare.serving_range(c.get("title") or "")) for c in cards) >= 2:
        return {"kind": "family", "food": food, "step": "people", "q": "**몇 분이 드시나요?** 필요한 팩 수와 합계로 다시 견줘 드릴게요.", "chips": PEOPLE}
    # 2026-12-28 카드 '용도 고르기': 전복처럼 쓰임이 갈리는 식품은 양·손질보다 어떻게 먹을지를 먼저 묻는다 (use_pick.py)
    if (_KNOWS.search(t) or _FIRST.search(t)) and not use_pick.named(t, food) and (ways := use_pick.chips(food)):
        return {"kind": "first", "food": food, "step": "dish", "q": f"{'처음 사신다니 ' if _FIRST.search(t) else ''}{ASK_USE}", "chips": ways}
    if _KNOWS.search(t) and not _FIRST.search(t):
        chips = use_chips(cards)
        return {"kind": "first", "food": food, "step": "use", "q": "하나만 여쭐게요. **무엇부터 맞춰 볼까요?**", "chips": chips} if len(chips) >= 2 else None
    if _FIRST.search(t):
        chips = first_chips(cards)
        if len(chips) >= 2:
            return {"kind": "first", "food": food, "step": "use", "q": "처음 사신다니 하나만 여쭐게요. **무엇부터 맞춰 볼까요?**", "chips": chips}
        # 상품명으로 가를 것이 없으면 식품부터 알려 드린다 (맥에서 실제 AI 로 확인한 문장)
        return {"kind": "first", "food": food, "step": "learn", "q": f"**{food}**, 처음이시면 무엇부터 알려 드릴까요?",
                "chips": [f"{food} 어떤 맛인지 알려줘", f"{food} 고르는 법 알려줘", f"{food} 맛있게 먹는 법 알려줘"]}
    return None


ASK_USE = "하나만 여쭐게요. **어떻게 드실 거예요?** 거기에 맞춰 볼 점을 짚고, 맞는 표기가 있는 상품을 앞에 놓아 드릴게요."
UNSURE_MD = "네, 천천히 정하셔도 돼요. **그럼 무엇부터 맞춰 볼까요?** 보시던 상품에서 다시 골라 드릴게요."
KNOWS_MD = "여러 번 사 보셨군요. 설명은 빼고 고를 것만 여쭐게요. **무엇부터 맞춰 볼까요?** 보시던 상품에서 다시 골라 드릴게요."
ASK_BUDGET = "**예산은 어느 정도로 생각하세요?**"


def _same(a: str | None, b: str | None) -> bool:
    a, b = _flat(a), _flat(b)
    return bool(a and b) and (a in b or b in a)


def budget_chips(cards: list[dict]) -> list[str]:
    """보던 상품을 실제로 나누는 금액만 (아무것도 안 남거나 모두 남는 금액은 묻지 않는다)."""
    prices = sorted(int(c["price"]) for c in cards if c.get("price"))
    good, seen = [], set()
    for cap in LADDER:
        n = sum(p <= cap for p in prices)
        if 0 < n < len(prices) and n not in seen:
            seen.add(n)
            good.append(cap)
    return [f"{c // 10000}만 원 이하" for c in good[:3]] + ["예산은 상관없어"] if good else []


def first_chips(cards: list[dict], used: tuple | list = ()) -> list[str]:
    titles = [c.get("title") or "" for c in cards]
    out = [SMALL] if "small" not in used and _small_helps(cards) else []
    for k, (chip, _say, rx, _name) in MARKS.items():
        if k not in used and 0 < sum(bool(re.search(rx, x)) for x in titles) < len(titles):
            out.append(chip)
    return out[:4]


def use_chips(cards: list[dict], used: tuple | list = ()) -> list[str]:
    """여러 번 사 본 분께 — 상품명으로 가를 수 있는 것에 가격 순서를 더한다."""
    return [*first_chips(cards, used)[:3], CHEAP]


def after_use(cards: list[dict], used: tuple | list, use: use_pick.Use | None) -> list[str]:
    """한 번 고른 뒤에 이어 고를 것 — 쓰임을 골랐으면 쓰임을 또 묻지 않고, 그 요리의 레시피로 가는 길을 끝에 둔다."""
    more = first_chips(cards, [*used, *MARKS] if use else used)
    out = more + ([] if "cheap" in used else [CHEAP])
    return out + ([f"{use.dish} 레시피 알려줘"] if use and use.dish else [])


# ── 고른 답 읽기 ─────────────────────────────────────────────────────────────────────────────────────────────────
def read(text: str | None, state: dict, food: str | None) -> dict | None:
    """물은 것에 대한 답 {'who','budget','small','mark','sides'}. 다른 이야기면 None — 하던 길로 간다."""
    from app.services.chat.budget import _FILLER, parse_budget

    a, t = state.get("ask1") or {}, _t(text)
    if not a or len(t) > 40 or not _same(a.get("food"), food):
        return None
    if a["kind"] == "make":      # 어느 쪽인지의 답은 make_or_buy·carry_dish 가 받는다
        return None
    if a["kind"] == "family":
        return {"sides": True} if _SIDES.match(t) else None
    if a["kind"] == "gift":
        b = parse_budget(t)
        rest = t
        if b and b.get("span"):
            rest = (t[: b["span"][0]] + " " + t[b["span"][1] :]).strip(" ,.")
            rest = re.sub(r"\s*,\s*", " ", re.sub(r"\s*(?:예산은?|안쪽으로|안으로|으로|정도(?:로)?|이요|요)\s*$", "", rest)).strip()
        who = who_answer(rest)
        if who:
            return {"who": who, **({"budget": b} if b and not b.get("none") else {})}
        if b and a.get("who") and (b.get("none") and a.get("step") == "budget" or len(_FILLER.sub("", rest)) <= 1):
            return {"budget": b}
        return None
    m = _KNOWS_SAID.match(t)
    if m and (not m["f"] or _same(m["f"], food)) and _ANY_ONE.match(m["rest"]):
        return {"knows": True}
    if re.fullmatch(r"(?:상품가|가격)?\s*(?:낮은|싼|저렴한)\s*(?:순|순서)(?:으로|로)?(?:\s*(?:볼래|보여\s*줘))?[.!]?", t):
        return {"cheap": True}
    if a.get("step") == "dish" and use_pick.unsure(t):
        return {"knows": True, "unsure": True}
    if u := use_pick.read(t, food):
        return {"use": u}
    if re.search(r"레시피|만드는\s*법", t):      # '죽 레시피 알려줘'는 상품을 가르는 말이 아니다
        return None
    if m := _SMALL.match(t):
        return {"small": True} if _ANSWER_END.match(t[m.end() :]) else None
    for k, (chip, say, _rx, _name) in MARKS.items():
        m = re.match(rf"(?:{say})", t)
        if t == chip or m and _ANSWER_END.match(t[m.end() :]):
            return {"mark": k}
    return None


# ── 다시 고르기 ──────────────────────────────────────────────────────────────────────────────────────────────────
def gift_key(card: dict, who: str | None) -> int:
    """작을수록 먼저 — 상품명에 선물 표기가 있나, 그리고 받는 분에 따라 볼 표기가 있나."""
    t = card.get("title") or ""
    label = 3 if gift_talk.OFFICE.search(t) else 0 if gift_talk._GIFT_TITLE.search(t) else 1 if gift_talk._SET_ONLY.search(t) else 2
    more = 0
    if who == "직장":
        more = 0 if _EACH.search(t) else 1
    elif who == "친구":
        more = 0 if card.get("weight_g") and card["weight_g"] <= LIGHT_G else 1
    return label * 2 + more


def repick(cards: list[dict], key, choose, inside, why, attr: str | None) -> dict:
    """key 가 작은 상품부터 세 개까지 고르고, 나머지는 뒤에 둔다. 상품을 없애지 않는다.

    앞 목록의 까닭('1번보다 …', '추천 자리에는 넣지 않았어요')은 순서가 바뀌면 틀린 말이 되므로 이번 기준의 까닭으로 바꾼다."""
    order = sorted(cards, key=lambda c: (not inside(c), bool(c.get("bulk")), bool(c.get("off_ask")), key(c)))      # 찾은 식품과 다른 상품은 무엇을 골라도 뒤에
    picked = choose(cards)
    done = {c["key"]: c for c in [*picked["picks"], *picked["others"]]}
    order = [done[c["key"]] for c in order if c["key"] in done]
    # 2027-01-01: 예산 안 상품이 세 개가 안 되면 예산 밖 상품이 남은 추천 자리를 채웠다 ('4만 원 이하'에 74,500원) — 예산 밖은 추천에 넣지 않는다
    show = min(SHOW, sum(not c.get("over_budget") for c in order)) or SHOW
    top, rest = order[:show], order[show:]
    top = [_because(c, why(c)) for c in top]
    rest = [dict(c, role=None, role_label=None) if c.get("over_budget") or c.get("bulk") or c.get("off_ask") else _because(c, "") for c in rest]
    for i, c in enumerate([*top, *rest], 1):
        c["rank"] = i
    return dict(picked, picks=top, others=rest, attr=attr)


def _because(c: dict, text: str) -> dict:
    return dict(c, role=None, role_label=None, reason=text, evidence=[], why=[{"text": text, "basis": "mall"}] if text else [])


def gift_why(card: dict, who: str) -> str:
    t = card.get("title") or ""
    if m := gift_talk._GIFT_TITLE.search(t):
        each = _EACH.search(t) if who == "직장" else None
        return f"상품명에 '{m[0]}'" + (f"·'{each[0]}'" if each else "") + " 표기"
    return "상품명에 선물 표기가 없어요. 선물 포장이 되는지 확인이 필요해요"


def weight_why(card: dict) -> str:
    from app.services.chat.explain import _wtext, is_frozen

    cold = " · 냉동" if is_frozen(card.get("title") or "") else ""
    if card.get("weight_g"):
        return f"상품명 표기 총중량 {_wtext(card['weight_g'])}{cold}"
    if m := _FEW.search(card.get("title") or ""):
        return f"상품명에 '{m[0]}' 표기{cold}. 중량은 확인이 필요해요"
    return "총중량을 알 수 없어 판매처에서 확인이 필요해요"


def mark_why(card: dict, mark: str) -> str:
    m = re.search(MARKS[mark][2], card.get("title") or "")
    return f"상품명에 '{m[0]}' 표기" if m else f"상품명에 '{MARKS[mark][3]}' 표기는 없어요"


def head_md(query: str, n: int, same: bool = False, marked: bool = False) -> str:
    if same and marked:      # 표기로 고른 때는 앞 셋이 모두 맞는 것이 아닐 수 있다
        return f"'{query}' 후보 {n}개를 다시 살펴봤고, 앞 상품의 순서는 그대로예요."
    if same:
        return f"'{query}' 앞 상품 {SHOW}개는 이미 이 기준에 맞아 순서가 그대로예요."
    return f"앞서 찾은 '{query}' 후보 {n}개 안에서 순서를 다시 정했어요. 새로 찾지는 않았어요."


def gift_md(who: str, cards: list[dict], picks: list[dict]) -> str:
    named = [c for c in cards if gift_talk._GIFT_TITLE.search(c.get("title") or "")]
    md = f"**{TO[who]} 선물**로 다시 골랐어요. "
    if not named:
        md += "상품명에 선물 표기가 있는 상품은 이번 후보에 없었어요."
    else:
        md += "상품명에 **선물 표기**가 있는 것을 먼저 놓았어요."
        if who == "직장" and any(_EACH.search(c.get("title") or "") for c in picks):
            md += " 그중 나눠 드리기 쉬운 **개별 포장·여러 봉 표기**를 앞에 두었어요."
        elif who == "친구" and any((c.get("weight_g") or LIGHT_G + 1) <= LIGHT_G for c in picks):
            md += " 그중 **1kg 이하** 구성을 앞에 두었어요."
    return md + f"\n\n주문 전에 {CHECK[who]} 판매처에서 확인해 주세요. 실제 포장 모습은 저희가 받지 못하는 자료예요."


_FEW = re.compile(r"(?<![\d~\-])([1-5])\s*(?:미|마리|개입|구|알|장)(?![가-힣\d])")
_BIG_G = 500


def _few(card: dict) -> bool:
    """총중량은 모르지만 '2개입'·'3미'처럼 개수가 아주 적은 상품 — 1kg 넘는 표기가 함께 있으면 적은 구성으로 보지 않는다."""
    t = card.get("title") or ""
    return not card.get("weight_g") and bool(_FEW.search(t)) and not re.search(r"\d\s*(?:kg|킬로)", t, re.I)


def _small_key(c: dict) -> tuple:
    """중량을 아는 순서. 개수만 적은 상품은 500g 이상 상품보다 앞, 그보다 적다고 확인된 상품보다는 뒤."""
    return (1, _BIG_G - 1) if _few(c) else (1, c["weight_g"]) if c.get("weight_g") else (2, 0)


def _small_helps(cards: list[dict]) -> bool:
    """누르면 앞 세 개가 실제로 달라지나 — 달라지지 않는 버튼은 보여 주지 않는다 (맥 확인: 셋 다 1kg 그대로였다)."""
    now = [_small_key(c) for c in cards if not c.get("bulk")]
    return sorted(now)[:SHOW] != sorted(now[:SHOW]) and any(k[0] < 2 for k in now)


def _marked(mark: str | None):
    """앞에서 고른 것에 (맞는 상품인지 보는 함수, 부를 말). 쓰임('전복:구이')은 use_pick 이 보는 대로 — '세척솔 포함'은 맞는 표기가 아니다."""
    if not mark:
        return (lambda c: True), ""
    if u := use_pick.by_key(mark):
        return (lambda c: use_pick.fits(u, c.get("title"))), u.use
    return (lambda c: bool(re.search(MARKS[mark][2], c.get("title") or ""))), MARKS[mark][3]


def _kept(mark: str | None, name: str, fits, cards: list[dict]) -> str:
    """앞에서 고른 것을 지켰다는 말 — 그런 표기가 있는 상품이 없으면 지켰다고 하지 않는다."""
    if not mark or not any(fits(c) for c in cards):
        return ""
    return f"**{name}**에 맞는 표기가 있는 상품을 앞에 둔 채, " if ":" in mark else f"**'{name}'** 표기 상품을 앞에 둔 채, "


def small_order(cards: list[dict], mark: str | None):
    """(정렬 기준, 안내) — 앞에서 고른 쓰임은 지키고 그 안에서 양이 적은 것부터. 냉동도 섞이면 그렇다고 말한다."""
    from app.services.chat.explain import is_frozen

    fits, name = _marked(mark)

    def key(c: dict) -> tuple:
        return (not fits(c), *_small_key(c))

    md = _kept(mark, name, fits, cards) + "상품명 표기로 **양이 적은 순서**로 다시 놓았어요."
    top = sorted(cards, key=key)[:SHOW]
    if any(is_frozen(c.get("title") or "") for c in top) and not all(is_frozen(c.get("title") or "") for c in cards):
        md += " 앞에 **냉동 상품**이 들어 있어요."
    if any(_few(c) for c in top):
        md += " 개수만 적힌 상품은 중량을 판매처에서 확인해 주세요."
    return key, md


def cheap_order(cards: list[dict], mark: str | None):
    """(정렬 기준, 안내) — 앞에서 고른 '손질'은 지키고 그 안에서 상품가가 낮은 것부터 (맥 확인: 더 싼 손질 전복이 말없이 빠졌다)."""
    fits, name = _marked(mark)
    lead = _kept(mark, name, fits, cards)
    return (lambda c: (not fits(c), not c.get("price"), c.get("price") or 0),
            lead + "**상품가가 낮은 순서**로 다시 놓았어요. 양이 서로 다르니 총중량도 함께 봐 주세요.")


def mark_none_md(name: str) -> str:
    return f"보여 드린 상품 가운데 상품명에 **'{name}'** 표기가 있는 것은 없어요. 표기가 없을 뿐 못 쓴다는 뜻은 아니니, 판매처 설명에서 용도를 확인해 주세요."


def sides_md(food: str) -> tuple[str, list[str]]:
    """함께 낼 반찬 셋 — 집에서 흔히 하는 것. 어떤 음식인지에 따라 불을 덜 쓰거나 산뜻한 것으로."""
    if _SOUP.search(food):
        names, why = ["오이무침", "콩나물무침", "계란말이"], "국물 요리라 국물 없는 반찬으로 골랐어요."
    elif _MEAT.search(food):
        names, why = ["상추겉절이", "오이무침", "버섯볶음"], "고기 요리라 채소 반찬으로 골랐어요."
    else:
        names, why = ["오이무침", "계란찜", "콩나물무침"], "재료가 적게 드는 반찬으로 골랐어요."
    rows = "\n".join(f"{i}. **{n}**" for i, n in enumerate(names, 1))
    return f"**{food}** 옆에 낼 곁들임이에요. {why}\n\n{rows}\n\n하나 고르시면 레시피를 이어 드릴게요. 보시던 상품은 그대로 있어요.", [f"{n} 레시피 알려줘" for n in names]


# ── 메뉴 목록과 '첫 번째 걸로' ───────────────────────────────────────────────────────────────────────────────────
def listed(said: str | None, response: dict) -> list[str]:
    """이번 답이 보여 준 요리 이름 (둘 이상일 때만). 상품을 찾은 답은 메뉴를 물었을 때만."""
    stage, blocks = str(response.get("stage") or ""), response.get("blocks") or []
    if stage.startswith(_OWN):
        return []
    chips = [m["n"].strip() for b in blocks if b.get("type") == "chips" for x in b["data"].get("items") or [] if isinstance(x, str) and (m := _COOK_CHIP.match(x))]
    goods = any(b.get("type") == "product_list" for b in blocks)
    asked = stage == "fr_cook" or bool(_MENU_ASK.search(_t(said)))
    if goods and not asked or not asked and len(chips) < 2:
        return []
    for b in blocks:
        rows = [m["n"].strip() for m in _ROW.finditer(str((b.get("data") or {}).get("md") or ""))] if b.get("type") == "text" else []
        if len(rows) >= 2 and (not chips or set(chips) & set(rows)) and (chips or stage.endswith("cook")):
            return rows[:4]
    return chips[:4] if len(chips) >= 2 else []


def nth(text: str | None, names: list[str] | None, goods: bool = False) -> str | None:
    """'첫 번째 걸로 할게' → 보여 준 메뉴 이름. 상품도 함께 보여 줬으면 '2번'은 상품 번호로 둔다."""
    m = _NTH.match(_t(text)) if names else None
    if not m or goods and m["n"] and not re.search(r"메뉴|요리|만들|레시피", _t(text)):
        return None
    i = _ORD[m["o"] or m["w"]] if m["o"] or m["w"] else int(m["n"]) - 1
    return names[i] if i < len(names) else None


# ── 화면 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def put(blocks: list[dict], ask: dict) -> list[dict]:
    """질문과 버튼을 맨 위에(광고 표시 다음), 상품은 세 개까지. 예산 안내·정렬 버튼은 질문이 둘로 보여 뺀다."""
    from app.services.chat import blocks as B

    out = [b for b in blocks if not (b.get("data") or {}).get("refine")]
    out = [_plain_family(b) for b in out] if ask["kind"] == "family" else out
    out = short(out)
    at = 1 if out and (out[0].get("data") or {}).get("affiliate") else 0
    return [*out[:at], B.text(ask["q"]), B.chips(ask["chips"]), *out[at:]]


_ASKED = re.compile(r"누구께 드리나요\?|몇 분이 드시나요\?|하나만 여쭐게요|처음이시면 무엇부터|예산은 어느 정도로 생각하세요\?|어느 쪽이 더 끌리세요\?|무엇부터 볼까요\?")


def asked(blocks: list[dict]) -> bool:
    """이 답이 손님에게 되묻고 버튼을 주었나 — 첫 화면 카드의 짧은 제목이 약속을 지키는지 볼 때 쓴다."""
    return any(b.get("type") == "text" and _ASKED.search(str((b.get("data") or {}).get("md") or "")) and n.get("type") == "chips"
               for b, n in zip(blocks, blocks[1:]))


def _plain_family(b: dict) -> dict:
    """인원을 버튼으로 묻는 답에서는 글로 또 묻지 않는다."""
    md = (b.get("data") or {}).get("md")
    if b.get("type") != "text" or not md or "'네 명이야'처럼" not in md:
        return b
    return dict(b, data=dict(b["data"], md=re.sub(r" 몇 분이 드시는지는 정하지 않았으니, '네 명이야'처럼[^\n]*", "", md)))


def short(blocks: list[dict]) -> list[dict]:
    """첫 상품 칸을 세 개까지 — 넘는 것은 바로 뒤 '다른 후보' 칸으로 옮긴다 (번호는 그대로)."""
    from app.services.chat import blocks as B

    at = next((i for i, b in enumerate(blocks) if b.get("type") == "product_list"), None)
    if at is None or blocks[at]["data"].get("title") or len(items := list(blocks[at]["data"].get("items") or [])) <= SHOW:
        return blocks
    keep, moved, out = items[:SHOW], items[SHOW:], list(blocks)
    out[at] = dict(out[at], data=dict(out[at]["data"], items=keep))
    if at + 1 < len(out) and out[at + 1].get("type") == "product_list" and str(out[at + 1]["data"].get("title") or "").startswith("다른 후보"):
        moved = [*moved, *out[at + 1]["data"]["items"]]
        out.pop(at + 1)
    out.insert(at + 1, B.product_list(moved, title=f"다른 후보 {len(moved)}개", collapsed=True))
    said = f"{len(items)}개를 골랐어요"
    return [dict(b, data=dict(b["data"], md=b["data"]["md"].replace(said, f"{SHOW}개를 골랐어요"))) if b.get("type") == "text" and said in str(b["data"].get("md")) else b for b in out]
