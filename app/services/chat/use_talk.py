"""말한 쓰임을 상품 추천까지 잇는다 — '멸치 볶음에 사용하는 멸치' 뒤의 '상품 추천도 해주세요' (2027-01-02 사용자).

무엇이 잘못됐나
- 쓰임을 말한 차례는 조리 설명으로만 답하고 잊었다. 바로 뒤의 '상품 추천도 해주세요'에는 어떤 식품인지 되물었다.
- '국물용도 따로 보여줘'를 '국물용도 따로'라는 상품으로 찾았다.

나눈 일
- note: 차례마다 말한 쓰임과 식품을 적어 둔다 (state['use_for'] = {food, use, at}).
- read: 이름 없이 상품을 찾아 달라는 말(bare)이면 바로 앞에서 이야기하던 식품으로, 쓰임만 바꾼 말(switch)이면 보던 식품으로 잇는다.
  이야기한 식품이 둘이면 고르지 않고 묻는다. 이야기한 것이 없으면 None — 예전처럼 식품 이름을 묻는다.
식품 이름으로 가르는 코드는 없다. AI 호출 없음. 상품명에서 쓰임을 읽는 일은 commerce/use_fit.py.
"""

from __future__ import annotations

import re

from app.services.commerce import use_fit

STAGE = "use_which"
KEEP_TURNS = 6  # 말한 쓰임을 이만큼의 차례 동안 잇는다

_DO = r"(?:추천|찾아|보여|골라|알려|소개|부탁)"
_END = r"(?:\s*(?:좀|해|도))*\s*(?:줘|줘요|주세요|주실래요|주시겠어요|주실\s*수\s*있\S*|줄래요?|줄\s*수\s*있\S*|주라|봐|봐요|봐줘|봐\s*주세요|드려요|해요|할래요?|합니다|드립니다|바랍니다|해)?\s*[.!?~]*$"
_LEAD = r"^(?:(?:네|넵|응|예|아|음|그럼|그러면|그리고|이제|좋아요?|혹시|그래서?|근데|그런데)[\s,.!]*)*"
_THING = r"(?:(?:관련|해당|맞는|거기에\s*맞는|그에\s*맞는|쓸\s*만한|살\s*만한|괜찮은|좋은|그런|이런|그|이)\s*)*(?:상품|제품|물건|살\s*(?:거|것|만한\s*(?:거|것))|파는\s*(?:거|것|곳)|구매할\s*(?:거|것))"
_BARE = re.compile(
    rf"{_LEAD}(?:{_THING}(?:들)?(?:도|을|를|은|는|으로)?|그거|그것|이거|이것|그걸로|이걸로|그거로|이거로|그것도|그거도|이것도|이거도)\s*(?:(?:좀|하나|몇\s*개|같이|함께|바로|직접)\s*)*{_DO}{_END}"
    rf"|{_LEAD}추천도\s*(?:좀\s*)?(?:해|부탁){_END}"
)
# 쓰임을 뗀 나머지가 모두 이런 낱말이면 쓰임만 바꾼 말이다
_PLAIN = re.compile(
    r"^(?:으로|로|도|은|는|만|따로|별도로|거|것|걸|걸로|거로|것으로|거예요|거야|거에요|것도|이요|요|예요|이에요|이야|야|할|쓸|쓸래|쓸게|쓸거|쓸거야|쓸거예요|먹을|해|하려고|하려고요|하려고|할래|할게|"
    r"그럼|그러면|이번엔|이번에는|그리고|아|네|응|좀|다시|상품|제품|있어|있어요|있나요|있을까요|없어|없어요|없나요|바꿔|바꿔줘|줘|주세요|볼래|볼래요|볼게|보고|말고|대신|아니라|아니고|싶어|싶어요|추천\S*|찾아\S*|보여\S*|골라\S*|알려\S*|부탁\S*)$"
)
_LISTY = re.compile(
    r"그거|그것|이거|이것|그걸|이걸"
)  # 앞말 없이 가리키는 말은 예전 길(무엇을 가리키는지 묻는다)이 받는다
_LEAVE = ("샐러드", "주스")  # 용도를 답하는 길(purpose.py)이 이미 있는 쓰임


# '샌드위치에 들어가는 야채' — 앞말은 만들 음식이고 찾을 것은 뒷말이다
_INTO = re.compile(
    r"[가-힣]+(?:에는|에도|에다|에|이랑|랑|하고|과|와)\s*(?=(?:들어|넣|쓰|쓸|어울리|곁들|올리|어떤|무슨)[가-힣]*)"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _name(word: str) -> str | None:
    """낱말이 식품 이름이면 조사를 뗀 이름."""
    from app.services.chat import carry_dish

    for w in (re.sub(r"(?:이랑|랑|하고|으로|로|에는|에도|에|은|는|이|가|을|를|도|와|과|의|만)$", "", word), word):
        if len(w) >= 2 and not _NO_FOOD.search(w) and not carry_dish.nameless(w) and _sure(w):
            return w
    return None


# 글자만 겹친 말 — '내면'·'늘면'은 국수가 아니고 '이렇게'는 게가 아니다. 국수 이름의 '면'은 앞말이 정해져 있다
_NO_FOOD = re.compile(
    r"(?<!라)(?<!냉)(?<!쫄)(?<!당)(?<!밀)(?<!수)(?<!생)(?<!건)(?<!소)(?<!중)(?<!동)(?<!장)(?<!빔)(?<!컵)(?<!쌀)(?<!타)(?<!짜)(?<!메)면$"
    r"|^(?:냉동|냉장|단백질|감사|온탕|무료|세트|식감|배탈|대용량|업소용|무척|무조건|무엇|무얼|나무|엄청|주머니)$|[한운]$"
    r"|^(?:무언|무엇|아무|선물|배송|택배|빠른배|배상|배합|배분|감싸|감싼|감기|면역|화면|매운|답례|손해)|(?<![꽃대홍털])게$|(?:요|고|용|면서|아|야|하다)$"
)


def _sure(word: str) -> bool:
    from app.services.chat import service, want_food

    return word in service._ONE_CHAR_FOODS or want_food._sure(word)


def foods_in(text: str | None) -> list[str]:
    """문장에 적힌 식품 이름들. 쓰임을 말한 자리('멸치볶음에 쓸')는 뺀다."""
    t = _t(text)
    if got := use_fit.asked(t):
        cut = use_fit._ASKED.sub(" ", use_fit._ASKED_DO.sub(" ", t))
        rest = [
            n for n in _names(cut) if not re.search(rf"(?:{use_fit.USES[got['use']]})$", n)
        ]  # '무국 끓일 무'의 무국은 만들 요리다
        rest = rest or [
            w[1]
            for w in re.finditer(r"(?<![가-힣])([가-힣])(?:도|로|를|을|은|는)?(?![가-힣])", t[got["end"] :])
            if _sure(w[1])
        ]
        base = got["dish"][: -len(got["word"])] if got["dish"].endswith(got["word"]) else ""
        return rest or ([base] if base and _name(base) else [])
    return _names(_INTO.sub(" ", t))


def _names(text: str) -> list[str]:
    return list(dict.fromkeys(n for w in re.findall(r"[가-힣]+", text) if (n := _name(w))))


def _n(state: dict | None) -> int:
    return len((state or {}).get("turns") or [])


def _shown(state: dict) -> str | None:
    """보던 상품 목록의 식품 이름 (쓰임과 양은 뗀다)."""
    from app.services.chat import carry_dish

    seen = state.get("seen") or []
    return use_fit.food_of(carry_dish.dish_of(seen[-1].get("query")) or "") or None if seen else None


def memo(state: dict | None) -> dict:
    """아직 이어지는 쓰임 — 없으면 {}."""
    m = (state or {}).get("use_for") or {}
    return m if m and _n(state) - m.get("at", 0) <= KEEP_TURNS else {}


def _last(state: dict | None) -> str:
    turns = (state or {}).get("turns") or []
    return str((turns[-1] or {}).get("stage") or "") if turns else ""


def note(state: dict, text: str | None) -> dict:
    """말한 쓰임을 적어 둔다. 식품 이름이 없으면 보던 식품의 쓰임이다."""
    if (got := use_fit.asked(text)) is None:
        return state
    foods = foods_in(text)
    food = foods[0] if len(foods) == 1 else None if foods else memo(state).get("food") or _shown(state)
    return (
        dict(state, use_for={"food": food, "use": got["use"], "word": got["word"], "at": _n(state)}) if food else state
    )


def told_now(state: dict | None) -> str | None:
    """이 차례에 말한 쓰임의 상품 이름 — '볶음용 멸치'."""
    m = (state or {}).get("use_for") or {}
    return name(m) if m and m.get("at") == _n(state) else None


def name(m: dict) -> str:
    return f"{use_fit.label(m['use'], m.get('word'))} {m['food']}"


def bare(text: str | None) -> bool:
    """식품 이름 없이 상품을 찾아 달라는 말인가."""
    t = _t(text)
    return len(t) <= 40 and bool(_BARE.match(t))


def owns(text: str | None, state: dict) -> bool:
    """'그거 추천해 줘'가 말한 쓰임을 잇거나 두 식품 가운데 하나를 묻는 자리인가 — 설명에 나온 첫 식품으로 짐작하지 않는다."""
    turns = state.get("turns") or []
    return bare(text) and bool(memo(state) or len(foods_in((turns[-1] or {}).get("text") if turns else "")) > 1)


def subject(state: dict) -> dict | list[str] | None:
    """바로 앞에서 이야기하던 것 — {'food', 'use'} 하나, 둘 이상이면 이름 목록."""
    from app.services.chat import carry_dish as cd, food_talk

    m = memo(state)
    told = list(food_talk.live(state).get("foods") or []) if food_talk.live_topic(state) else []
    for turn in reversed((state.get("turns") or [])[-4:]):
        stage, text = str((turn or {}).get("stage") or ""), (turn or {}).get("text") or ""
        if cd._MANY.match(stage):
            return None
        foods = foods_in(text)
        if m and (m["food"] in foods or any(f.startswith(m["food"]) for f in foods)):
            return m
        if len(foods) > 1 and not cd._LIST.match(stage):
            return foods[:4]
        if len(foods) == 1:
            return {"food": foods[0]}
        if told:  # 물은 말에 식품 이름이 없으면 답에서 짚은 식품이다 — 여럿이면 고르지 않고 묻는다
            return told[:4] if len(told) > 1 else {"food": told[0]}
        if cd._LIST.match(stage):
            shown = _shown(state)
            return m if m and m["food"] == shown else {"food": shown} if shown else None
    return m or None


def read(text: str | None, before: dict, state: dict, explains: bool = True) -> dict | None:
    """{'kind': 'bare'|'switch', 'food', 'use', 'had'} · {'kind': 'which', 'foods'} · {'kind': 'none'} · None.

    before: note 를 부르기 전의 상태. explains: 설명하는 AI 가 있는가 — 없으면 쓰임을 말한 차례에 바로 상품을 찾는다."""
    from app.services.chat import carry_dish as cd, out_say

    t = _t(text)
    last = _last(state)
    if not last and bare(t) and not _LISTY.search(t):
        return {"kind": "none"}
    if not t or not last or out_say.allergy(t) or state.get("mode") == "recipe" and state.get("recipe_id"):
        return None
    listed = bool(cd._LIST.match(last)) and last not in ("clarify_product", "follow_unclear")
    if bare(t):
        if listed or not (got := subject(state)):  # 목록 바로 뒤의 '상품 추천해 줘'는 그 목록을 다루는 길이 받는다
            return None
        return (
            {"kind": "which", "foods": got}
            if isinstance(got, list)
            else {"kind": "bare", "food": got["food"], "use": got.get("use"), "word": got.get("word")}
        )
    if (want := use_fit.asked(t)) is None or want["use"] in _LEAVE:
        return None
    was = memo(before)
    food = was.get("food") or (_shown(before) if listed else None)
    if not food or not (listed or was):
        return None
    rest = [
        w for w in re.findall(r"[가-힣A-Za-z0-9]+", use_fit._ASKED.sub(" ", use_fit._ASKED_DO.sub(" ", t))) if w != food
    ]
    dish = want["dish"][: -len(want["word"])] if want["dish"].endswith(want["word"]) else ""
    asks = re.search(_DO, t)
    named = foods_in(t)
    if not all(_PLAIN.match(w) for w in rest) or dish and dish != food or named and not asks and explains:
        return None  # 식품까지 적고 부탁하지 않은 말('멸치 볶음에 사용하는 멸치')은 설명하는 길이 답하고 상품을 권한다
    had = (
        {"use": was["use"], "word": was.get("word")}
        if was.get("use") and was.get("use") != want["use"] and re.search(r"도|따로|별도", t)
        else None
    )
    return {"kind": "switch", "food": food, "use": want["use"], "word": want["word"], "had": had}


def ask(got: dict) -> str:
    return f"{name(got) if got.get('use') else got['food']} 추천해 줘"


def _eul(word: str) -> str:
    return word + ("을" if (ord(word[-1]) - 0xAC00) % 28 else "를")


def lead(got: dict) -> str:
    if not got.get("use"):
        return f"앞에서 이야기한 **{got['food']}** 상품으로 찾아봤어요."
    if got.get("had"):
        return f"앞서 본 **{use_fit.label(**got['had'])}** 후보는 그대로 두고, **{name(got)}**{_eul(name(got))[len(name(got)) :]} 따로 찾아봤어요."
    head = "앞에서 말씀하신 대로" if got["kind"] == "bare" else "네,"
    return f"{head} **{name(got)}**{_ro(got['food'])} 찾아봤어요."


def _ro(word: str) -> str:
    return "로" if (ord(word[-1]) - 0xAC00) % 28 in (0, 8) else "으로"


def shown_note(got: dict, res: dict) -> str:
    """첫 줄 뒤에 붙일 말 — 그 쓰임이 적힌 상품이 실제로 나왔을 때만. 없으면 use_fit.none_note 가 없다고 밝힌다."""
    rows = [i for b in res.get("blocks") or [] if b.get("type") == "product_list" for i in b["data"].get("items") or []]
    if use_fit.meat(got["food"]) or not any(i.get("use_fit") for i in rows):
        return ""  # 고기는 표기 없는 것도 같은 줄이다 (use_fit.mark)
    use = use_fit.label(got["use"], got.get("word"))
    return f" 상품명에 {use}{_ro(use)} 볼 수 있는 표기가 있는 상품을 먼저 두었어요."


def which_md(foods: list[str]) -> str:
    return f"앞에서 {' · '.join(f'**{f}**' for f in foods)} 이야기를 함께 했어요. 어느 것의 상품을 찾아 드릴까요?"


def use_question(food: str) -> str:
    return f"**{food}**{'은' if (ord(food[-1]) - 0xAC00) % 28 else '는'} 쓰임에 따라 크기와 가격이 달라요. 어디에 쓰실지 말씀해 주시면 그 쓰임으로 다시 골라 드릴게요."
