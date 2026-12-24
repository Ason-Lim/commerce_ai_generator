"""케이크·만들기 키트 — 손님이 찾는 것과 상품명이 가리키는 것의 종류를 가른다 (2026-12-24 사용자 PDF).

왜: '크리스마스 케익'에 쿠키가 1~3위로, '케익 만들기 키트'에는 레시피가 나왔다. 상품명에 같은 낱말이 있다는 것과
같은 종류의 상품이라는 것은 다르다. 가격보다 먼저 종류를 맞춘다.

종류(form)
- done: 바로 먹는 완제품   - kit: 만들기·꾸미기 키트   - sheet: 케이크 시트(빵만)   - mix: 믹스·가루
- deco: 먹는 장식·초·토퍼   - box: 상자·틀·받침 같은 도구   - snack: 케이크 이름의 과자(몽쉘 류)   - other: 그 밖

모두 상품명 표기로만 본다. 사진이나 상세 설명은 보지 않으므로, 구성이 이름에 없으면 '확인 필요'로 둔다.
"""

from __future__ import annotations

import re

# ── 표기 ────────────────────────────────────────────────────────────────────
# '케익'·'케잌'·'케잇' → '케이크'. '케익팩토리' 같은 가게 이름은 그대로 둔다 — 뒤에 조사나 아는 낱말이 올 때만 바꾼다.
_AFTER = r"만들|만드|키트|세트|시트|상자|박스|토퍼|장식|믹스|초(?![가-힣])|틀|추천|말고|류(?![가-힣])|용(?![가-힣])|꾸미|데코|완제|없|있|먹|찾|사(?:고|줘|려)"
_JOSA = {
    "은": "는",
    "이": "가",
    "을": "를",
    "과": "와",
    "으로": "로",
    "이랑": "랑",
    "이나": "나",
    "이요": "요",
    "이야": "야",
    "이에요": "예요",
}
_SPELL = re.compile(
    r"케(?:익|잌|잇|읶)(?:(?P<j>이에요|으로|이랑|이나|이요|이야|은|이|을|과)(?![가-힣])|(?=$|[^가-힣]|(?:도|만|의|에|처럼|보다|부터|까지|"
    + _AFTER
    + r")))"
)


def spell(text: str | None) -> str:
    """'크리스마스 케익으로' → '크리스마스 케이크로'."""
    return _SPELL.sub(lambda m: "케이크" + _JOSA.get(m["j"] or "", ""), text or "")


def _flat(text: str | None) -> str:
    return re.sub(r"\s+", "", spell(text))


# ── 상품명 → 종류 ────────────────────────────────────────────────────────────
# 앞의 것이 먼저다 — '컵케이크'를 '케이크'로, '과자집'을 '과자'로 읽지 않게
ITEMS = ("컵케이크", "케이크", "쿠키", "과자집", "쿠키하우스", "진저브레드", "마카롱", "초콜릿", "머핀", "브라우니", "타르트", "도넛",
         "화과자", "송편", "떡", "모찌", "빵", "피자", "아이스크림", "빙수", "사탕", "젤리", "빼빼로")  # fmt: skip
_ITEM = "|".join(ITEMS)
_PET = re.compile(r"강아지|반려|애견|애묘|고양이|펫케이크|멍")
_TOY = re.compile(
    r"미니어처|점토|클레이|비누|양초|캔들|장난감|소꿉|펠트|블록|스티커|종이|인형|뜨개|레진|슬라임|색칠|수건|타월|기저귀|지우개|촉감"
)
_PANCAKE = re.compile(r"(?:팬|핫)케이크")
_FISH = re.compile(
    r"(?:피시|피쉬|크랩|라이스|오뎅|어묵|고기|한우|육회)케이크|(?:한우|소고기|돼지고기|육회).*케이크|떡케이크떡볶이"
)
_MAKE = re.compile(r"만들기|만드는|꾸미기|DIY|디아이와이|(?<!밀)키트", re.I)
_MAKE_ITEM = re.compile(rf"({_ITEM})(?:하우스)?(?:만들기|만드는|꾸미기|DIY|키트)|DIY({_ITEM})", re.I)
_FOOD_PART = re.compile(
    r"시트|크림|초콜릿|초코|믹스|반죽|생지|재료|스프링클|레터링|글루텐|앙금|쌀가루|슈가|마시멜로|아이싱"
)
_TOOL = re.compile(
    r"돌림판|회전판|짤주머니|깍지|스패[튤츌]라|스패출러|몰드|실리콘틀|케이크틀|빵틀|[가-힣]*커터|주걱|거품기|무스링|무스띠|도구세트"
)
# '(아이스박스 무료)'·'상자 포함'은 상품이 상자라는 뜻이 아니다
_BOX = re.compile(
    r"(?:케이크|떡|쿠키|머핀)(?:용|포장|선물|보관|운반|이동)*(?:상자|박스|케이스|용기|받침|판(?![가-힣])|돔|스탠드|접시|트레이|칼|나이프|커팅기|캐리어)(?!포함|증정|무료)"
)
_DECO = re.compile(
    r"토퍼(?!펙트|포함|증정|무료)|가랜드|갈란드|케이크(?:장식|데코|초(?![가-힣])|촛불|픽(?![가-힣]))|(?:생일|숫자|이벤트)초(?![가-힣])|(?:장식|데코)(?:용|재료|용품|픽|토핑)"
    r"|스프링클|초코펜|아이싱펜|식용(?:꽃|진주|글리터|금박|펜|색소)|슈가(?:펄|데코|크래프트)|데코(?:펜|슈가|스노우)"
)
_DECO_NOT_FOOD = re.compile(
    r"토퍼(?!펙트)|가랜드|갈란드|촛불|(?:생일|숫자|이벤트|케이크)초(?![가-힣])|픽(?![가-힣])|풍선|플래그|조화|모형"
)
_MIX = re.compile(r"믹스(?!베리|넛|과일|드)|프리믹스|가루|파우더(?!리)")
_SHEET = re.compile(r"시트|제누와즈|제노와즈")
_SNACK = re.compile(
    r"몽쉘|오예스|초코파이|카스타드|후레쉬베리|빅파이|롱스|하이면|봉지과자|스낵|케이크(?:맛|향|모양|과자)|케이크쿠키|과자케이크"
)
_CAKE = re.compile(
    r"케이크|바움쿠헨|티라미수|티라미스|갸또|가토|몽블랑|자허토르테|부쉬드노엘|뷔슈드노엘|밀크레이프|크레이프"
)
_COOKIE = re.compile(r"쿠키|비스킷|과자")
_CAKE_SHOP = re.compile(r"케익(?:팩토리|하우스)")


def kind(title: str | None) -> tuple[str | None, str]:
    """상품명 → (품목, 종류). 품목을 모르면 None."""
    t = _flat(title)
    if _PET.search(t):
        return None, "other"
    if _PANCAKE.search(t):
        return "팬케이크", "mix" if _MIX.search(t) else "other"
    if _FISH.search(t):
        return None, "other"
    if _MAKE.search(t):
        if _TOY.search(t):
            return None, "other"
        if _TOOL.search(t) and not _FOOD_PART.search(t):
            return None, "box"
        # 무엇을 만드는 키트인지는 '만들기' 바로 앞 낱말로 — '쿠키만들기 키트 … 케이크상자'는 쿠키 키트다
        if m := _MAKE_ITEM.search(t):
            return m.group(1) or m.group(2), "kit"
        return next((w for w in ITEMS if w in _BOX.sub("", t)), None), "kit"
    if _TOY.search(t):
        return None, "other"
    if _BOX.search(t) or _TOOL.search(t):
        return None, "box"
    if _MIX.search(t):
        return next((w for w in ITEMS if w in t), None), "mix"
    if _SHEET.search(t):
        return "케이크", "sheet"
    if _SNACK.search(t):
        return None, "snack"
    if _DECO.search(t):
        return "케이크", "deco"
    if _CAKE.search(t):
        # '바움쿠헨 쿠키 세트'처럼 과자가 함께 적힌 것은 케이크라고 확신할 수 없지만, 케이크 이름이 있으면 후보로 둔다
        return "케이크", "done"
    if _COOKIE.search(t):
        return "쿠키", "snack"
    # '케익팩토리 메리크리스마스' — 가게 이름만 케이크고 다른 품목이 적혀 있지 않으면 케이크로 본다 (12-24 실제 쿠팡 상품)
    if _CAKE_SHOP.search(t) and not any(w in t for w in ITEMS):
        return "케이크", "done"
    return None, "other"


# ── 손님 말 → 찾는 것 ─────────────────────────────────────────────────────────
_KIT_SAY = re.compile(
    rf"(?P<item>{_ITEM})?\s*(?:을|를)?\s*(?:집에서\s*|직접\s*)?(?:(?:만들기|만드는|만들|꾸미기|꾸미는|DIY|디아이와이)\s*(?:용\s*)?(?:키트|킷|세트|셋트|상품|패키지|박스|체험\S*)|(?<![밀가-힣])키트|(?<=케이크)\s?키트|(?<=쿠키)\s?키트)",
    re.I,
)
_HOW = re.compile(r"만드는\s*(?:법|방법|순서)|레시피|어떻게\s*만들|조리법|(?:집에서|직접)\s*만들어\s*볼")
_SHEET_SAY = re.compile(r"(?:케이크|제누와즈|초코|바닐라)\s*시트|제누와즈")
_DECO_SAY = re.compile(
    r"(?:케이크|쿠키)\s*(?:는|은)?\s*(?:이미\s*)?(?:있고|있으니|있어서|있는데|샀고|샀는데).{0,12}(?:장식|꾸밀|데코|토핑)|(?:케이크|쿠키)\s*(?:용\s*)?(?:장식|데코|꾸밀|토퍼|토핑|꾸미기\s*재료)"
)
_BOX_SAY = re.compile(r"케이크\s*(?:용\s*)?(?:포장\s*)?(?:상자|박스|틀|받침|스탠드|돌림판|칼|나이프|보관함|돔)")
_CAKE_SAY = re.compile(r"(?<!팬)(?<!핫)(?<!쌀)(?<!떡)(?<!컵)(?<!피시)케이크")
_MIX_SAY = re.compile(r"믹스|가루|파우더|반죽|재료")
_SEASON = ("크리스마스", "핼러윈", "할로윈", "발렌타인", "밸런타인")  # 이때만 파는 상품이라 상품명 표기를 본다
_EVENT = re.compile(
    r"크리스마스|성탄절?|생일|발렌타인|밸런타인|화이트데이|핼러윈|할로윈|어린이날|어버이날|돌잔치|졸업|입학|결혼기념일"
)
_NO_OVEN = re.compile(
    r"(?:노\s*오븐|오븐\s*(?:이|은|도)?\s*(?:없|안\s*(?:써|쓰|돼|되)|못|필요\s*없)|굽(?:지\s*(?:않|말|못)|기는?\s*(?:싫|말고|힘들))|안\s*굽)"
)
_DECORATE = re.compile(
    r"꾸미기\s*만|꾸미기만|꾸미는\s*(?:것|거|걸)\s*만|장식만\s*(?:하|할)|꾸미기(?:형|용)|꾸미기\s*키트"
)
_MAKER = re.compile(r"제과점|빵집|베이커리|과자점|동네\s*가게")


def read(text: str | None) -> dict | None:
    """'크리스마스 케익 만들기 키트' → {"form": "kit", "item": "케이크", "event": "크리스마스", …}. 케이크·키트 말이 아니면 None."""
    t = spell(text)
    if _PET.search(t) or re.search(r"밀\s*키트", t) or _TOY.search(re.sub(r"\s+", "", t)):
        return None
    form = item = None
    if (m := _KIT_SAY.search(t)) and not _HOW.search(t):
        form = "kit"
        item = m["item"] or next((w for w in ITEMS if w in t), None) or _other_item(t)
        if item is None or _PANCAKE.search(_flat(t)):
            return None  # 무엇을 만드는 키트인지는 부르는 쪽이 앞 대화에서 채운다
    elif _BOX_SAY.search(t):
        form, item = "box", "케이크"
    elif re.search(r"만들(?:기|고|려|어)", t):
        return None
    elif _DECO_SAY.search(t):
        form, item = "deco", "케이크"
    elif _SHEET_SAY.search(t):
        form, item = "sheet", "케이크"
    elif (
        _CAKE_SAY.search(t)
        and not _HOW.search(t)
        and not _MIX_SAY.search(t)
        and not re.search(r"만들|케이크\s*(?:맛|향|모양)", t)
    ):
        form, item = "done", "케이크"
    if form is None:
        return None
    ev = _EVENT.search(re.sub(r"성탄절?", "크리스마스", t))
    return {"form": form, "item": item, "event": ev.group(0) if ev else None, "no_oven": bool(_NO_OVEN.search(t)),
            "decorate": bool(_DECORATE.search(t)), "maker": bool(_MAKER.search(t))}  # fmt: skip


def _other_item(t: str) -> str | None:
    """표에 없는 음식의 키트('김치 만들기 키트') — 아는 식품 이름일 때만. 술은 받지 않는다."""
    from app.services.chat import search_gate

    m = re.search(r"([가-힣]{2,7})\s*(?:을|를)?\s*(?:만들기|만드는|DIY)", t)
    word = m.group(1) if m else ""
    return (
        word
        if word and not re.search(r"술|막걸리|맥주|와인|소주|담금", word) and search_gate.known_food(word)
        else None
    )


def bare_kit(text: str | None) -> bool:
    """무엇을 만드는지 말하지 않은 '만드는 키트' — 앞에서 보던 품목으로 잇는다."""
    t = spell(text)
    return (
        bool(_KIT_SAY.search(t))
        and not _HOW.search(t)
        and not re.search(r"밀\s*키트|[가-힣]{2,}\s*(?:만들기|DIY)", t)
        and not any(w in t for w in ITEMS)
    )


def ask_of(want: dict, tail: str = "추천해 줘") -> str:
    """찾는 것 → 다시 읽어도 같은 뜻이 되는 한 문장."""
    head = [want["event"]] if want.get("event") else []
    if want["form"] == "kit":
        cond = ["오븐 없이"] if want.get("no_oven") else []
        cond += ["꾸미기만 하는"] if want.get("decorate") else []
        return " ".join([*cond, *head, f"{want['item']} 만들기 키트", tail]).strip()
    name = (
        {"sheet": "케이크 시트", "deco": "케이크 장식", "box": "케이크 상자"}.get(want["form"])
        or want.get("name")
        or "케이크"
    )
    return " ".join([*head, *(["제과점"] if want.get("maker") else []), name, tail]).strip()


# '크리스마스에 먹을 케이크 추천해 줘' — 긴 문장은 검색어가 '크리스마스'만 남기도 한다
_CAKE_WANTED = re.compile(
    r"케이크(?:로|를|도|만)?\s*(?:[\d,]+\s*(?:만\s*)?원|추천|찾|보여|보고|검색|골라|있|없|사고|살|주문|좀|하나|$)"
)


def asked(text: str, query: str) -> dict | None:
    """검색에 쓸 뜻 — '케이크랑 먹을 커피'처럼 찾는 것이 케이크가 아니면 None."""
    want = read(text)
    if want and want["form"] == "done" and "케이크" not in spell(query) and not _CAKE_WANTED.search(spell(text)):
        return None
    return want


def query_of(want: dict, query: str) -> str:
    """쇼핑몰에 보낼 검색어."""
    head = f"{want['event']} " if want.get("event") else ""
    if want["form"] == "kit":
        return f"{head}{want['item']} 만들기 키트"
    if want["form"] == "sheet":
        flavor = re.search(r"초코|바닐라|녹차|말차|딸기|쌀", spell(query))
        return f"{flavor.group(0) + ' ' if flavor else ''}케이크 시트"
    if want["form"] == "deco":
        return "케이크 장식"
    # 완제품 — 맛 이름은 두고, 가게 종류와 꾸밈말, 조사만 뗀다
    q = re.sub(
        r"(?:동네\s*)?(?:제과점|빵집|베이커리|과자점)(?:에서|의)?\s*|완제품\s*|(?:사는|파는|시판|그냥|걍)\s*",
        "",
        spell(query),
    ).strip()
    q = re.sub(r"(?<=케이크)(?:로|를|는|가|도|만|요|야)(?=\s|$)", "", q)
    return q if "케이크" in q else f"{head}케이크"


def more_query(want: dict, query: str) -> str | None:
    """맞는 종류가 적을 때 한 번 더 찾을 말."""
    if want["form"] == "kit":
        return f"{want['item']} 만들기 세트" if not want.get("event") else f"{want['item']} 만들기 키트"
    if want["form"] == "deco":
        return "케이크 스프링클"
    if want["form"] == "done" and want.get("event") and query != "케이크":
        return "케이크"
    return None


_NAMES = {"done": "완제품 케이크", "kit": "만들기 키트", "sheet": "케이크 시트", "mix": "믹스·가루", "deco": "장식", "box": "상자·도구",
          "snack": "쿠키·과자", "other": "다른 상품"}  # fmt: skip


def fits(want: dict, title: str | None) -> bool:
    item, form = kind(title)
    if form == "kit" and want["form"] == "kit" and want["item"] not in ITEMS:
        return want["item"] in _flat(title)
    if form != want["form"]:
        return False
    if form == "deco":
        return not _DECO_NOT_FOOD.search(_flat(title))
    if form != "kit":
        return True
    same = {"케이크": ("케이크", "컵케이크"), "쿠키": ("쿠키", "과자집", "쿠키하우스", "진저브레드")}.get(
        want["item"], (want["item"],)
    )
    return item in same


def same_cake(query: str, title: str | None) -> bool:
    """'케이크'·'크리스마스 케이크'면 바움쿠헨·티라미수·'치즈케익'도 관련 상품이다. 맛을 말했으면('딸기 케이크') 그 맛이 이름에 있어야 한다."""
    left = re.sub(r"케이크|추천|" + _EVENT.pattern, "", _flat(query))
    return kind(title)[1] == "done" and left in _flat(title)


# '베이킹'만으로는 굽는 상품인지 알 수 없다 — 상표('웰베이킹')나 '도시락케이크 … 베이킹키트'처럼도 쓴다
_BAKED = re.compile(r"믹스|반죽|오븐|굽기|구워|생지|박력|베이킹(?:파우더|소다)")
_READY = re.compile(r"시트|제누와즈|꾸미기|레터링")


def kit_way(title: str | None) -> str | None:
    """키트가 꾸미기형('ready')인지 굽기형('bake')인지 — 상품명에 단서가 없으면 None."""
    t = _flat(title)
    if re.search(r"노오븐|오븐없이|오븐필요없", t):
        return "ready"
    if _BAKED.search(t):
        return "bake"
    return "ready" if _READY.search(t) else None


_PARTS = (("시트", r"시트|제누와즈"), ("크림", r"크림|휘핑"), ("초콜릿", r"초콜릿|초코"), ("과일", r"딸기|과일|망고|블루베리|체리|샤인머스캣"),
          ("장식", r"토퍼|스프링클|레터링|데코|장식|마시멜로"), ("상자", r"상자|박스"))  # fmt: skip
_SIZE = re.compile(r"(?:미니|\d+\s*호|\d+\s*(?:인분|인용)|1인|[lL]\s*사이즈)")


def _no_side(title: str | None) -> str:
    return re.sub(r"\([^)]*(?:아이스\s*박스|배송|출고|주문)[^)]*\)|아이스\s*박스", " ", spell(title))


def parts(title: str | None) -> list[str]:
    """상품명에 적힌 구성."""
    t = _no_side(title)
    return [name for name, rx in _PARTS if re.search(rx, t)]


def sizes(title: str | None) -> list[str]:
    return list(dict.fromkeys(re.sub(r"\s+", "", m) for m in _SIZE.findall(_no_side(title))))


def made_of(want: dict, title: str | None) -> str:
    """카드 한 장에 붙일 설명 — 상품명에 적힌 크기와 구성, 나머지는 확인할 것."""
    size, have = sizes(title), parts(title) if want["form"] == "kit" else []
    if size or have:
        head = "크기와 구성" if size and have else "크기" if size else "구성"
        return f"상품명에 적힌 {head}: {' · '.join([*size, *have])}"
    return "크기와 구성이 상품명에 없어요. 판매처에서 확인해 주세요"


def split(want: dict, cards: list[dict], keep: frozenset | set = frozenset()) -> tuple[list[dict], dict]:
    """맞는 종류만 남기고, 뺀 것은 종류별로 센다. 크기·구성이 다른 상품이라 100g당 값은 견주지 않는다."""
    kept, dropped = [], {}
    for c in cards:
        title = c.get("title")
        if c.get("key") not in keep and not fits(want, title):
            form = kind(title)[1]
            dropped[form if form != want["form"] else "other"] = (
                dropped.get(form if form != want["form"] else "other", 0) + 1
            )
            continue
        if want["form"] == "kit" and (want.get("no_oven") or want.get("decorate")) and kit_way(title) == "bake":
            dropped["bake"] = dropped.get("bake", 0) + 1
            continue
        kept.append(
            dict(
                c,
                per100g=None,
                per100ml=None,
                per_unit=None,
                price_compare_blocked="bake_size",
                made_of=made_of(want, title),
            )
        )
    if want.get("maker") and not any(maker_of(c.get("title")) for c in kept):
        want = dict(want, maker=False)  # 한 개도 없으면 앞에 둘 것도 없다 — 없다는 말은 note 가 한다
    return [_mark(want, c) for c in kept], dropped


def _mark(want: dict, card: dict) -> dict:
    """말한 조건이 상품명에서 확인되지 않으면 까닭을 붙인다 (explain.choose 가 확인되는 상품을 앞에 둔다)."""
    title = card.get("title")
    if want["form"] == "kit" and (want.get("no_oven") or want.get("decorate")) and kit_way(title) is None:
        return dict(card, off_ask="오븐 없이 꾸미기만 하는 키트인지 상품명으로는 알 수 없어요")
    if want.get("maker") and not maker_of(title):
        return dict(card, off_ask="상품명에 제과점 이름이 없어요")
    if want["form"] == "kit" and (want.get("no_oven") or want.get("decorate")):
        return card
    if want.get("event") and want["event"] in _SEASON and want["event"] not in _flat(title):
        return dict(card, off_ask=f"상품명에 '{want['event']}' 표기가 없어요")
    return card


_MAKER_NAME = re.compile(
    r"[가-힣A-Za-z]{1,10}(?:제과점|제과|베이커리|과자점|제빵소|빵집)|[가-힣A-Za-z]{0,10}(?:케익|케이크)(?:팩토리|하우스)"
)


def maker_of(title: str | None) -> str | None:
    """상품명에 적힌 제과점 이름 — 실제 판매자인지는 확인하지 못한다."""
    m = _MAKER_NAME.search(re.sub(r"수제|크리스마스", " ", title or ""))
    return m.group(0) if m else None


def note(want: dict, kept: int, dropped: dict, titles: list | tuple = ()) -> str | None:
    """무엇을 견줬고 무엇을 뺐는지 한 줄. 마침표는 붙이는 쪽이 단다."""
    what = {
        "done": "바로 먹는 케이크",
        "kit": f"{want['item']} 만들기 키트",
        "sheet": "케이크 시트",
        "deco": "먹을 수 있는 케이크 장식",
    }.get(want["form"], "")
    out = [
        _NAMES[k]
        for k in ("snack", "done", "kit", "sheet", "mix", "deco", "box")
        if dropped.get(k) and k != want["form"]
    ]
    line = f"상품명으로 보아 **{what}**인 것만 골랐어요" if kept else ""
    if out and kept:
        line += f". {'·'.join(out)}{'은' if _batchim(out[-1]) else '는'} 다른 상품이라 뺐어요"
    if want.get("maker") and kept:
        has = any(maker_of(t) for t in titles)
        line += f". {'상품명에 제과점 이름이 적힌 것을 앞에 두었어요' if has else '상품명에 제과점 이름이 적힌 케이크는 찾지 못해 일반 케이크를 보여 드려요'}"
    if want["form"] == "kit" and (want.get("no_oven") or want.get("decorate")) and kept:
        if any(kit_way(t) == "ready" for t in titles):
            line += ". 상품명에 시트나 꾸미기 표기가 있는 것을 앞에 두었어요"
        else:
            line += ". 오븐 없이 꾸미기만 하면 된다고 상품명으로 알 수 있는 키트는 찾지 못했어요"
        line += ". 굽는 단계가 없는지는 판매처 설명에서 확인해 주세요"
    if dropped.get("bake"):
        line += f"{'. ' if line else ''}믹스나 반죽을 구워야 하는 상품 {dropped['bake']}개도 뺐어요"
    return line or None


def _batchim(word: str) -> bool:
    ch = word[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 > 0


def chips(want: dict, dropped: dict) -> list[str]:
    if want["form"] == "done":
        return (["그냥 케이크로 넓혀 보기"] if want.get("event") else []) + (
            ["케이크 만들기 키트 보기"] if dropped.get("kit") else []
        )
    if want["form"] == "kit" and want["item"] == "케이크":
        return ([] if want.get("no_oven") else ["오븐 없이 꾸미기만 할래요"]) + ["완제품 케이크 보기"]
    return []
