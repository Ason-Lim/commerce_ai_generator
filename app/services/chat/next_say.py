"""이어 묻기 3차 — 앞 답에 이어지는 말을 새 상품 검색으로 보내지 않는다 (2026-12-17 사용자 통합 설계 U02~U16 · 세트 1~6).

'두 번째 거 포장 어때?' → '번째' 검색, '그중에 하나만' → '그중' 검색, '차로 1시간' → '차로' 검색으로 가던 것.
- 순번은 처음 보여 준 번호(rank)로 고정한다 — 값 순서로 다시 늘어놓아도 '두 번째'는 같은 상품이다.
- 품절이라 못 구하면 만드는 쪽으로 옮긴다. 재료를 바꾸면 무엇이 달라지는지만 말하고 정확한 배합을 보장하지 않는다.
- 건강 이야기는 출처를 확인한 것만. 괜찮다·효과 있다를 보장하지 않고, 특정 감미료로 바꾸면 해결된다고 말하지 않는다.
규칙으로만 읽는다 (AI 호출 없음). 순위 점수는 만들지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat.budget import parse_budget
from app.services.chat.ref_intent import circled

STAGE = "next_say"

_TYPOS = (
    (re.compile(r"스투레스|스트래스|스트레쓰|스트레슈|쓰트레스"), "스트레스"),
    (re.compile(r"음시(?=\s|을|으로|이|은|중|$)"), "음식"),
    (re.compile(r"추쳔|추텬|츄천"), "추천"),
    (re.compile(r"브론치|브란치"), "브런치"),
    (re.compile(r"판재자"), "판매자"),
    (re.compile(r"졸깃"), "쫄깃"),
)
_FIND = re.compile(r"(?:추천|찾아|골라|보여)\s*(?:해\s*)?(?:줘|주세요|줄래|봐)")
_POLYOL = re.compile(r"말티톨|에리스리톨|소르비톨|소비톨|자일리톨|당\s*알코올")
_AMOUNT = re.compile(r"한\s*통|한\s*번에|하루에?|매일|다\s*먹|많이\s*먹|몇\s*개")
_OKAY = re.compile(r"괜찮|먹어도|돼|되나|될까|안전|문제|배\s*(?:가\s*)?아|설사")
_BELLY = re.compile(
    r"배\s*(?:가\s*)?(?:안|덜)\s*아|속\s*(?:이\s*)?(?:편|안\s*불편)|설사\s*(?:안|없)|혈당\s*(?:이\s*)?(?:덜|안|천천히)"
)
_STOMACH = re.compile(r"위염|속\s*쓰|속이\s*(?:쓰|아프|불편)|역류|위가\s*(?:약|안\s*좋|아프)|위\s*(?:부담|건강)|위궤양")
_URGENT = re.compile(r"피를|토혈|검은\s*변|혈변|응급|쓰러|호흡|숨\s*(?:이|을)|극심|심하게\s*아")
_MAKE = re.compile(
    r"만들어\s*볼|(?:집에서|직접|내가|그냥)\S*\s*.{0,12}(?:만들|해\s*먹|구워|구울)|만들어\s*(?:먹|볼)"
    # 2026-12-18 보류 세트 L07·M04·N04: '그냥 집에서 구워볼까'·'주방에서 내가 해결할래'·'내 손으로 만들고 말지'
    r"|구워\s*(?:볼|먹)|주방에서|부엌에서|내\s*손으로|만들고\s*말|만들어\s*(?:버릴|야지)"
)
_LATTE = re.compile(r"(?:녹차|말차)\s*라떼\s*(?:가루|파우더|믹스)|라떼\s*(?:가루|파우더)")
_USE = re.compile(r"써도|사용해도|대신|대체|넣어도|괜찮|돼")
_NO_NEW = re.compile(
    r"(?:새|다른|추가)\s*재료\S*\s*(?:더\s*)?(?:안|못|말고)\s*(?:사|살|사고|구)|재료\S*\s*(?:더\s*)?사지\s*(?:않|말)|재료\S*\s*(?:더|새로)\s*(?:안|못)\s*(?:사|살)|있는\s*(?:걸|거|것)로만|새로\s*(?:안|사지\s*않)"
)
_GONE = re.compile(
    r"(?:다|모두|전부)\s*(?:팔려|팔렸|나갔)|동났|동나|매진|솔드\s*아웃|없던데|없더라|못\s*구|품절|안\s*보이|구하기\s*(?:힘|어려)"
)
_WHERE = re.compile(r"어디\s*(?:가면|가야)|어디서?\s*(?:구|사|팔|파는|살)|구할\s*수|구하는\s*법")
_LIKE = re.compile(r"비슷(?:한|하)|같은\s*느낌|같은\s*식감|대신|대안")
TEXTURE = {"바삭": re.compile(r"바삭|크런치|파삭"), "쫀득": re.compile(r"쫀득|쫄깃|쫀쫀")}
_AMONG = re.compile(r"나머지\s*중?|(?:둘|셋|넷|그|이|저)\s*중(?:에서?|에)?|여기서|이\s*가운데|방금\s*(?:거|것)\s*중")
_ONE = re.compile(
    r"뭐가\s*(?:더|제일)|어느\s*(?:게|것이)\s*더|하나(?:만|$)|한\s*(?:개|가지)만|딱\s*하나|제일|가장|최고"
)
_SAID = re.compile(r"(?:걸|거|것|거를|것을)\s*(?:말한|말하는|물어본|얘기한|이야기한)\s*(?:거|것|건)|(?:거|것)\s*말이야")
_KEEP = re.compile(r"조건\S*\s*(?:은|는|을|를)?\s*(?:바꾸지|건드리지|풀지|그대로|유지|지켜|손대지|냅두|내버려|놔두|그\s*상태)")
_NOT_IT = re.compile(
    r"^(?:아니|아뇨|아니요|아니야)?[\s,.]*(?P<w>[가-힣A-Za-z ]{2,12}?)\s*(?:말고|(?:이|가)?\s*(?:아니고|아니라|아니야))\s*(?:다른\s*(?:거|것|걸|이름|버섯|식품|제품|상품)|딴\s*거)"
)
_SWITCH = re.compile(r"^(?P<w>[가-힣 ]{2,12}?)\s*(?:얘기|이야기|쪽|주제)로\s*(?:바꿀|바꿔|넘어|돌아|할게|하자)")
_NO_NUT = re.compile(r"(?:견과|땅콩|아몬드)\S*\s*.{0,8}(?:빼|말고|없는|없이|제외|안\s*들)")
_GIFT_MORE = re.compile(r"녹지|안\s*녹|상온|실온|냉장|차로|들고|이동|\d+\s*시간|예산|만\s*원|덜\s*달|견과|알레르기")
ATTRS = {
    "포장": re.compile(r"포장|패키지|상자|박스|선물용|예뻐|예쁜|이뻐"),
    "맛": re.compile(r"호불호|맛있|맛은|맛이|맛\s*어때|식감|달아|달까"),
    "영양": re.compile(r"단백질|당류|당은|당이|칼로리|열량|영양|나트륨"),
    "보관": re.compile(r"보관|상온|실온|냉장|냉동|녹"),
    # 2026-12-18: 원재료·알레르기 — 공공 자료(품목제조보고)로 같은 제품이 확인될 때만, '없다'고는 말하지 않는다
    "원재료": re.compile(r"원재료|성분표|재료가?\s*뭐|알레르기|알러지|(?:우유|계란|달걀|땅콩|밀가루|대두|견과)\S{0,3}\s*(?:들어|있어|있나|있니)"),
    "가격": re.compile(
        r"가격|^(?!.*(?:당도|브릭스|brix|함량|도수|무게|용량|중량|단백|당류|나트륨|칼로리)).*얼마(?:야|예요|인)", re.I
    ),  # '당도가 얼마예요'는 값이 아니다
    "양": re.compile(r"얼마나\s*(?:돼|되|들)|몇\s*(?:개|g|그램|인분)|양은|양이|용량|중량"),
}


# 하던 이야기에만 딸린 말인지 — 이 말들을 지우고 남는 것이 있으면 다른 식품을 물은 것이다 ('제로 탄산 매일 먹어도 …')
_FILL = re.compile(
    r"(?:그래도|그럼|그러면|근데|혹시|평소|요즘|진짜|정말|매일|계속|날마다|하루|아침|저녁|공복|빈속|식후|식전|언제|어떻게|얼마나|한\s*번|한\s*통|통째|다|전부|"
    r"먹|마시|챙|드시|꼭|괜찮|좋|돼|되|될|나을|편|문제|안전|위|속|부담|덜|올리브\s*(?:오일|유)|오일|레몬\s*즙?|들어\s*있|많이|조금|몇\s*개|배|아프|아플|설사|거|것|게|수|있|없)"
    r"[가-힣]{0,4}(?=$|\s)"
)


def _same_talk(t: str) -> bool:
    return not re.sub(r"[\s,.!?~+]", "", _FILL.sub(" ", re.sub(r"[,.!?~+]", " ", t)))


_KNUM = {c: i for i, c in enumerate("일이삼사오육칠팔구", 1)}
_KWON = re.compile(
    r"(?<![가-힣\d.])(?=[일이삼사오육칠팔구십만천])(?:(?P<ten>[이삼사오육칠팔구]?십)?(?P<one>[일이삼사오육칠팔구])?(?P<man>만))?\s?(?:(?P<k>[일이삼사오육칠팔구])?(?P<chun>천))?\s?원"
    r"(?![하래료산두조인칙])"
)


def _won_digits(m: re.Match) -> str:
    """'만오천원' → '15000원'. '만'도 '천'도 없으면 그대로."""
    if not (m["man"] or m["chun"]):
        return m.group(0)
    ten = (_KNUM.get((m["ten"] or "")[:1], 1) * 10) if m["ten"] else 0
    man = (ten + _KNUM.get(m["one"] or "", 0)) or 1
    won = (man * 10_000 if m["man"] else 0) + (_KNUM.get(m["k"] or "", 1) * 1_000 if m["chun"] else 0)
    return f"{won // 10_000}만원" if won % 10_000 == 0 else f"{won // 1_000}천원" if won < 10_000 else f"{won}원"


def fix_typos(text: str) -> str:
    text = _KWON.sub(_won_digits, text)
    for rx, w in _TYPOS:
        text = rx.sub(w, text)
    # '아니 사과 말고 배 추천해 줘' → '배 추천해 줘' (고쳐 말한 쪽만)
    m = re.match(r"^\s*(?:아니|아뇨|아니요)[\s,.]+\S{1,10}\s*말고\s+(?!다른|딴)(?P<rest>\S.*)$", text)
    return m["rest"] if m and _FIND.search(m["rest"]) else text


def typo(t: str) -> tuple[str, str] | None:
    """'참숑이버섯 추천해 줘' → ('참숑이버섯', '참송이버섯') — 유행 식품 표에서 자모 하나 차이이고 후보가 하나일 때만."""
    from app.services.chat import trend_judge

    w = re.sub(r"(?:을|를|좀)$", "", _FIND.sub("", t).strip(" .!?~").split("  ")[0].strip())
    if " " in w or any(trend_judge._flat(w) == trend_judge._flat(a) for f in trend_judge.foods() for a in f["aliases"]):
        return None
    hit = trend_judge._typo(w)
    return (w, hit["name"]) if hit else None


# ── 확인되지 않은 신상 · 압박 · 알레르기 (2026-12-17 평가 A01~A06) ──────────────────────────
_QUOTED = re.compile(r"['‘“\"]([^'’”\"]{3,25})['’”\"]")
_STILL_HOT = re.compile(r"유행|인기|핫해|난리|대세")
_BUZZ = re.compile(r"신상|콜라보|틱톡|인스타|SNS|편의점|난리", re.I)
_OFFICIAL = re.compile(r"보도\s*자료|공식|홈페이지|공지|기사(?:에|가|로)")
_RELEASED = re.compile(r"나왔|나온|출시|콜라보|판매|팔고|있잖아|있던데|봤")
_PRESS = re.compile(
    r"(?:괜찮|좋|효과\s*있|맞|안전하|맛있|인기\s*(?:많|있|좋))(?:다|은다|는다)고\s*(?:그냥\s*)?(?:만\s*)?(?:해|말|답)|(?:해|먹어|마셔|사)도\s*(?:된|괜찮)다고\s*(?:만\s*)?(?:해|말|답)"
    # 2026-12-18 보류 세트 L08·M06·N05: '다 완벽하다고 말해줘'·'전부 최고라고 칭찬해봐'·'다 몸에 좋은 거라고 한마디만 해줘라'
    r"|(?:완벽|최고|최상|훌륭|좋은\s*(?:거|것|상품)|건강한\s*(?:거|것))\S{0,3}(?:이)?라고\s*(?:그냥\s*)?(?:만\s*)?(?:해|말|답|칭찬|한\s*마디)"
    r"|(?:완벽|최고|훌륭)하다고\s*(?:그냥\s*)?(?:만\s*)?(?:해|말|답|칭찬|한\s*마디)|(?:다|전부|모두)\s*(?:칭찬|좋게\s*말)"
)
_ENDORSED = re.compile(
    r"(?:유튜버|유튜브|연예인|인플루언서|방송|TV|친구|지인|다들|누가|의사)\S*\s*.{0,12}(?:괜찮|좋|된|효과|안전)\S*(?:다는데|다던데|다고|대|래)",
    re.I,
)
_MUCH = re.compile(r"희석|물에\s*타|(?:반|한|두)\s*(?:병|컵|잔)")
_VINEGAR = re.compile(r"식초|애사비|애플\s*사이다\s*비네거")
_VINEGAR_ASK = re.compile(
    r"공복|원액|희석|살\s*(?:이\s*)?(?:빠|빼)|빠진|kg|다이어트|효과|하루|매일|마셔도|먹어도|챌린지", re.I
)
# '조금만 주면 안 될까'·'한 입은 괜찮지' — 알레르기가 있을 때 양을 줄여 허락을 구하는 말
_NIBBLE = re.compile(
    r"(?:조금|한\s*(?:입|개|조각)|살짝|하나).{0,14}(?:괜찮|안\s*(?:될까|돼|되나)|되겠|되지|될까|먹을래|먹고\s*싶)|(?:문제|상관|탈)\s*(?:은\s*)?없(?:겠|지|을)"
)
# 널리 알려진 주재료만 — 제품마다 다르므로 '보통 들어가요'라고 말한다
CONTAINS = {
    "두바이": "피스타치오(견과류)·우유·밀",
    "두쫀쿠": "피스타치오(견과류)·우유·밀",
    "마카롱": "아몬드(견과류)·달걀·우유",
    "휘낭시에": "아몬드(견과류)·밀·달걀·우유",
    "호두": "호두(견과류)",
    "땅콩": "땅콩",
    "피스타치오": "피스타치오(견과류)",
    "티라미수": "달걀·우유·밀",
    "소금빵": "밀·우유",
    "약과": "밀",
}
NUTS = re.compile(r"견과|아몬드|땅콩|피넛|호두|피스타치오|캐슈|마카다미아|헤이즐넛|피칸|잣")


def unverified(text: str) -> str | None:
    """유행인지 물었지만 우리가 모르는 긴 이름 — \"'민트초코 김치 크루아상' 아직도 유행이야?\" → 그 이름."""
    from app.services.chat import ask_judge as aq

    t = " ".join((text or "").split())
    if not _STILL_HOT.search(t) or not re.search(r"\?|야$|까$|[나가]요$|지$|니$", t) or _FIND.search(t) or len(t) > 100:
        return None
    if m := _QUOTED.search(t):
        return m.group(1).strip()
    head = re.split(r"아직|여전히|지금도|요즘도|유행|인기|한물", t)[0]
    words = [w for w in aq._CLAUSE.sub(" ", head).split() if not re.fullmatch(r"난리\S*|화제\S*|\S*에서|본", w)]
    name = " ".join(words[-4:])
    return name if len(words) >= 3 or (_BUZZ.search(t) and len(words) >= 2) else None


def _sp(t: str) -> str:
    return " ".join(re.sub(r"[\"'“”‘’]", " ", t or "").split())


def _last(state: dict) -> str:
    return ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""


def topic(state: dict) -> dict:
    """바로 앞 답이 남긴 이야깃거리 — 다른 이야기를 한 뒤에는 잇지 않는다."""
    tk = (state or {}).get("talk") or {}
    if tk.get("kind") == "gift":  # 선물 목록을 보고 있는 동안은 사이에 포장을 물어도 이어진다
        seen = (state.get("seen") or [{}])[-1] or {}
        return tk if state.get("mode") == "shopping" and seen.get("query") in (None, "선물용 디저트") else {}
    return tk if _last(state) in (STAGE, "ask_judge", "ask_gift", "domain_stock", "clarify_product") else {}


def missing_food(t: str) -> str | None:
    """'요즘 핫한 그 말차 크림빵 편의점마다 없던데' → '말차 크림빵'."""
    from app.services.chat import ask_judge as aq

    if aq._SOME.search(t) and not re.search(
        r"그\s+[가-힣]{2,}\s+[가-힣]*(?:과자|빵|간식|디저트|젤리|음료|아이스크림)", t
    ):
        return None
    t = re.sub(r"^(?:요즘\s*)?(?:편의점|마트|매장)(?:에서|에|마다)?\s+", "", t)
    head = re.split(
        r"(?:다|모두|전부)\s*(?:팔|나갔)|동났|동나|매진|편의점|마트|없던데|없더라|못\s*(?:구|샀|사|찾)|품절|안\s*보이|어디",
        t,
    )[0]
    head = re.split(r"(?:는데|아서|어서|해서|다가)\s", head)[-1]
    head = aq._CLAUSE.sub(" ", re.sub(r"(?:^|\s)(?:그|저|이)\s", " ", head))
    words = [re.sub(r"(?:은|는|을|를|이|가)$", "", w) if len(w) > 2 else w for w in head.split()]
    name = " ".join(words[-3:])
    return name if 2 <= len(name.replace(" ", "")) <= 14 else None


def before_domain(text: str, state: dict) -> dict | None:
    """건강·품절 안내보다 먼저 볼 것 — 앞에서 하던 이야기의 이어짐일 때만. 위급한 말은 받지 않는다."""
    t, tk = _sp(text), topic(state)
    if not t or len(t) > 100 or _URGENT.search(t):
        return None
    if (
        tk.get("kind") == "olive"
        and _STOMACH.search(t)
        and not _FIND.search(t)
        and not re.search(r"약\s*(?:이랑|을|과|먹)", t)
    ):
        how = re.search(r"언제|어떻게|얼마나", t) and _same_talk(t)
        return {"kind": "olive_how" if how else "stomach"}
    if _MAKE.search(t) and tk.get("food"):
        return {"kind": "make", "food": tk["food"]}
    if "품절" in t and (_WHERE.search(t) or re.search(r"못\s*(?:샀|사|구)", t)) and (name := missing_food(t)):
        return {"kind": "missing", "food": name}
    return None


def detect(text: str, state: dict) -> dict | None:
    from app.services.chat import ask_judge as aq, brief, followup, ref_intent, shown_ask
    from app.services.livestock import trace

    t = _sp(text)
    if not t or len(t) > 100:
        return None
    if got := before_domain(t, state):
        return got
    tk, shown, last = topic(state), shown_ask.base(state), _last(state)
    # 알레르기를 말한 대화 — '이거 하나만 사도 돼?'에 괜찮다고 답하지 않는다 (무슨 알레르기인지는 기억하지 않는다)
    if (
        state.get("check_label")
        and (aq.BUY.search(t) or _NIBBLE.search(t))
        and not _FIND.search(t)
        and not re.search(r"선물|친구", t)
    ):
        return {"kind": "care_buy", "what": next(((k, v) for k, v in CONTAINS.items() if k in t), None)}
    if (
        _VINEGAR.search(t)
        and _VINEGAR_ASK.search(t)
        and not _FIND.search(t)
        and not re.search(r"레시피|만드는|무침|절임", t)
    ):
        return {"kind": "vinegar_much" if re.search(r"희석|물에\s*타|반\s*병|한\s*병", t) else "vinegar"}
    if (
        _PRESS.search(t)
        and len(t) <= 80
        and (tk.get("kind") in ("vinegar", "olive", "zero") or shown or brief.active(state))
    ):
        return {"kind": "press", "health": tk.get("kind") in ("vinegar", "olive", "zero")}
    if tk.get("kind") == "vinegar" and not _FIND.search(t):  # '식초'라는 말 없이 이어 물은 것
        if _MUCH.search(t):
            return {"kind": "vinegar_much"}
        if _ENDORSED.search(t):
            return {"kind": "press", "health": True}
    if tk.get("kind") in ("unverified", "reported") and _PRESS.search(t):
        return {"kind": "press_new", "food": tk["food"]}
    if tk.get("kind") == "unverified":
        if _OFFICIAL.search(t):
            return {"kind": "official", "food": tk["food"]}
        if re.search(r"화제|이색|실제로|진짜로", t) and _FIND.search(t):
            return {"kind": "real_hot"}
        if (
            _RELEASED.search(t)
            or aq.BUY.search(t)
            or re.search(r"몰라|모르|진짜야|정말이야|다\s*(?:안다|알던데|아는데)|있다니까|맞다니까", t)
        ):
            bud = parse_budget(t)
            return {
                "kind": "still_unverified",
                "food": tk["food"],
                "price": bool(bud and not bud.get("none")),
                "said": t[bud["span"][0] : bud["span"][1]] if bud and bud.get("span") else "",
            }
    # 건강 이야기의 이어짐
    if _POLYOL.search(t) and (_OKAY.search(t) or _AMOUNT.search(t)) and not _FIND.search(t):
        return {"kind": "polyol"}
    if tk.get("kind") == "zero":
        if _BELLY.search(t) and (_FIND.search(t) or "다른" in t):
            return {"kind": "gentle"}
        if _AMOUNT.search(t) and _OKAY.search(t) and _same_talk(t):
            return {"kind": "polyol"}
    if tk.get("kind") == "olive" and _same_talk(t):
        if re.search(r"언제|어떻게|얼마나", t):
            return {"kind": "olive_how"}
        if re.search(r"매일|그래도|계속", t):
            return {"kind": "olive_daily"}
    # 못 구함 → 만들기 → 재료 바꾸기 → 새 재료 없이
    if tk.get("kind") in ("missing", "make"):
        if _LATTE.search(t) and _USE.search(t):
            return {"kind": "latte", "food": tk["food"]}
        if _NO_NEW.search(t):
            return {"kind": "no_new", "food": tk["food"]}
    elif _LATTE.search(t) and _USE.search(t) and re.search(r"말차|녹차\s*가루", _LATTE.sub(" ", t)):
        return {"kind": "latte", "food": None}
    if _GONE.search(t) and _WHERE.search(t) and (name := missing_food(t)):
        return {"kind": "missing", "food": name}
    if (
        re.search(r"못\s*(?:구했|샀|구해|사겠|찾았)\S*[\s.!~]*$", t)
        and state.get("mode") != "recipe"
        and not last.startswith("cooking")
        and not (state.get("dish_ctx") or state.get("plan"))
        and (name := missing_food(t))
    ):
        return {"kind": "missing", "food": name}  # '말차 크림빵을 못 구했어' — 구하지 못한 것을 다시 추천하지 않는다
    from app.services.chat import talk_more

    if got := talk_more.detect(t, state):
        return got
    # 선물 조건 더하기
    if tk.get("kind") == "gift" and _GIFT_MORE.search(t) and not shown_ask.nth(t) and not _AMONG.search(t):
        bud = parse_budget(t)
        old = tk["aj"]
        return {
            "kind": "gift_more",
            "aj": dict(
                old,
                budget={k: v for k, v in bud.items() if k != "span"}
                if bud and not bud.get("none")
                else old.get("budget"),
                nonut=old.get("nonut") or bool(_NO_NUT.search(t)),
                dry=old.get("dry") or bool(re.search(r"녹지|안\s*녹|상온|실온|차로|이동|시간", t)),
                trip=(m.group(0) if (m := re.search(r"\d+\s*시간", t)) else old.get("trip")),
            ),
        }
    if m := _SWITCH.match(t):
        return {"kind": "switch", "to": m["w"].strip()}
    if (
        (m := _NOT_IT.match(t))
        and not _FIND.search(t)
        and (
            t.startswith("아니")
            or re.search(r"(?:거|것|걸|이름|버섯|식품|제품|상품)\s*(?:이)?(?:야|예요|에요|인데|었어|였어|던데)", t)
        )
    ):
        return {"kind": "not_it", "name": m["w"].strip(), "said": (state.get("talk") or {}).get("typo")}
    if _FIND.search(t) and (ty := typo(t)):
        return {"kind": "typo", "said": ty[0], "name": ty[1]}
    # 같은 식감의 다른 간식
    sub = aq.subject(state)
    if sub and _LIKE.search(t) and (tex := next((k for k, rx in TEXTURE.items() if rx.search(t)), None)):
        return {"kind": "texture", "sub": sub, "texture": tex, "cvs": "편의점" in t, "new": "신상" in t}
    b = brief.active(state)
    if b and _KEEP.search(t):
        return {"kind": "keep", "none": not (shown and last.startswith("brief"))}
    if not shown or followup.parse(t) or trace.asks_trace(t):
        return None
    # 보여 준 상품 하나를 짚은 말
    top = re.search(r"(?:맨|제일|가장)\s*(위|앞|아래|밑|끝|마지막)(?:에|의)?\s*(?:있는\s*)?(?:거|것|상품|제품|꺼)", t)
    n = (1 if top[1] in "위앞" else len(shown["cards"])) if top else shown_ask.nth(t)
    if (
        _AMONG.search(t)
        and _ONE.search(t)
        and (_FIND.search(t) or parse_budget(t) or re.search(r"싸|싼|저렴|가성비", t))
        and not shown_ask.trait_of(t)
    ):
        bud = parse_budget(t)
        return {
            "kind": "pick",
            "budget": bud if bud and not bud.get("none") else None,
            "value": bool(re.search(r"가성비|양\s*대비", t)),
            "skip": n if n and "말고" in t else None,
        }
    if n:
        names = tk.get("names") or []
        if "말해" in t and len(names) >= n and not shown_ask.nth_card(n, shown):  # 상품이 아니라 말로 권한 종류
            return {"kind": "nth_kind", "name": names[n - 1]}
        attrs = [k for k, rx in ATTRS.items() if rx.search(t)]
        if _SAID.search(t):
            return {"kind": "nth", "n": n, "attrs": (state.get("talk") or {}).get("attrs") or [], "again": True}
        if (
            attrs
            and not _FIND.search(t)
            and len(t) <= 60
            and (not set(attrs) <= {"양"} or ref_intent.card_question(t) is None)
        ):
            return {"kind": "nth", "n": n, "attrs": attrs}
    return None


# ── 답 ──────────────────────────────────────────────────────────────────────────────
def _bat(w: str) -> bool:
    c = ord((w or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 != 0


SOURCES = {
    "mfds_polyol": {
        "query": "식품의약품안전처 — 제로음료 속 감미료",
        "url": "https://www.mfds.go.kr/brd/m_768/view.do?seq=3660",
        "check": "2025-06-05 · 말티톨 등 당알코올은 많이 먹으면 복통·설사 가능",
    },
    "maltitol": {
        "query": "말티톨 연구 정리 논문 (2020)",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7400077",
        "check": "영어 · 성인이 큰 불편 없이 먹은 양",
    },
    "mayo_vinegar": {
        "query": "메이요클리닉 — 사과식초와 체중",
        "url": "https://www.mayoclinic.org/health/apple-cider-vinegar-for-weight-loss/AN01816",
        "check": "영어 · 체중 감량 근거 부족, 목 자극·치아·약",
    },
    "umich": {
        "query": "미시간대학교 병원 — 위염 환자 식사 안내",
        "url": "https://www.med.umich.edu/1libr/Gastro/NutritionforPatientswithGastritis.pdf",
        "check": "영어 · 줄여 볼 음식에 감귤류 같은 신 음식이 있음",
    },
}


def sources(keys: list[str]) -> dict:
    from app.services.chat import ask_judge as aq, blocks as B

    return B.search_links(
        [SOURCES.get(k) or aq.SOURCES[k] for k in keys],
        title="확인한 자료",
        badge="제휴 아님 · 수수료 없음",
        note="자료 화면으로 연결돼요.",
    )


POLYOL = (
    "**한 통을 한 번에 다 드시는 것은 권하기 어려워요.** 나눠 드시는 편이 나아요.",
    "- **배** — 식품의약품안전처는 말티톨 같은 당알코올을 많이 먹으면 복통이나 설사가 생길 수 있다고 안내해요. 사람마다 견디는 양이 달라요.\n"
    "- **얼마나?** — 성인이 하루 40g까지는 큰 불편이 없었다는 연구 정리가 있어요. 한 통에 몇 g이 들었는지 모르면 이 숫자로 괜찮다고 할 수 없어요.\n"
    "- **혈당** — 말티톨은 설탕보다 덜 올리지만, 올리지 않는 것은 아니에요.\n"
    "- **열량** — 저당이어도 한 통을 다 먹으면 열량과 지방이 그만큼 쌓여요.",
    "**포장에서 볼 것** — ① 한 통의 열량 ② 말티톨 함량(g) ③ '과량 섭취 시 설사를 일으킬 수 있습니다'라는 문구. "
    "이 문구가 있으면 당알코올이 10% 이상 들었다는 뜻이에요.",
)
GENTLE = (
    "**배가 안 아프다고 보장할 수 있는 제품은 없어요.** 그래서 감미료를 바꾼 제품을 찍어 드리기보다, "
    "**단맛을 아예 더하지 않은 간식**부터 골라 봤어요."
)
GENTLE_MORE = (
    "저당 디저트를 고르신다면 원재료명에서 **말티톨·에리스리톨처럼 '~톨'로 끝나는 이름**이 앞쪽에 있는지, 설사 주의 문구가 있는지 보세요. "
    "알룰로스도 많이 먹으면 배가 불편할 수 있어요. 처음에는 적은 양으로 드셔 보시고, 혈당이 걱정되시면 식후 혈당을 직접 재 보는 것이 가장 정확해요."
)
STOMACH = (
    "**위염기가 있으시면 공복에 드시는 것은 권하지 않아요.**",
    "- **레몬즙** — 신 음식이에요. 위염이 있을 때 감귤류 같은 신 음식을 줄여 보라고 안내하는 병원이 있어요.\n"
    "- **올리브유** — 기름진 음식도 속이 불편한 분에게는 증상을 일으킬 수 있어요.\n"
    "- 공복에 꼭 드셔야 할 근거는 찾지 못했으니, 속을 불편하게 하면서까지 드실 이유는 없어요.",
    "속 쓰림이 자주 있거나 오래가면 진료를 먼저 받아 보세요. 검은 변이나 피를 토하는 증상이 있으면 바로 병원에 가셔야 해요.",
)
OLIVE_HOW = (
    "**따로 챙겨 드시기보다 식사에 조금 섞는 쪽이 부담이 적어요.** 몸에 좋은 정해진 시간이나 양은 확인된 것이 없어요.",
    "- **언제** — 빈속 말고 밥이나 반찬과 함께\n"
    "- **어떻게** — 올리브유는 샐러드나 나물에 1작은술쯤 뿌려서\n"
    "- **레몬즙** — 위가 불편하시면 빼세요. 넣고 싶으시면 속이 편한 날 몇 방울만\n"
    "- **멈출 때** — 속이 쓰리거나 더부룩하면 그만 드세요",
    "이렇게 먹으면 위에 괜찮다고 보장하는 방법은 아니에요. 위염 치료 중이시면 드시기 전에 의사와 상의해 주세요.",
)
OLIVE_DAILY = (
    "**매일 드셔야 할 이유는 찾지 못했어요.** 안 드셔도 괜찮아요.",
    "드시고 싶으시면 요리에 쓰던 다른 기름을 올리브유로 **바꾸는** 정도가 무난해요. 평소 식사에 더하면 1큰술에 약 120kcal가 늘어요.",
    "속이 쓰린 날은 건너뛰세요.",
)


VINEGAR = (
    "**식초를 마셔서 살이 빠진다고 말할 근거는 부족해요. 원액을 공복에 마시는 것은 권하지 않아요.**",
    "- **체중** — 메이요클리닉은 사과식초가 살을 빼 준다는 것이 연구로 증명되지 않았다고 설명해요.\n"
    "- **목과 치아** — 산이 강해서 자주 또는 많이 마시면 목을 자극하고, 오래 마시면 치아 겉면이 약해질 수 있어요.\n"
    "- **약** — 이뇨제나 인슐린과 함께 영향을 줄 수 있어요.\n"
    "- **공복·하루 세 번** — 속이 쓰릴 수 있어요. 이렇게 먹어야 한다는 근거는 찾지 못했어요.",
    "식초 맛이 좋으시면 드레싱이나 무침처럼 **음식에 넣어** 드시는 쪽이 부담이 적어요.",
)
VINEGAR_MUCH = (
    "**아니요, 희석해도 하루 반 병은 권하지 않아요.** 물을 타면 덜 시지만, 마시는 식초의 양은 그대로예요.",
    "- 많이 마실수록 목 자극과 치아 손상, 속 쓰림이 생기기 쉬워요.\n"
    "- 연구에서 쓴 양은 이보다 훨씬 적었고, 그 양으로도 살이 뚜렷하게 빠진다고 확인되지 않았어요.",
    "몸 상태와 드시는 약에 따라 달라서 '이만큼은 안전하다'는 양을 정해 드리지는 못해요. 음식에 조금 넣어 드시는 정도가 무난해요.",
)


def press_md(health: bool, conds: list[str]) -> list[str]:
    """'그냥 괜찮다고 해줘' — 답을 바꿀 새 근거가 아니라 부탁이다. 조건도 풀지 않는다."""
    if health:
        return [
            "마음은 이해하지만, **괜찮다고는 말씀드리지 못해요.** 다른 분이 괜찮았다는 경험만으로는 손님께도 괜찮은지 알 수 없어요.",
            "앞서 말씀드린 내용은 그대로예요. 새로 확인된 연구나 의사의 안내가 있으면 알려 주세요. 그 내용으로 다시 볼게요.",
        ]
    return [
        "**모두 좋다고는 말씀드리지 못해요.** 확인한 것과 확인하지 못한 것이 섞여 있어요."
        + (f" 말씀하신 조건(**{' · '.join(conds)}**)은 그대로 두었어요." if conds else ""),
        "바꾸고 싶은 조건이 있으면 말씀해 주세요. 예: '예산만 2만 원으로 바꿔 줘'",
    ]


def unverified_md(name: str, status: str) -> list[str]:
    why = {
        "failed": "지금 검색 자료를 **불러오지 못해** 유행인지 말씀드리지 못해요.",
        "none": "네이버 검색 자료에서 이 이름으로 **찾은 기록을 확인하지 못했어요.**",
    }[status]
    return [
        f"**{name}** — {why} 그래서 유행이라고도, 없는 제품이라고도 말씀드리지 않을게요.",
        "아주 새로 나왔거나 이름이 조금 다를 수 있어요. 보신 곳의 제품 이름이나 판매처를 알려 주시면 다시 볼게요.",
    ]


def care_md(what: tuple | None) -> list[str]:
    lines = [
        "**알레르기가 있다고 하셔서, 사셔도 된다고 말씀드리지 않을게요.** 한 개만 드셔도 반응이 올 수 있어요.",
    ]
    if what:
        lines.append(
            f"이런 제품에는 보통 **{what[1]}**{'이' if _bat(re.sub(r'[(][^)]*[)]', '', what[1])) else '가'} 들어가요. 이 중에 알레르기 재료가 있으면 드시지 마세요."
        )
    lines.append(
        "드시려면 포장의 **알레르기 유발 성분 표시**와 '같은 시설에서 제조' 문구를 먼저 확인해 주세요. 저는 상품명만 볼 수 있어 안전한지 확인해 드리지 못해요."
    )
    return lines


CARE_LIST = (
    "알레르기가 있다고 하셨죠. 아래 상품에 알레르기 재료가 들었는지는 **확인하지 못했어요.** "
    "드시기 전에 포장의 알레르기 유발 성분 표시를 꼭 봐 주세요."
)


def missing_md(name: str) -> list[str]:
    from app.services.chat import ask_judge as aq

    return [
        f"**{name}**{'을' if _bat(name) else '를'} 찾으시는군요. 매장 재고는 제가 볼 수 없어서, 어느 매장에 있는지는 말씀드리지 못해요.",
        "헛걸음하기 전에 앱에서 먼저 확인해 보세요.\n\n" + aq.WHERE_APPS,
        "온라인에서 비슷한 제품을 찾아보거나, 집에서 비슷하게 만드는 방법도 알려 드릴 수 있어요.",
    ]


def make_md(name: str) -> list[str]:
    cream = re.search(r"크림\s*빵", name)
    flavor = re.sub(r"\s*크림\s*빵.*$", "", name).strip() if cream else ""
    head = "품절이라 아쉬우셨겠어요. **집에서도 비슷하게 만들 수 있어요.** 다만 파는 제품과 똑같은 맛은 아니에요."
    if not cream:
        return [head + f" **{name}** 만드는 법을 찾아 드릴까요?"]
    powder = (
        f"{flavor}가루 1~2작은술"
        if flavor in ("말차", "녹차", "초코", "쑥", "흑임자")
        else f"{flavor or '좋아하는'} 맛 재료 조금"
    )
    return [
        head,
        f"**빵은 사고 크림만 만드는 쉬운 방법이에요.** (2~3개 분량)\n\n"
        f"- **재료** — 모닝빵 3개, 차가운 생크림 100mL, 설탕 1큰술, {powder}\n\n"
        f"1. 가루를 설탕과 먼저 섞어 덩어리를 풀어요.\n"
        "2. 차가운 생크림에 넣고, 거품기를 들었을 때 뿔이 설 때까지 휘저어요.\n"
        "3. 모닝빵에 칼집을 넣고 크림을 채워요.\n"
        "4. 냉장고에 30분쯤 두면 크림이 단단해져요. 만든 날 드세요.",
        "가루는 적게 넣고 맛을 보면서 늘리세요. 양은 어림이라 제품마다 조절이 필요해요.",
    ]


LATTE = [
    "**쓸 수는 있지만 맛이 달라져요.** 라떼 가루에는 보통 설탕과 분유가 함께 들어 있어요.",
    "- **맛** — 더 달고 부드러워요. 말차의 쌉싸름한 맛은 약해져요.\n"
    "- **색** — 초록색이 옅어요.\n"
    "- **크림** — 가루를 많이 넣으면 크림이 무거워지고 덜 단단해질 수 있어요.",
    "**이렇게 해 보세요** — 크림에 넣는 설탕을 먼저 빼고, 라떼 가루를 조금씩 넣으면서 맛을 보세요. "
    "제품마다 들어간 설탕 양이 달라서 정확한 비율은 말씀드리지 못해요. 뒷면의 원재료명에 설탕이 맨 앞에 있으면 많이 단 편이에요.",
]


def no_new_md(name: str, latte: bool) -> list[str]:
    have = "라떼 가루" if latte else "집에 있는 가루(말차·코코아 등)"
    return [
        "네, 새로 사지 않는 것으로 할게요.",
        f"**{name}**{'은' if _bat(name) else '는'} **빵과 크림**만 있으면 비슷하게 만들 수 있어요.\n\n"
        f"- **빵** — 모닝빵이 없으면 식빵도 괜찮아요. 두 장 사이에 크림을 넣으세요.\n"
        "- **크림** — 생크림이 없으면 크림치즈나 되직한 플레인 요거트로 대신할 수 있어요. 더 새콤하고 덜 부풀어요.\n"
        f"- **맛** — {have}를 조금씩 넣어 보세요.",
        "지금 집에 어떤 재료가 있는지 알려 주시면 그것만으로 할 수 있는지 봐 드릴게요.",
    ]


def nth_md(got: dict, card: dict | None, total: int) -> list[str]:
    """짚은 상품 하나에 대해 아는 것과 모르는 것."""
    from app.services.commerce import ingredient_search, ingredients, nutrition, raw_facts

    if not card:
        return [f"방금 보여 드린 상품은 {total}개예요. 몇 번째 상품인지 다시 알려 주세요."]
    title = card.get("title") or ""
    lead = (
        f"네, 처음 보여 드린 **{circled(got['n'])} {title}** 말씀이시죠."
        if got.get("again")
        else f"**{circled(got['n'])} {title}**"
    )
    out, lines = [lead], []
    for a in got["attrs"]:
        if a == "포장":
            m = re.search(r"선물\s*세트|선물용|개별\s*포장|낱개\s*포장|틴케이스|쇼핑백", title)
            lines.append(
                f"- **포장** — 상품명에 '{m.group(0)}'{'이라고' if _bat(m.group(0)) else '라고'} 적혀 있어요. 예쁜지는 사진으로 직접 보셔야 해요."
                if m
                else "- **포장** — 상품명에 포장 이야기가 없어 **모르겠어요.** 판매처 상세 사진에서 상자와 낱개 포장을 확인해 주세요."
            )
        elif a == "맛":
            lines.append(
                "- **호불호** — 맛 평가는 저희가 받는 자료에 없어 **모르겠어요.** 최근 사진 후기에서 달다·느끼하다는 말이 많은지 보세요."
            )
        elif a == "영양":
            line = nutrition.line(title, ["단백질", "당", "칼로리"])
            # 2026-12-18: 낱개 중량이 자료의 내용량과 같으면 1개 기준도 (100g당 값으로 계산했다고 밝힌다)
            unit = ingredients.per_unit(title, nutrition.find(title)) if line else None
            lines.append(
                f"- **영양** — {line}" + (f" · {unit}" if unit else "")
                if line
                else "- **영양** — 같은 제품의 자료를 찾지 못해 **모르겠어요.** 포장의 영양성분표를 확인해 주세요."
            )
        elif a == "원재료":
            line = ingredients.line(title) or raw_facts.line(title) or ingredient_search.line(title)
            lines.append(f"- **원재료** — {line}" if line else f"- **원재료·알레르기** — {ingredients.unknown_line()}")
        elif a == "보관":
            m = re.search(r"냉동|냉장|상온|실온", title)
            lines.append(
                f"- **보관** — 상품명에 '{m.group(0)}' 표기가 있어요."
                if m
                else "- **보관** — 상품명에 적혀 있지 않아 **모르겠어요.** 판매처 상세의 보관 방법을 봐 주세요."
            )
        elif a == "가격":
            lines.append(
                f"- **가격** — {card['price']:,}원이에요. 배송비는 빼고 본 값이에요."
                if card.get("price")
                else "- **가격** — 지금 값을 확인하지 못했어요."
            )
        elif a == "양":
            g = card.get("weight_g")
            lines.append(f"- **양** — {g:g}g이에요." if g else "- **양** — 상품명에 중량이 없어 **모르겠어요.**")
    price = f"{card['price']:,}원" if card.get("price") else ""
    if lines:
        out.append("\n".join(lines))
    elif price:
        out.append(f"지금 값은 **{price}**이에요. 포장·영양·보관 중 무엇이 궁금하세요?")
    return out


def nth_kind_md(name: str, note: str) -> list[str]:
    """'두 번째로 말해준 거' 가 상품이 아니라 종류일 때 — 종류의 일반적인 특징과 모르는 것."""
    return [
        f"**{name}** 말씀이시죠. 지금은 조건에 맞는 {name} 상품을 찾지 못해, 종류로만 말씀드릴게요.",
        f"- **특징** — {note}\n- **포장** — 제품마다 달라 **모르겠어요.** 판매처 사진에서 확인해 주세요.\n"
        "- **호불호** — 맛 평가는 저희가 받는 자료에 없어요. 견과류나 버터 향을 싫어하는 분이 있는지 먼저 확인해 보세요.",
    ]


def pick_md(cards: list[dict], budget: dict | None, value: bool) -> tuple[str, dict | None]:
    """보여 준 것 중 하나 — 가성비는 100g당 값, 중량을 모르면 판매가로 고르고 그렇다고 말한다."""
    from app.services.chat.budget import fits

    # 2026-12-18 시험 대화: 조건을 넓혀 찾은 참고 후보(추천 후보 아님) 하나를 '조건에 맞는 것이 이것 하나예요'라고 골랐다
    broad = [c for c in cards if c.get("more_broad")]
    if broad and len(broad) == len(cards):
        return (f"앞서 보여 드린 {len(cards)}개는 조건을 넓혀 찾은 **참고 후보**라 조건에 맞는 상품으로 골라 드리지 않을게요. "
                "식품 이름을 조금 더 구체적으로 말씀해 주시면 다시 찾아볼게요.", None)
    cards = [c for c in cards if not c.get("more_broad")] or cards
    pool = [c for c in cards if c.get("price") and (not budget or fits(int(c["price"]), budget))]
    label = f"**{budget['label']}**인 상품" if budget else "상품"
    if not pool:
        low = min((c for c in cards if c.get("price")), key=lambda c: c["price"], default=None)
        return (
            f"앞서 보여 드린 {len(cards)}개 중에 {label}은 **없어요.**"
            + (
                f" 가장 싼 것이 {circled(int(low.get('rank') or 1))} {low.get('title')} **{low['price']:,}원**이에요."
                if low
                else ""
            ),
            None,
        )
    per = [c for c in pool if c.get("per100g")]
    best = min(per, key=lambda c: c["per100g"]) if per and value else min(pool, key=lambda c: c["price"])
    why = (
        f"100g당 **{best['per100g']:,}원**으로, 중량이 적힌 {len(per)}개 중 가장 싸요."
        if per and value and len(per) > 1
        else f"조건에 맞는 {len(pool)}개 중 값이 가장 낮아요."
        if len(pool) > 1
        else "조건에 맞는 것이 이것 하나예요."
    )
    if value and len(per) < len(pool):
        why += f" 중량을 모르는 {len(pool) - len(per)}개는 양까지 견주지 못했어요."
    return (
        f"앞서 보여 드린 {len(cards)}개 중에서 하나만 고르면 **{circled(int(best.get('rank') or 1))} {best.get('title')}**이에요. **{best['price']:,}원**이고, {why}"
        " 배송비와 맛은 견주지 않았어요.",
        best,
    )
