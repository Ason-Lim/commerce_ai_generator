"""하던 식품 이야기에 이어서 묻는 말 — 상품을 찾지 않고 답한다 (2026-12-30 대화 점검).

미역국 끓이는 법을 알려 준 뒤 '소고기 대신 뭐 넣어도 돼?'에 즉석 미역국을 보였고, 냉동 새우를 보다가 '이거 해동은 어떻게 해?'는
못 알아들었다. 무엇에 대한 물음인지는 바로 앞 이야기(주제)나 보던 식품에서 가져오고, 답은 food_talk 의 검사를 거친다.

받지 않는 말: 찾기·값·주문, 보여 준 상품을 번호로 짚은 말, 먹어도 되는지, 건강과 알레르기. 저마다의 길이 있다.
"""

from __future__ import annotations

import re

_BUY = re.compile(
    r"추천|찾아|골라|보여\s*(?:줘|주)|사고\s*싶|살래|살까|사려|살\s*(?:거|건|것|만)|파는|주문|결제|배송|환불|교환|반품|쿠팡|최저가|가격|비싸|비싼|싸(?:게|요|다|니|네)|더\s*싼|얼마(?!나)|얼마예요|"
    r"\d\s*원|만\s*원|천\s*원|상품|제품|밀키트|브랜드|후기|리뷰|평점|재고|예산|레시피|조건|처음부터|취소|생겼|생김새|사진|이미지|영상|유튜브|블로그"
)
_POINT = re.compile(r"\d\s*번(?!\s*(?:씩|정도|데|삶|헹))|(?:첫|두|세|네)\s*번째|이\s*중|그\s*중|둘\s*중|몇\s*번")
_SAFE = re.compile(
    r"(?:먹어|마셔|드셔)\s*도|(?:먹|마시)으?면\s*(?:안|괜찮|탈)|상했|상한|곰팡|쉰\s*내|냄새(?:가|는)?\s*(?:나|이상)|유통\s*기한|소비\s*기한|며칠"
)
_HEALTH = re.compile(
    r"당뇨|혈압|혈당|임신|임산부|수유|환자|질환|수술|검사|약\s*먹|아기|아가(?!미)|신생아|다이어트|칼로리|열량|영양|효능|살\s*(?:찌|빠)"
)

# 하던 이야기 안에서만 묻는 말로 읽히는 것
_SWAP = re.compile(
    r"대신|(?:으로|로)\s*(?:하|바꾸|만들|끓이|대체하|쓰|넣으)면|빼(?:고|면)\s*(?:\S+\s*){0,2}(?:돼|되|괜찮|맛)|없(?:으면|이)\s*(?:\S+\s*){0,2}(?:돼|되|괜찮|어떻게|안)|안\s*넣(?:어도|으면)|없으면\s*[?？~.]*$"
)
_MAY = re.compile(
    r"^[가-힣]{2,8}(?:은|는)\s*(?:돼|되나|안\s*돼|괜찮)\S{0,2}\s*[?？~.]*$|(?:도|어도|아도|여도)\s*(?:돼|되(?:나|요|는|지|려|죠)|될|괜찮|ㄱㅊ|갠찮|괜춘|좋(?:아|을|나)|어울|맛있)"
)
_WHAT = re.compile(
    r"뭐가\s*(?:더\s*|제일\s*|가장\s*)?(?:달라|다르|다른|나아|낫|나은|좋|맞|어울)|뭘\s*(?:더\s*)?(?:넣|써|쓰|곁들|뿌)|뭐\s*(?:더\s*)?(?:넣|써|쓰|곁들|뿌)|어떤\s*(?:게|걸|것)|어느\s*(?:게|쪽|것)|차이|달라(?:져|지|요|$|\?)|어울"
)
_HOW = re.compile(
    r"어떻게|어케|어떡|왜(?!\s*(?:이거|이걸|그걸|추천|골))|언제\s*(?:넣|빼|뒤집|불|꺼|건지)|몇\s*(?:분|시간|도(?!\s)|도에|숟|컵|스푼|큰술)|얼마나\s*(?:\S+\s*)?(?:익|끓|삶|굽|구|불|볶|담|재|두|넣|오래|걸)|순서|방법|요령|비법|(?:하는|굽는|끓이는|삶는|푸는|녹이는)\s*법"
)
_BARE = re.compile(
    r"^(?:그럼|그러면|그리고|근데|그런데|아)?\s*(?P<f>[가-힣]{2,8}(?:\s[가-힣]{1,6})?)(?:은|는)\s*(?:요)?\s*[?？]*$"
)
_BARE_NOT = re.compile(
    r"^(?:그것|그거|이것|이거|저것|저거|오늘|내일|나|저|우리|가격|배송|이건|그건|다른|나머지|상품|거기|여기|지금|예산|조건)$"
)
# 상품을 보던 대화에서도 물음으로 받는 일 — 그 식품을 다루는 법
_HANDLE = re.compile(
    r"해동|녹(?:이|여)|보관|손질|씻|헹|데치|데쳐|삶|찌(?:는|면|려|나)|쪄|굽|구워|구우|볶|튀기|튀겨|끓|익히|익혀|데우|데워|에어\s*프라이어|에프|전자레인지|자르|잘라|썰|벗기|까(?:는|려|야)|불리|불려|재워|재우|간(?:을|은)\s*(?:어떻게|해)"
)
_SHOP_STAGES = ("shopping", "list_", "cond_changed", "item_", "product_", "want_", "seen_")
_EXPLAINED = ("fr_explain", "fr_compare")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _open(t: str) -> bool:
    from app.services.chat import out_say

    return not (
        not 3 <= len(t) <= 70 or _BUY.search(t) or _POINT.search(t) or _SAFE.search(t) or _HEALTH.search(t) or out_say.allergy(t)
    )  # fmt: skip


def talking(state: dict | None) -> str | None:
    """바로 앞에서 말로 답하던 식품 이야기의 주제."""
    from app.services.chat import food_talk

    if topic := food_talk.live_topic(state):
        return topic
    turns = (state or {}).get("turns") or []
    last = turns[-1] if turns else {}
    return _t(last.get("text"))[:60] or None if last.get("stage") in _EXPLAINED else None


def in_talk(text: str | None, state: dict | None) -> str | None:
    """식품 설명이나 조리법을 답한 바로 다음에 이어 묻는 말이면 그 주제."""
    t = _t(text)
    if not (topic := talking(state)) or not _open(t):
        return None
    m = _BARE.match(t)
    bare = bool(m) and not _BARE_NOT.match(m["f"])
    return topic if bare or any(rx.search(t) for rx in (_SWAP, _MAY, _WHAT, _HOW)) else None


def on_goods(text: str | None, state: dict | None) -> str | None:
    """상품을 보던 대화에서 그 식품을 다루는 법을 묻는 말이면 그 식품 이름. 다른 식품 이름을 대면 받지 않는다."""
    from app.services.chat import cond_change, first_read, search_gate

    t, s = _t(text), state or {}
    turns = s.get("turns") or []
    last = str((turns[-1] or {}).get("stage") or "") if turns else ""
    if (
        not last.startswith(_SHOP_STAGES)
        or first_read.busy(s)
        or not _open(t)
        or not (_HOW.search(t) and _HANDLE.search(t))
    ):
        return None
    food = cond_change.food_of(s)
    if not food or (new := search_gate.new_food(t, food)) and new is not True and str(new) not in food:
        return None
    return food


# ── 살 것만 ───────────────────────────────────────────────────────────────────────────────────────────────────────
_ONLY_BUY = re.compile(
    r"^(?:(?:그럼|그러면|이제|아|좋아|ㅇㅋ|오케이|네|응)[,.\s]*)*(?:내가\s*)?(?:살|사야\s*(?:할|하는|될|되는)|장\s*볼|필요한|준비할)\s*(?:것|거|걸|재료)(?:들)?(?:만|은|는|을|를|도)?\s*(?:좀\s*|다\s*)?"
    r"(?:적어|정리|알려|뽑아|써|모아|목록|리스트)\S*(?:\s*(?:만들어|해|좀))?(?:\s*(?:줘|줘요|주세요|줄래\S*|부탁\S*))?\s*[.!?~]*$"
)
_COOK_SAY = re.compile(r"(?:끓이|끓여|만드|만들|볶|굽|구워|찌|조리|무치|부치)\S*|레시피|\d+\s*인분")


def only_buy(text: str | None) -> bool:
    return bool(_ONLY_BUY.match(_t(text)))


def dish_to_buy(text: str | None, state: dict | None) -> str | None:
    """요리 이야기를 하다가 '그럼 살 것만 적어줘' — 그 요리 이름. 정해지지 않으면 None."""
    from app.services.chat import shop_list
    from app.services.recipe_chat.service import RecipeChat, plausible_dish

    if not _ONLY_BUY.match(_t(text)) or not (topic := talking(state)):
        return None
    said = [_t((x or {}).get("text")) for x in reversed(((state or {}).get("turns") or [])[-5:])]
    known = sorted(shop_list.table()["dishes"], key=len, reverse=True)
    for line in [*[x for x in said if _COOK_SAY.search(x)], topic]:
        if hit := next((d for d in known if len(d) >= 3 and d.replace(" ", "") in line.replace(" ", "")), None):
            return hit
        if _COOK_SAY.search(line) and plausible_dish(dish := RecipeChat._dish_from(line)):
            return dish
    return None
