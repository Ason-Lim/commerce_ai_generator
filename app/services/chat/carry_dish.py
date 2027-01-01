"""이름 없이 '레시피 알려 주세요'라고 하면 앞에서 보던 음식으로 잇는다 (2026-12-26 사용자 '앞 대화를 잊어버려요').

무엇이 잘못됐나 (밀푀유나베 대화)
- 밀푀유나베 밀키트를 보여 준 뒤 '직접 만들고 싶은데 레시피와 재료를 소개해 주세요'에서 '직접'을 요리 이름으로 읽고 어떤 음식인지 되물었다.
- 손님이 '밀푀유나베'라고 답해도 '직접'의 재료 설명으로 읽어 레시피를 만들지 않았다.
- 떡볶이·부대찌개·잡채도 같았다. 상품 목록 뒤의 '레시피 알려줘'·'만드는 법 알려주세요'·'그냥 내가 만들래'에는 못 알아들었다고 했다.

나눈 일
- asks: 만드는 법을 바라는데 음식 이름이 없는 말인가. 모르는 낱말이 하나라도 있으면 받지 않는다 (새 음식 이름일 수 있다).
- subject: 바로 앞에서 이야기하던 음식. 여러 가지를 함께 보여 준 차례였으면 고르지 않고 묻는다.
- answered: 어떤 음식인지 물은 뒤의 대답.
식품 이름으로 가르는 코드는 없다. 재료(삼겹살·감자)는 레시피 대신 그 재료로 할 요리를 고르게 한다. AI 호출 없음.
"""

from __future__ import annotations

import re

STAGE = "recipe_which"
PENDING = "which_dish"

# 만들겠다는 말 — '재료'·'추천'만으로는 받지 않는다
_COOK = re.compile(
    r"레시피|(?:요리|조리)\s*(?:법|방법|순서)|만드는\s*(?:법|방법|순서|과정)|만드는지|만들기|어떻게\s*(?:만드|만들|요리|해\s*먹)|"
    r"만들고\s*싶|만들어\s*(?:보|볼|봐|먹|줄|주고)|직접\s*(?:만들|해\s*먹|요리)|(?:내가|제가|집에서|우리가)\s*(?:직접\s*|한번\s*)?만들|만들래|만들려|만들게|해\s*먹고\s*싶|해\s*먹을(?:래|게|까|거)|"
    r"해\s*먹으?려|해\s*먹어\s*(?:볼|보)|요리해\s*(?:볼|보|먹)|(?:담가|담궈|끓여|구워|부쳐|볶아|쪄|빚어)\s*(?:볼|보려|먹을|먹으?려|먹고\s*싶)|담글|담그려|"
    r"재료(?:부터|를|만)?\s*(?:먼저\s*)?(?:준비(?:할|하려|해\s*(?:볼|둘))|챙길|챙기려|챙겨\s*(?:볼|둘))"
)
# '사 먹는 대신'·'밀키트 말고' — 사는 쪽을 접는 말은 떼고 읽는다
_INSTEAD = re.compile(
    r"(?:밀키트|완제품|간편식|상품|제품|(?:사|사서|사다)\s*(?:먹)?(?:는|지)\s*(?:거|것|건)?)\s*(?:은|는|을|를)?\s*(?:대신에?|말고|보다는?)\s*"
)
_NOT = re.compile(
    r"만들어\s*[지져진]|비교|차이|말고|빼고|안\s*만들|못\s*만들|만들기\s*(?:싫|귀찮|힘들|어려)|만드는\s*(?:게|것|거|건)\s|(?:사|구매하)는\s*(?:게|것|거|건)"
)
# 이름이 아닌 낱말 — 문장이 모두 이런 낱말이면 음식 이름을 말하지 않은 것
_PLAIN = re.compile(
    r"^(?:"
    r"직접|집|집에서도?|집밥|내가|제가|나도|저도|우리가?|혼자서?|한번|한번쯤|좀|그냥|그럼|그러면|그리고|근데|그런데|혹시|아니|이제|이번엔|이번에는?|차라리|아예|바로|"
    r"이|그|저|이거|그거|저거|이것|그것|이걸|그걸|저걸|이건|그건|이게|그게|요거|요걸|이런|그런|위|위에|위의|앞에서?|아까|방금|보던|본|말한|이대로|"
    r"음식|요리|메뉴|상품|제품|밀키트|"
    r"레시피\S{0,4}|(?:요리|조리)(?:법|방법|순서)?\S{0,4}|(?:법|방법|순서|과정)\S{0,3}|재료\S{0,4}|준비물\S{0,2}|"
    r"담가|담궈|담글\S{0,3}|담그\S{0,3}|끓여|구워|부쳐|볶아|쪄|빚어|부터|먼저|준비\S{0,4}|챙\S{0,4}|먹어|보려고\S?|볼까\S?|볼게\S?|요리해|"
    r"만들\S{0,8}|만드\S{0,4}|해|해서|해먹\S{0,6}|해볼\S{0,4}|해보\S{0,5}|먹고|먹을래\S?|먹으려\S{0,3}|먹을|먹는|건데\S?|거라\S{0,2}|거니까|"
    r"싶\S{0,7}|하고|해요|할래\S?|할게\S?|하려\S{0,5}|수|있\S{0,5}|"
    r"알려\S{0,6}|소개\S{0,7}|추천\S{0,7}|가르쳐\S{0,6}|보여\S{0,6}|설명\S{0,7}|정리\S{0,6}|부탁\S{0,5}|궁금\S{0,5}|찾아\S{0,5}|볼래\S?|줘\S?|주세요|주실래요|주시겠어요|주실|될까요|돼요|되나요|"
    r"어떻게|어떤|뭐|뭐가|뭘|무엇이|무엇을|무슨|필요\S{0,6}|들어가\S{0,4}|간단\S{0,3}|쉽게|쉬운|자세\S{0,3}|맛있게|도|와|과|을|를|"
    r"사고|살|사야|같이|함께|구매\S{0,3}|주문\S{0,3}|네|응|예|아|음|오|"
    r"(?:\d{1,3}|[한두세네]|일|이|삼|사|다섯|여섯)?(?:인분|사람|식구)\S{0,5}|(?:\d{1,3}|[한두세네]|다섯|여섯)?명(?:이|이서|이에요|이야|이고|이서도|정도|만|용|은|분)?|\d{1,3}|한|두|세|네|둘이서?|셋이서?|가족\S{0,3}|온"
    r")$"
)
_ALWAYS_MORE = re.compile(r"다시|다른|더|처음|바꾼|바꿔|\d\s*(?:번|단계)|번째")  # 저마다 받는 길이 있는 말
_BUY_TOO = re.compile(
    r"(?:상품|제품)|재료\S{0,3}\s*(?:도\s*)?(?:같이\s*|함께\s*)?(?:사고|살|사야|구매|주문|찾아)|장보기"
)

# 음식 이름에서 떼는 말 — 파는 모양과 고르는 조건
_FORM = re.compile(
    r"^(?:밀키트|키트|세트|간편식|간편조리|완제품|즉석|즉석식품|레토르트|냉동|냉장|냉동식품|선물|선물용|선물세트|대용량|소용량|가정용|업소용|캠핑용?|"
    r"국산|국내산|수입|수제|추천|가성비|저렴한|인기|유명한|맛있는|상품|제품|\d\S*)$"
)
_WIDE = re.compile(
    r"(?:간식|반찬|안주|과자|디저트|음식|식품|먹거리|먹을거리|요리|메뉴|야식|간편식|밀키트|선물|선물세트|세트|음료|재료|식재료|야채|채소|과일|해산물|고기)$"
)
# 그 자체로는 요리가 아닌 재료 — 낱말 끝으로 본다 ('감자전'·'새우튀김'은 요리)
_RAW = re.compile(
    r"(?:삼겹살|오겹살|목살|앞다리살?|뒷다리살?|등심|안심|채끝|부채살|차돌박이|우삼겹|사태|양지|가슴살|닭다리|닭다리살|생닭|소고기|쇠고기|한우|한돈|돼지고기|닭고기|오리고기|양고기|다짐육|"
    r"새우|오징어|갈치|고등어|삼치|연어|대구|명태|동태|황태|북어|조기|굴|전복|문어|낙지|주꾸미|꼬막|바지락|홍합|가리비|조개|멸치|미역|다시마|게|꽃게|랍스터|방어|광어|우럭|참치|"
    r"버섯|표고|느타리|새송이|팽이|감자|고구마|양파|대파|쪽파|마늘|생강|배추|양배추|당근|애호박|단호박|호박|시금치|콩나물|숙주|부추|깻잎|상추|브로콜리|토마토|오이|가지|연근|우엉|더덕|고추|파프리카|무|봄동|미나리|냉이|"
    r"사과|배|귤|딸기|포도|바나나|복숭아|감|단감|수박|참외|멜론|블루베리|레몬|유자|매실|망고|두부|계란|달걀|쌀|현미|밀가루|콩|팥|치즈|우유|버터|생크림|면|파스타면|떡국떡|"
    r"참기름|들기름|올리브유|올리브오일|식용유|간장|된장|고추장|고춧가루|소금|설탕|식초|액젓)$"
)
# 한 음식을 두고 이야기한 차례 — 상품 목록과 그 목록에 이어진 답
_LIST = re.compile(
    r"^(?:shopping|list_|price_|follow_unclear|clarify_product|budget|compare|brief|product_|shown_|cond_|arrive_|buy_|told_|pick_|fr_unknown_fact|fr_order)"
)
_MANY = re.compile(r"^(?:shopping_hot|shop_broad|season_picks|trend_snack|snack|broad|batch)")
_MENU = re.compile(
    r"^(?:fr_compare|brand_compare|party_menu|meal|menu|dish_ideas|course|kinds|occasion|situation|own_cook|recipe_dough)"
)


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def nameless(words: str | None) -> bool:
    """낱말이 모두 부탁하는 말뿐인가 — '직접'·'집에서 만들'은 요리 이름이 아니다."""
    got = re.findall(r"[가-힣A-Za-z0-9]+", words or "")
    return bool(got) and all(_PLAIN.match(w) for w in got)


def asks(text: str | None) -> bool:
    """만드는 법을 바라는데 음식 이름이 없는 말인가."""
    from app.services.recipe_chat import servings as sv

    t = _INSTEAD.sub("", sv.digits(_t(text)))
    return (
        3 <= len(t) <= 80
        and bool(_COOK.search(t))
        and not _NOT.search(t)
        and not _ALWAYS_MORE.search(t)
        and nameless(t)
    )


def dish_of(query: str | None) -> str | None:
    """찾은 말에서 음식 이름만 — '부대찌개 밀키트' → '부대찌개'. '간식'처럼 넓은 말은 None."""
    words = [w for w in re.findall(r"[가-힣A-Za-z0-9]+", query or "") if not _FORM.match(w)]
    name = " ".join(words)
    if not 2 <= len(name.replace(" ", "")) <= 15 or len(words) > 3 or _WIDE.search(name) or nameless(name):
        return None
    return name


def raw(name: str | None) -> bool:
    return bool(_RAW.search(name or ""))


def _named(text: str) -> str | None:
    """'밀푀유나베가 뭐야?'의 밀푀유나베 — 하나뿐일 때만."""
    from app.services.chat import search_gate, want_food

    got = []
    for w in re.findall(r"[가-힣]+", text):
        name = next(
            (
                x
                for x in (re.sub(r"(?:이란|란|이랑|랑|와|과|하고|으로|로|은|는|이|가|을|를|도|의)$", "", w), w)
                if len(x) >= 2
            ),
            None,
        )
        if name and not _PLAIN.match(w) and (want_food._sure(name) or search_gate.known_food(name)):
            got.append(name)
    got = list(dict.fromkeys(got))
    return dish_of(got[0]) if len(got) == 1 else None


def subject(state: dict) -> str | None:
    """바로 앞에서 이야기하던 음식. 모르거나 여럿이면 None."""
    for turn in reversed((state.get("turns") or [])[-4:]):
        stage = str((turn or {}).get("stage") or "")
        if _MANY.match(stage):
            return None
        if _LIST.match(stage):
            if not (seen := state.get("seen")):
                return dish_of((state.get("want_food") or {}).get("food"))
            return dish_of(seen[-1].get("query"))
        if stage == "with_food" and (base := (state.get("with_food") or {}).get("base")):
            return dish_of(base)
        if _MENU.match(stage):  # 여러 요리를 견주던 차례 — 어느 것인지 모른다
            return None
        if name := _named(turn.get("text") or ""):
            return name
        # '냉동 보관해도 돼?'처럼 이름 없이 물은 차례는 그 앞에서 보던 음식 이야기다
    return None


_PAIR = re.compile(
    r"(?<![가-힣])(?P<a>[가-힣]{2,10}?)(?:이랑|랑|와|과|하고|\s*vs)\s*(?P<b>[가-힣]{2,10}?)(?:의|을|를|은|는|이|가)?(?=\s*(?:중|비교|차이|뭐|어떤|어느|둘|$))"
)


def pair(state: dict) -> list[str]:
    """바로 앞에서 견준 두 음식 — '밀푀유나베와 샤브샤브 비교해 줘' 뒤의 '직접 만들래'는 어느 것인지 묻는다."""
    last = ((state.get("turns") or [{}])[-1] or {}) if state.get("turns") else {}
    if not re.match(r"fr_compare|kind", str(last.get("stage") or "")) or not (
        m := _PAIR.search(last.get("text") or "")
    ):
        return []
    from app.services.chat import want_food

    got = [d for d in (dish_of(m["a"]), dish_of(m["b"])) if d and not raw(d)]
    return got if len(got) == 2 and any(want_food._sure(d) for d in got) else []  # 상표 둘을 견준 말은 아니다


def canonical(dish: str, text: str) -> str:
    """레시피 길이 정확히 읽는 문장. 재료 상품도 바랐으면 함께 적는다."""
    return f"{dish} 레시피와 재료 상품도 추천해 줘" if _BUY_TOO.search(text) else f"{dish} 레시피 알려줘"


_BUY_OR_MAKE = re.compile(
    r"(?:사는|사\s*먹는|구매하는)\s*(?:게|것|거|건|편|쪽)\S{0,2}\s*(?:보다|이랑|랑|하고|과|와|중|나을|좋을|낫).{0,14}(?:만드|만들|해\s*먹)|"
    r"(?:만드는|만들어\s*먹는|해\s*먹는)\s*(?:게|것|거|건|편|쪽)\S{0,2}\s*(?:보다|이랑|랑|하고|과|와|중|나을|좋을|낫).{0,14}(?:사는|사\s*먹)|"
    r"사는\s*(?:것|거)보다\s*(?:직접\s*)?(?:만드|만들|해\s*먹)"
)


def buy_or_make(text: str | None) -> bool:
    """'사는 것보다 만드는 게 나을까?' — 상품을 다시 찾는 말이 아니라 둘을 견주는 말."""
    return len(_t(text)) <= 50 and bool(_BUY_OR_MAKE.search(_t(text)))


def buy_or_make_md(dish: str) -> str:
    return (
        f"**{dish}**, 이렇게 나눠 보시면 돼요.\n\n"
        "- **사는 쪽**: 손질과 계량이 줄어요. 빨리 드시고 싶거나 한 번만 드실 때 편해요.\n"
        "- **만드는 쪽**: 재료와 간, 양을 원하는 대로 맞출 수 있어요. 집에 양념과 재료가 이미 있을 때 좋아요.\n\n"
        "양념까지 모두 새로 사면 만드는 쪽이 더 들 수도 있어요. 레시피를 연 뒤 집에 없는 재료를 알려 주시면 살 것만 추려 드릴게요."
    )


_ITEMS = re.compile(
    r"^(?:(?:그럼|이제|그러면|좋아)\s*)?(?:그\s*)?재료(?:들)?\s*(?:상품)?\s*(?:도|를|을|는)?\s*(?:같이\s*|함께\s*|좀\s*|다\s*)*(?:상품\S?\s*)?"
    r"(?:찾아|추천|보여|사고\s*싶|살래|주문|구매)\S{0,4}\s*(?:줘|주세요|요|해\s*줘|해\s*주세요)?[.!~\s]*$"
)


def items(text: str | None) -> bool:
    """레시피를 연 채 '재료 상품도 찾아줘' — 그 레시피의 재료다 (전에는 어떤 식품인지 되물었다)."""
    return bool(_ITEMS.match(_t(text)))


def answered(text: str | None, state: dict) -> str | None:
    """어떤 음식인지 물은 뒤의 대답 — '밀푀유나베'·'떡볶이요'."""
    from app.services.recipe_chat.service import plausible_dish

    pending = state.get("pending") or {}
    stuck = pending.get("type") == "ai_recipe_detail" and nameless(
        pending.get("dish")
    )  # 고치기 전에 '직접'으로 멈춘 대화
    if pending.get("type") != PENDING and not stuck:
        return None
    t = re.sub(r"[\s.!~]+$", "", _t(text))
    t = re.sub(r"^(?:아\s*|음\s*|네\s*)", "", t)
    if (options := pending.get("options") or []) and len(t) <= 20:
        for i, name in enumerate(options):
            others = [o for o in options if o != name]
            if name in t and not any(o in t for o in others) and not re.search(r"말고|빼고|싫", t):
                return name
            if re.match((r"첫|앞|전자", r"두\s*번|뒤|후자")[i], t):
                return name
    t = re.sub(r"(?<=볶이|구이|말이|오이)요$", "", t)  # '떡볶이요'를 '떡볶'으로 자르지 않는다
    if not re.search(r"(?:볶이|구이|말이|오이)$", t):
        t = re.sub(r"(?:이에요|예요|이요|요|입니다|이야)$", "", t).strip()
    if not re.fullmatch(r"[가-힣A-Za-z]{2,12}(?: [가-힣A-Za-z]{1,10}){0,2}", t) or not plausible_dish(t):
        return None
    return dish_of(t)


_WITH = re.compile(
    r"^(?P<head>(?:그럼|그러면|그리고|혹시)\s+)?(?:이거|그거|이것|그것|여기|거기)\s*(?P<j>이?랑|하고|와|과|에)\s*(?=(?:같이|함께|잘|곁들|어울))"
)


def point(text: str, state: dict) -> str:
    """'이거랑 어울리는 반찬' → '밀푀유나베랑 어울리는 반찬' — '이거 반찬'을 찾던 것 (2026-12-26)."""
    if not (m := _WITH.search(text)) or not (name := subject(state)):
        return text
    j = m["j"]
    if j in ("랑", "이랑", "와", "과"):
        jong = (ord(name[-1]) - 0xAC00) % 28 if "가" <= name[-1] <= "힣" else 0
        j = (
            "하고"
            if name.endswith("이")
            else ("이랑" if jong else "랑")
            if j.endswith("랑")
            else ("과" if jong else "와")
        )  # '떡볶이랑'은 '떡볶'으로 읽힌다
    return f"{m['head'] or ''}{name}{j} {text[m.end() :]}"
