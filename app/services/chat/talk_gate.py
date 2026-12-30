"""검색 전에 먼저 읽는 말 — 멈춤·인기 주장·혜택·배송·대량 구매 조건 (2026-12-18 사용자 시험 대화 10세트).

시험에서 '그만 찾아줘'를 '그만'으로, '한 곳으로 보내면 돼'를 '한 곳'으로, '30% 할인이라는데'를 '30%'로,
'사람들이 많이 산다니까'를 그 문장으로 검색했다. 공통 순서:

    1. 멈춤('그만 찾아줘')이 가장 먼저 — 검색·링크·칩 없이 끝낸다
    2. 근거 자료가 없는 기준(판매량·후기·재구매·'후회 없는')은 없다고 밝히고, 검색 관심과 판매를 섞지 않는다
    3. 상품이 정해지지 않아도 조건(인원·1인당 개수·배송지·총예산·회원 아님 …)은 기억한다 (state['buy_conds'])
    4. 확인할 수 없는 것(할인 전 가격·도착일·매장 재고)은 '모른다'와 어디서 확인하는지를 말한다

이 모듈은 문장만 읽고 답 글을 만든다. 보여 준 상품이 있어야 하는 말(비싸다·맛보기·언제 와 …)은 buy_help 가 받는다.
"""

from __future__ import annotations

import re

_STOP = re.compile(
    r"^(?:그럼\s*|이제\s*|아\s*)?(?:그만\s*(?:찾아|해|할래|하자|볼래|보여|알려)\S*|이제\s*됐어\S*|됐어요?|안\s*찾아도\s*(?:돼|돼요)|"
    r"검색\s*그만\S*|더\s*안\s*찾아도\s*(?:돼|돼요)|여기까지(?:만)?\s*(?:할게|할래|하자|요)?)\s*[.!~]*$"
)
_NO_BUY_IF = re.compile(
    r"(?:없으면|아니면|안\s*되면|없다면)\s*(?:오늘은\s*|그냥\s*|이번엔\s*)?(?:안\s*살(?:래|게|래요|게요)|사지\s*않을\S*|안\s*사)"
)
_POPULAR = re.compile(
    r"(?:사람들이?|다들|남들)\s*(?:\S+\s*){0,2}(?:많이\s*)?(?:사는|산다|산대|사니까|산다니까|사더라)|판매량|후회\s*없|실패\s*없|"
    r"재구매(?:율)?|베스트\s*셀러|리뷰\s*(?:가\s*)?(?:제일|가장)\s*좋은|반응\s*(?:이\s*)?(?:제일|가장)?\s*좋은|많이\s*(?:팔리는|나가는)\s*(?:건|거|게)"
)
_SHOP = re.compile(r"추천|찾아|골라|보여")
# 2026-12-19 시험 PDF 9 '인기후기 추천' — 같은 안내를 되풀이하고, '살지'·'처음'을 검색했고, '유행이라고 사라고 하지 마'에 첫 인사로 돌아갔다
_WHY_BUY = re.compile(
    r"(?:맛있어서|맛\s*때문에|좋아서|맛있다고)\s*(?:사는|산다|사|샀)\S*\s*.{0,10}(?:모르|몰라|알\s*수\s*없|모른다)"
    r"|왜\s*(?:사는지|산대|사는\s*거)"
)
_DECIDE = re.compile(
    r"(?:살지|살까|사도\s*될지|사야\s*할지|살\s*만한지)\s*(?:말지\s*)?.{0,8}(?:판단|결정|정할|고를)\S*\s*.{0,12}(?:설명|알려|도와|정리|말해)"
    r"|(?:판단|결정)\s*(?:기준|할\s*수\s*있게|하게)\S*\s*.{0,8}(?:설명|알려|도와|말해)"
)
_FIRST_SMALL = re.compile(
    r"처음\s*(?:먹|사|맛보)\S*\s*.{0,10}(?:양\S*\s*(?:이|가)?\s*많으면|많으면|큰\s*거면|대용량은?)\s*(?:좀\s*)?(?:부담|남|걱정|싫)"
)
_NO_HYPE = re.compile(
    r"유행(?:이라고|이라서|이니까|한다고|하는\s*거라고)\s*.{0,8}(?:사라고|권하|추천하|밀지|사게)\S*\s*(?:하지\s*(?:는|도)?\s*)?(?:마|말아|않)"
    r"|광고처럼\s*(?:말하지|추천하지)\s*마|억지로\s*(?:사라고|권하지)"
)
_STRONG_POPULAR = re.compile(r"후회|판매량|재구매|산다니까|사니까")
_WORRY = re.compile(r"맛도\s*모르|양도\s*많|(?:살지|살까)\s*(?:말지\s*)?고민|고민(?:돼|되네|이야|이에요|이네)")
_MEMBER = re.compile(
    r"(?:유료\s*|와우\s*|멤버십\s*)?회원이?\s*(?:아니|아냐|아님)|회원\s*(?:혜택|가격)\s*(?:못|안)|"
    r"쿠폰(?:도|은)?\s*(?:못|안)\s*(?:써|쓰|받)|첫\s*구매\s*(?:쿠폰|할인)\S*\s*(?:못|안|아니)"
)
_DISCOUNT_CLAIM = re.compile(r"\d+\s*%\s*(?:할인|세일|off|OFF)|할인\s*(?:한다|이라|이래|한대|중이라)")
_ROCKET_Q = re.compile(r"로켓\S*\s*(?:표시|배송|배지)?\S*\s*(?:있으면|이면|이라도|면|붙으면)\s*(?:오늘|내일|바로|당일)")
_OFFLINE = re.compile(
    r"직접\s*(?:사러|가서|살게|사도|살래|살\s*거)|매장(?:에서|에|가서)\s*(?:살|사)|(?:마트|편의점)(?:에서|에|가서)\s*(?:살|사)\s*(?:게|래|도|러)"
)
_PEOPLE = re.compile(r"(\d{1,4})\s*(?:명(?!\s*당)|인(?!\s*(?:분|당)))(?:이|이서|이\s*먹)?")   # '1인분으로 바꿔 줘'는 레시피 인분 · '1인당'은 인원이 아니다
_GROUP = re.compile(r"회사|사무실|단체|모임|팀|직원|행사|학교|교회")
# 2026-12-21 네 세트 측정: '손님 한 명 더 온대'에 '알겠어요'라고만 하고 인원을 적지 않았다
_MORE = re.compile(r"(\d{1,3})\s*명\s*(?:이\s*)?(?:더|추가|늘)|(?:더|추가로)\s*(\d{1,3})\s*명\s*(?:이\s*)?(?:와|온|오|늘)")
_LESS = re.compile(r"(\d{1,3})\s*명\s*(?:이\s*|은\s*)?(?:못\s*(?:와|온|오)|안\s*(?:와|온|오)|빠|줄)")
# '한 명은 해산물을 안 좋아해' — 일행 가운데 몇 사람 이야기라 전체 인원이 아니다 (5명을 1명으로 바꿔 적었다)
_SOME_PEOPLE = re.compile(r"\d{1,3}\s*명(?:은|만|이|도)\s[^.?!]{0,20}?(?:안\s|못\s|싫|별로|빼|않|좋아)")
_ALL_PEOPLE = re.compile(r"(?:나까지|저까지|나\s*포함(?:해서)?|저\s*포함(?:해서)?|우리까지|총|모두|전부|다\s*합쳐서?)\s*(\d{1,4})\s*명")
# '인당 천오백 원'·'한 끼에 2천 원' — 한 사람·한 번 몫의 금액은 전체 예산이 아니다
_UNIT_WON = re.compile(r"(?P<per>1인당|인당|한\s*사람당|한\s*명당|한\s*분당|1명당|사람당|한\s*끼(?:에|당)?|한\s*번에|1회(?:에|당)?)\s*(?P<rest>\S.*)")
_TIMES = re.compile(r"(\d{1,2}|두|세|네|다섯|여섯|일곱|열)\s*(?:번|끼|회)(?!째)")
_PER = re.compile(
    r"(?:한\s*사람당|1인당|인당|한\s*명당|사람마다)\s*(한|하나|1|두|둘|2|세|셋|3|네|넷|4|다섯|5)(?!\s*[\d,.]*\s*(?:천|만|백|원|\d))\s*(?:개|봉|팩|세트)?\s*씩?"
    # 2026-12-19 시험 PDF 11·12: '서른 명이 하나씩 먹을 거야'를 읽지 못하고 1인당 개수를 다시 물었다
    r"|(?:\d+\s*명|사람)(?:이|들이|이서|에게|한테)?\s*(?:각각\s*|각자\s*)?(한|하나|1|두|둘|2|세|셋|3|네|넷|4|다섯|5)\s*(?:개|봉|팩|세트)?\s*씩"
)
_PLACE_ONE = re.compile(r"한\s*(?:곳|군데|주소|장소)(?:으로|로|에)|배송지\s*(?:는\s*)?(?:한\s*곳|하나)")
_CHANGE = re.compile(r"바꿔|바꿀|변경|줄었|늘었|줄어|늘어|으로\s*(?:해|할)")
_BULK_PRICE = re.compile(r"(?:대량|많이|여러\s*개)\s*(?:이면|으로\s*사면|사면)\s*\S{0,6}\s*(?:더\s*)?(?:싸|저렴|할인|깎)")
_PLAN = re.compile(
    r"(?:주문\s*(?:은\s*)?(?:하지\s*)?말고|아직\s*주문\s*(?:하지\s*)?(?:말고|안))\S*\s*(?:구성|조건)?\S*\s*(?:만\s*)?정리|구성(?:만)?\s*정리"
)
_N = {"한": 1, "하나": 1, "1": 1, "두": 2, "둘": 2, "2": 2, "세": 3, "셋": 3, "3": 3, "네": 4, "넷": 4, "4": 4, "다섯": 5, "5": 5}

# 2026-12-18 시험 PDF(회사 과자 나눔): '서른 명'·'스물네 명'을 숫자로 읽지 못해 인원이 빠졌다
_TENS = {"열": 10, "스무": 20, "스물": 20, "서른": 30, "마흔": 40, "쉰": 50, "예순": 60, "일흔": 70, "여든": 80, "아흔": 90}
_ONES = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
_KO_PEOPLE = re.compile(
    r"(?<![가-힣])(?P<h>(?:[이삼사오]?백)\s*)?(?P<t>열|스무|스물|서른|마흔|쉰|예순|일흔|여든|아흔)?\s*"
    r"(?P<o>한|하나|두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|아홉)?\s*(?=명)"
)


def ko_people(text: str) -> str:
    """'서른 명' → '30명', '스물네 명' → '24명'. 숫자로 쓴 것은 그대로."""

    def sub(m: re.Match) -> str:
        if not (m["h"] or m["t"] or m["o"]):
            return m.group(0)
        h = m["h"] or ""
        n = (({"이": 2, "삼": 3, "사": 4, "오": 5}.get(h.strip()[:1], 1) * 100) if h.strip() else 0)
        n += _TENS.get(m["t"] or "", 0) + _ONES.get(m["o"] or "", 0)
        return f"{n}" if n else m.group(0)

    return _KO_PEOPLE.sub(sub, text or "")


_DISCOUNT_ASK = re.compile(
    r"할인\s*(?:상품|제품|하는\s*(?:거|것|상품)|중인\s*(?:거|것|상품)|많이\s*하는)|세일\s*(?:상품|하는\s*거)"
)
_FIRST_PICK = re.compile(r"처음\s*(?:먹어\s*보는|맛보는)\s*(?:사람|분)\S*.*(?:하나|골라|추천)")
_PREF_ONLY = re.compile(
    r"^(?:일단\s*)?(?:맛만\s*(?:보고|볼래|보려고)\S*|조금만\s*(?:먹어\s*보고|사고|살래)\S*|단맛이?\s*(?:강한|센)\s*(?:건|거)?\s*싫\S*|"
    r"(?:너무\s*)?단\s*(?:거|건)\s*싫\S*)"
)


def read(text: str, has_list: bool = False) -> str | None:
    t = ko_people(" ".join((text or "").split()))
    if not t:
        return None
    if len(t) <= 90 and not _SHOP.search(t) and (u := unit_won(t)) and u["who"] and _PEOPLE.search(t):
        return "bulk_people"
    if len(t) > 60:
        return None
    if _STOP.match(t):
        return "stop"
    if _NO_HYPE.search(t):
        return "no_hype"
    if _DECIDE.search(t):
        return "decide"
    if _WHY_BUY.search(t):
        return "why_buy"
    if _FIRST_SMALL.search(t):
        return "first_small"
    if not has_list and _DISCOUNT_ASK.search(t):
        return "discount_ask"
    if not has_list and _FIRST_PICK.search(t):
        return "first_pick"
    if not has_list and _PREF_ONLY.search(t) and not _SHOP.search(t):
        return "pref"
    if _NO_BUY_IF.search(t):
        return "no_buy_if"
    if _PLAN.search(t):
        return "plan"
    if _ROCKET_Q.search(t):
        return "rocket_q"
    if _DISCOUNT_CLAIM.search(t):
        return "discount_claim"
    if _MEMBER.search(t):
        return "member"
    if _BULK_PRICE.search(t):
        return "bulk_price"
    if re.search(r"몇\s*묶음|묶음\s*수|몇\s*개\s*(?:사야|필요)|몇\s*(?:팩|박스)\s*(?:사야|필요)", t):
        return "packs"
    if re.search(r"예산\S*\s", t) and re.search(r"올려|내려|바꿔|으로\s*(?:할|해)|늘려|줄여", t) and not _SHOP.search(t):
        from app.services.chat.budget import parse_budget

        if (b := parse_budget(t)) and b.get("max"):
            return "budget_set"
    # 2026-12-19 시험 PDF 11·12: '예산은 총 사만 원.'을 '총 .'으로 찾았다 — 예산만 말한 짧은 문장은 예산 기록
    if re.match(r"^(?:그리고\s*)?예산\S*\s*(?:은|는|이)?\s*(?:총|전체|합쳐서|모두)?\s*\S{1,10}\s*원\S*\s*(?:이야|이에요|예요|정도|까지|이하|야)?\s*[.!]?$", t):
        from app.services.chat.budget import parse_budget

        if (b := parse_budget(t)) and b.get("max"):
            return "budget_set"
    if _PER.search(t) or _PLACE_ONE.search(t):
        return "bulk_detail"
    if (m := _PEOPLE.search(t)) and (_GROUP.search(t) or int(m.group(1)) >= 10 or (_CHANGE.search(t) and "명" in m.group(0))) \
            and not _SHOP.search(t):
        return "bulk_people"
    if (_MORE.search(t) or _LESS.search(t)) and not _SHOP.search(t):
        return "bulk_people"
    if _OFFLINE.search(t):
        return "offline"
    if _POPULAR.search(t) and (not _SHOP.search(t) or _STRONG_POPULAR.search(t)) and not re.search(r"이유|기준", t):
        return "popular"
    if _WORRY.search(t) and not _SHOP.search(t):
        return "worry"
    return None


def unit_won(t: str) -> dict | None:
    """'인당 천오백 원 넘기면 안 돼' → {'who': True, 'won': 1500, 'per': '1인당', 'label': '1,500원 이하'}."""
    from app.services.chat.budget import _man, parse_budget

    m = _UNIT_WON.search(t)
    b = parse_budget(m["rest"][:24]) if m else None
    if not b or not b.get("max") or b.get("none") or b["span"][0] > 3:
        return None
    won = round(b["max"] / 1.1) if b.get("soft") else b["max"]
    per = re.sub(r"\s", "", m["per"])
    who = bool(re.search(r"인당|사람|명|분당", per))
    return {"who": who, "won": won, "per": "1인당" if who else "한 끼" if "끼" in per else "한 번",
            "label": f"{_man(won)} {'정도' if b.get('soft') and not re.search(r'넘기|넘으|넘지|초과', m['rest'][:24]) else '이하'}"}


def _heads(t: str, c: dict) -> int | None:
    """이번 말로 바뀐 인원. '나까지 다섯 명'·'한 명 더'·'한 명 못 온대'."""
    if m := _ALL_PEOPLE.search(t):
        return int(m.group(1))
    if m := _MORE.search(t):
        return c["people"] + int(m.group(1) or m.group(2)) if c.get("people") else None
    if (m := _LESS.search(t)) and c.get("people") and c["people"] > int(m.group(1)):
        return c["people"] - int(m.group(1))
    return None


# '매운 거 제외'·'매운 거 싫음'·'매운 거는 치아라' — 답은 바뀌어도 조건으로 남지 않았다 (2026-12-24)
_HOT_OUT = re.compile(r"매운\s*(?:거|것|건|맛)\S{0,2}\s*(?:다\s*|좀\s*)?(?:싫(?!\S*\s*(?:아니|않))|빼|제외|별로|치아라|치워|아웃|못\s*먹)")


def remember(text: str, conds: dict | None) -> dict:
    """문장에서 구매 조건을 읽어 기억에 더한다 — 상품이 정해지지 않아도 (사람 수·1인당·배송지·회원 아님·총예산)."""
    from app.services.chat.budget import parse_budget

    c = dict(conds or {})
    c.pop("_changed", None)
    from app.services.chat import people_say

    t = ko_people(people_say.whole(" ".join((text or "").split())))
    unit = unit_won(t)
    if n := _heads(t, c):
        if c.get("people") and c["people"] != n:
            c["people_prev"] = c["people"]
        c["_changed"] = "people" if c.get("people") and c["people"] != n else "new"
        c["people"] = n
    elif _MORE.search(t) or _LESS.search(t):
        c["_changed"] = "people_unknown"
    elif (m := _PEOPLE.search(_SOME_PEOPLE.sub(" ", t))) and (_GROUP.search(t) or int(m.group(1)) >= 10 or c.get("people")):
        if c.get("people") and c["people"] != int(m.group(1)):
            c["people_prev"] = c["people"]
            c["_changed"] = "people"
        elif not c.get("people"):
            c["_changed"] = "new"
        c["people"] = int(m.group(1))
    if _GROUP.search(t) and re.search(r"나눠|나누|돌리|간식|먹을", t):
        c["share"] = True
    if not unit and c.get("_changed") == "people" and (c.get("unit_cap") or {}).get("who") and c.get("budget_total") \
            and not c.get("total_said"):
        c["budget"] = f"{c['unit_cap']['won'] * c['people']:,}원 이하"      # 1인당 금액이 정해져 있으면 인원에 맞춰 총액도 바뀐다
    if unit and unit["who"]:
        if c.get("people") and re.search(r"하나씩|한\s*개씩|1개씩", t):
            c["per"] = 1
    elif m := _PER.search(t):
        per = _N.get(m.group(1) or m.group(2), 1)
        if c.get("per") and c["per"] != per:
            c["_changed"] = "per"
        c["per"] = per
    if _PLACE_ONE.search(t):
        c["places"] = 1
    if re.search(r"개별\s*포장|낱개\s*포장|하나씩\s*포장", t):
        c["indiv"] = True  # 2026-12-19 시험 PDF 11·12 '개별 포장이면 좋겠어' — 상품명 표기로만 확인
    if _MEMBER.search(t):
        c["no_member"] = True
        if re.search(r"쿠폰", t):
            c["no_coupon"] = True
    if re.search(r"(?:더\s*)?사지\s*않|안\s*살|추가\s*구매", t) and re.search(r"무료\s*배송|배송비", t):
        c["no_extra"] = True
    # 2026-12-18 시험 PDF(즉석국): '혼자 먹을'을 '처음 맛보기'로 바꿔 말했다 — 혼자 먹을 양과 맛보기를 나눈다
    solo = re.search(r"혼자\s*(?:먹|드|살)|1인분|1인\s*가구|한\s*끼(?:만|용)", t)
    if solo:
        c["solo"] = True
    if re.search(r"맛만|맛보기|조금만|처음\s*(?:먹어|맛|사)|소량", t) or (re.search(r"작은\s*구성", t) and not solo):
        c["trial"] = True
    if re.search(r"맵지\s*(?:는|도)?\s*(?:않|말)|덜\s*맵|안\s*매운|순한\s*맛", t) or _HOT_OUT.search(t):
        c["not_hot"] = True
    if NO_BIG.search(t) or _FIRST_SMALL.search(t):
        c["no_big"] = True
    if _FIRST_SMALL.search(t):
        c["trial"] = True
    if _NO_HYPE.search(t):
        c["no_hype"] = True
    if re.search(r"양(?:은|이)?\s*많아도\s*(?:괜찮|돼|상관)|대용량도\s*(?:괜찮|돼)", t):
        c["big_ok"] = True  # 맛보기는 그대로 — 양 선호만 바뀐다 (시험 9-4)
    if re.search(
        r"단\s*(?:거|것|건|게)\s*싫|단맛이?\s*(?:강한|센)\s*(?:건|거|것)?\s*싫|너무\s*달지\s*않|달지\s*않은|덜\s*단|덜\s*달[고게아]", t
    ):
        c["not_sweet"] = True
    from app.services.chat import price_talk

    # 'A는 6천 원, B는 8천 원'처럼 상품 값을 알려 준 말은 예산이 아니다 (price_talk.told)
    if unit and unit["who"] and c.get("people"):
        if c.get("budget"):
            c["budget_prev"] = c["budget"]
        c.update(unit_cap=unit, budget=f"{unit['won'] * c['people']:,}원 이하", budget_total=True)
    elif unit and not unit["who"] and (b := parse_budget(t)) and b.get("max") and b["max"] > unit["won"] * 1.1:
        # 2026-12-22: '한 끼에 7천 원쯤. 주문 전체는 배송비까지 2만 원' — 둘을 따로 적는다
        c.update(unit_cap=unit, budget=b["label"].replace(" 정도", " 이하"), budget_total=True)
        if re.search(r"배송비\s*(?:까지|포함|합쳐|더해)", t):
            c["with_ship"] = True
    elif unit and (unit["who"] or (k := _TIMES.search(_UNIT_WON.sub(" ", t))) and k.group(1) != "1"):
        c["unit_cap"] = unit        # '다섯 번 먹을 걸 한 번에 2천 원' — 전체 예산으로 적지 않는다
    elif (b := parse_budget(t)) and b.get("max") and not b.get("none") and not price_talk.told(t) and price_talk.told_final(t) is None:
        if c.get("budget") and c["budget"] != b["label"]:
            c["budget_prev"] = c["budget"]
        total = re.search(r"전체|총|모두\s*합쳐|다\s*합쳐|통틀어", t)
        c["budget"] = (
            b["label"].replace(" 정도", " 이하")
            if re.search(r"까지|이하|안에|넘지|올릴|올려|내릴|내려|으로\s*(?:할|바꿀|바꿔)", t) or total or c.get("budget_total")
            else b["label"]
        )
        if total:
            c["budget_total"] = True
        if re.search(r"배송비\s*(?:까지\s*)?(?:포함|합쳐|더해)", t):
            c["with_ship"] = True
    if m := re.search(r"(오늘|내일|모레)\s*(?:저녁|아침|점심|밤)?\s*까지\s*(?:필요|받아야|받을|와야|써야|도착)", t):
        c["deadline"] = m.group(0).split("까지")[0].strip()
    # 2026-12-19 시험 PDF: '내일 줄 과자 선물' — 주거나 가져갈 날도 기한
    elif m := re.search(
        r"(오늘|내일|모레)\s*(저녁|아침|점심|밤)?\s*에?\s*(?:먹을|먹으려|먹어야|드실|줄|드릴|전달할|가져갈|선물할|보낼|필요한)", t
    ):
        c["deadline"] = " ".join(x for x in (m.group(1), m.group(2)) if x)
    if HAS_MICROWAVE.search(t) and not NO_MICROWAVE.search(t):
        c.pop("no_microwave", None)
    if NO_MICROWAVE.search(t):      # '전자레인지는 점검 중이라 못 써' — 반대로 '데우기만 하면 되는 것'으로 적었다
        c["no_microwave"] = True
        c.pop("heat_only", None)
    elif re.search(r"데우기\s*만|데워\s*(?:서\s*)?(?:만\s*)?먹(?!는?\s*(?:건|거|것|게)?\s*(?:은|는)?\s*(?:싫|말고|빼))|전자\s*레인지|(?<![가-힣])렌지", t) \
            and not HEAT_ALSO.search(t) \
            and not (HAS_MICROWAVE.search(t) and not re.search(r"데우|데워|렌지로|레인지로", t)):
        # 2026-12-22: '전자레인지는 있고'는 가진 도구를 말한 것 — 데우기만 하는 것만 찾는다는 뜻이 아니다
        c["heat_only"] = True
        if re.search(r"전자\s*레인지|(?<![가-힣])렌지", t):
            c.pop("no_microwave", None)
            c.pop("cold", None)
    if re.search(r"차갑게\s*(?:먹|드)|안\s*데우|데우지\s*않|데울\s*(?:수|데)\S*\s*없", t):
        c["cold"] = True
        c.pop("heat_only", None)
    if re.search(r"나트륨\S*\s*(?:이|은|이\s*좀)?\s*(?:낮|적)|저나트륨|덜\s*짠|안\s*짠", t):
        c["low_sodium"] = True  # 그록 시나리오 C — 표기·영양 표시로만 본다 (건강 효과는 말하지 않는다)
    if re.search(r"선물\s*포장|포장(?:은|이)?\s*(?:필요|해\s*줘|있어야)", t):
        c["gift_wrap"] = True
    from app.services.chat import group_say

    return group_say.remember(text, dict(conds or {}), c)     # 2026-12-22: 한 몫의 값·받는 곳·세트 수·가정한 숫자를 나눈다


def josa(word: str, a: str, b: str) -> str:
    """받침이 있으면 a, 없으면 b."""
    ch = (word or " ")[-1]
    return a if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else b


# '데워 먹는 제품도 같이 비교해 줘' — 함께 보자는 말이지 데우기만 하는 것만 찾는다는 말이 아니다 (2026-12-22)
HEAT_ALSO = re.compile(r"(?:데워\s*(?:서\s*)?먹|데우기만\s*하)\S*\s*(?:제품|상품|거|것|쪽|완제품|간편식)?도(?![가-힣])")
HAS_MICROWAVE = re.compile(r"(?:전자\s*레인지|(?<![가-힣])렌지)\s*(?:는|은|도|가)?\s*(?:집에\s*|회사에\s*)?있(?!는\s*데서)")
NO_MICROWAVE = re.compile(
    r"(?:전자\s*레인지|(?<![가-힣])렌지)(?!\s*(?:만|밖에|뿐))(?:는|은|가|이|도|를)?\s*(?:(?!있|되고|돼|만|밖에)[^,.!?]){0,14}?"
    r"(?:없(?!어도\s*되는지)|못\s*(?:써|쓰|쓴|돌)|고장|점검|안\s*(?:돼|되|써|쓰|쓸)|말고)"
)
NO_BIG = re.compile(
    r"(?:큰|대용량|많은)\s*(?:묶음|구성|포장|세트|거|것|걸|건)\S*\s*(?:으로|은|는)?\s*(?:바꾸지|하지|사지|고르지)?\s*(?:는\s*)?(?:말|싫|빼)"
    r"|묶음\S*\s*(?:은|으로)?\s*(?:싫|말고|빼)|대용량\S*\s*(?:은|으로)?\s*(?:싫|말고|빼)"
    r"|(?:큰|대용량|많은)\s*(?:묶음|구성|포장|세트)\S*\s*(?:은|는)?\s*(?:필요\s*없|안\s*필요|됐)"
)


def cond_lines(c: dict) -> list[str]:
    out = []
    if c.get("solo"):
        out.append("혼자 먹을 양 — 큰 묶음보다 작은 구성")
    if c.get("not_hot"):
        out.append("너무 맵지 않게 (상품명의 매운 메뉴 표기로 뺌)")
    if c.get("servings") and not c.get("solo"):
        out.append(f"{c['servings']}인분 정도 — 큰 묶음보다 작은 구성")
    if c.get("no_big") and not c.get("solo") and not c.get("servings"):
        out.append("큰 묶음은 빼기")
    if c.get("trial"):
        out.append("처음 맛보기 — 큰 구성보다 작은 구성")
    if c.get("big_ok"):
        out.append("양은 많아도 괜찮음")
    if c.get("no_hype"):
        out.append("유행만으로 권하지 않기 — 맞는 근거가 없으면 사지 않는 쪽도 말하기")
    if c.get("not_sweet"):
        out.append("너무 단 건 피하기 (상품명만으로는 단맛을 가르지 못해요)")
    if c.get("share"):
        out.append("회사·모임에서 나눠 먹기 — 나눠 줄 수 있는 개별 포장 단위로 셈")
    if u := c.get("unit_cap"):
        out.append(f"{u['per']} {u['label']}")
    if c.get("budget"):
        out.append(("전체 " if c.get("budget_total") else "") + f"예산 {c['budget']}"
                   + (" · 배송비 포함 총액" if c.get("with_ship") else " (배송비 포함 여부 확인 필요)" if c.get("budget_total") else ""))
    if c.get("people"):
        per = c.get("per")
        out.append(f"{c['people']}명" + (f" · 1인당 {per}개 → 총 **{c['people'] * per}개**" if per else ""))
    elif c.get("per"):
        out.append(f"1인당 {c['per']}개")
    if c.get("places") == 1:
        out.append("배송지 1곳")
    from app.services.chat import group_say

    out += group_say.lines(c)
    if c.get("indiv"):
        out.append("개별 포장 선호 (상품명 표기로만 확인)")
    if c.get("no_microwave"):
        out.append("전자레인지 없이 먹는 것")
    if c.get("cold"):
        out.append("데우지 않고 먹는 것")
    if c.get("bought"):
        out.append(f"이미 사신 것: {'·'.join(c['bought'])}")
    if c.get("ok_if"):
        out.append(f"{'·'.join(c['ok_if'])}: 따로 담겨 빼기 쉬우면 괜찮음 (구성 확인 필요)")
    for who, foods in (c.get("avoid_of") or {}).items():
        out.append(f"{who}분은 {'·'.join(foods)} 빼기 (입맛)")
    if c.get("heat_only"):
        out.append("데우기만 하면 되는 완제품")
    if c.get("low_sodium"):
        out.append("나트륨 낮은 것 ('저나트륨' 표기나 영양 표시로만 봐요)")
    if c.get("deadline"):
        out.append(f"{c['deadline']}까지 필요 (도착일은 판매처에서 확인)")
    if c.get("gift_wrap"):
        out.append("선물 포장 필요 (상품명 표기로만 볼 수 있어요)")
    elif c.get("gift_wrap_check"):
        out.append("상품명에 선물 표기만 있는 것은 '포장 확인 필요'")
    if c.get("drop_keys"):
        out.append(f"빼기로 한 상품 {len(c['drop_keys'])}개")
    if c.get("no_member"):
        out.append("회원 혜택 없음" + (" · 쿠폰 못 씀" if c.get("no_coupon") else ""))
    if c.get("no_extra"):
        out.append("무료배송을 맞추려고 더 사지 않기")
    return out


def answer(kind: str, conds: dict, last_query: str | None, has_list: bool) -> tuple[str, list[str]]:
    q = last_query or ""
    if kind == "stop":
        return "알겠어요. 여기서 멈출게요. 필요해지면 언제든 다시 말씀해 주세요.", []
    if kind == "discount_ask":
        return (
            "할인·쿠폰 정보는 저희가 받는 상품 정보에 없어서 **할인 중인 상품만 골라 드리지는 못해요.** "
            "대신 같은 식품끼리 가격·100g당 가격으로 견줘 드릴 수 있어요. 찾으시는 식품 이름을 말씀해 주세요."
        ), ["요즘 뜨는 식품 뭐야?"]
    if kind in ("first_pick", "pref"):
        lines = cond_lines(conds)
        head = ("알겠어요. **" + " · ".join(lines) + "**로 기억할게요. ") if lines else ""
        return (
            head
            + "어떤 식품으로 볼까요? 식품 이름을 말씀해 주시면 처음 맛보기 좋게 **작은 구성**부터 보여 드릴게요."
            + (
                " 단맛은 상품명만으로 가를 수 없어서 원재료·당류 표시를 함께 봐 주세요."
                if conds.get("not_sweet")
                else ""
            )
        ), ["요즘 뜨는 식품 뭐야?"]
    if kind == "no_buy_if":
        return (
            "알겠어요. 조건에 맞는 상품이 확인되지 않으면 **이번에는 사지 않는 걸로** 둘게요. 더 권하지 않을게요."
        ), []
    if kind == "why_buy":
        return (
            "**네, 맛 때문에 사는지도 알 수 없어요.** 사는 이유·맛 평가는 후기나 설문 자료가 있어야 하는데, 저희는 그 자료를 받지 않아요. "
            "대신 확인할 수 있는 건 있어요 — 상품명에 적힌 **맛·구성·용량**, 자료가 있으면 **원재료·영양 표시**, 그리고 **가격과 양**이에요. "
            "후기를 읽은 것처럼 맛을 평가하지는 않을게요."
        ), ["살지 판단할 기준 알려 줘"]
    if kind == "decide":
        food = last_query
        lines = [
            "**입맛에 맞는 종류인지** — 단맛·향·식감 중 평소 피하는 게 있으면 그것부터 봐요",
            "**처음 내는 돈과 양** — 남기면 아까우니 작은 구성이 있는지, 총액이 부담 없는지",
            "**보관·조리** — 냉동·냉장 자리, 먹는 속도, 조리가 필요한지",
        ]
        head = "유행보다 **고객님께 맞는지**로 보면 돼요. " + (
            f"**{food}**{'을' if (ord(food[-1]) - 0xAC00) % 28 else '를'} 살지 정할 때는 이 세 가지를 보세요."
            if food and "가" <= food[-1] <= "힣"
            else "살지 정할 때는 이 세 가지를 보세요."
        )
        tail = (
            f"이 기준으로 **{food}** 후보를 다시 견줄까요?"
            if food
            else "보고 계신 식품이 있으면 이름을 말씀해 주세요. 이 기준으로 정리해 드릴게요."
        )
        return head + "\n\n" + "\n".join(f"- {x}" for x in lines) + "\n\n" + tail, (
            [f"{food} 작은 구성으로 보여 줘"] if food else ["요즘 뜨는 식품 뭐야?"]
        )
    if kind == "first_small":
        return (
            "네, **처음 맛보기 · 작은 구성**으로 기억할게요. 묶음이 개당 싸더라도 남길 것 같으면 먼저 권하지 않을게요. "
            + (
                "보던 후보도 이 기준으로 다시 볼까요?"
                if has_list
                else "어떤 식품을 보고 계신가요? 아직 없으면 요즘 관심 받는 것 중에서 작은 구성으로 보여 드릴게요."
            )
        ), (["작은 구성만 보여 줘"] if has_list else ["요즘 뜨는 식품 뭐야?"])
    if kind == "no_hype":
        return (
            "네, 유행은 **살펴볼 계기로만** 둘게요. 앞으로 고를 때도 입맛·양·가격에 맞는 근거가 부족하면 "
            "**사지 않는 쪽도** 말씀드리고, 단점도 같이 짚을게요."
        ), []
    if kind == "popular" and str(conds.get("_last_stage") or "") == "talk_popular":
        # 같은 안내를 두 번 하지 않는다 (2026-12-19 시험 PDF 9)
        return (
            "앞서 말씀드린 대로 판매량·후기는 확인하지 못해요. 대신 **살지 판단할 기준**(입맛 · 처음 내는 돈과 양 · 보관)으로는 도와드릴 수 있어요."
        ), ["살지 판단할 기준 알려 줘"]
    if kind == "popular":
        md = (
            "판매량·후기·재구매 같은 자료는 저희가 받지 않아서 **사람들이 실제로 많이 사는지는 알려 드리지 못해요.** "
            "저희가 보여 드리는 '요즘 뜨는'은 **검색 관심이 평소보다 늘었다는 것**이지 판매량이나 맛을 뜻하지 않아요. "
            "그래서 사도 후회 없다고 말씀드릴 수는 없어요 — 처음이면 작은 구성으로 맛을 보고 정하시는 게 부담이 적어요."
        )
        return md, (["맛만 볼래"] if has_list else ["요즘 뜨는 식품 뭐야?"])
    if kind == "worry":
        md = (
            "맛을 모르고 양이 많으면 고민되죠. 처음엔 **작은 구성**으로 맛을 보고, 보관할 수 있는 양인지도 함께 보세요. "
            "필요하면 이번엔 사지 않으셔도 괜찮아요."
        )
        return md, (["맛만 볼래"] if has_list else [])
    if kind == "member":
        md = (
            "알겠어요. 저희가 보여 드리는 가격은 **회원 혜택·쿠폰을 넣지 않은 표시 가격**이에요. "
            "그래서 혜택 없이 비교해도 순서는 같아요. 실제 결제 금액은 판매처 결제 화면에서 확인해 주세요."
        )
        return md, (["가격 낮은 순으로"] if has_list else [])
    if kind == "discount_claim":
        md = (
            "할인 전 가격이 얼마였는지는 저희가 확인하지 못해서, **할인율만으로 싸다고 볼 수는 없어요.** "
            "같은 식품끼리 **100g당 가격**으로 견주는 게 더 확실해요. 식품 이름을 말씀해 주시면 그렇게 견줘 드릴게요."
        )
        return md, (["100g당 가격 낮은 순으로"] if has_list else [])
    if kind == "rocket_q":
        md = (
            "로켓배송 **표시**는 배송 방식이 그렇다는 뜻이지, 오늘이나 내일 도착을 확정하는 건 아니에요. "
            "도착 예정일은 주소와 주문 시각에 따라 달라서, 판매처 상품 페이지에서 **내 주소 기준 도착 예정일**을 확인해 주세요."
        )
        return md, (["로켓배송만 보여줘"] if has_list else [])
    if kind == "offline":
        md = (
            "매장 위치·재고·영업시간은 저희가 확인하지 못해요. "
            + (f"가까운 마트나 편의점에서 **{q}**을(를) 찾아보시고, " if q else "가까운 마트나 편의점에서 찾아보시고, ")
            + "지도 앱에서 영업시간을 먼저 확인하시면 헛걸음을 줄일 수 있어요."
        )
        return md, []
    if kind == "bulk_price":
        md = "**아니요, 많이 산다고 자동으로 할인되는 건 아니에요.** 수량 할인 정보는 판매처마다 달라서 저희가 확인하지 못해요."
        need = need_count(conds)
        if need and conds.get("_cards"):
            md += f" 대신 **{need}개**를 준비하려면 몇 묶음이 필요하고 얼마가 드는지 견줘 볼게요.\n\n" + packs_md(conds["_cards"], need, _total(conds))
        elif need:
            md += f" 대신 **{need}개**를 준비하려면 몇 묶음이 필요하고 얼마가 드는지 견줘 드릴 수 있어요."
        else:
            md += " 대신 **1개당(또는 100g당) 가격**으로 견줘 드릴 수 있어요. 수량 할인·견적은 판매처에 문의해 주세요."
        return md, []
    if kind == "budget_set":
        md = (
            f"예산을 **{conds.get('budget')}**로 바꿨어요."
            if conds.get("budget_prev") or not conds.get("budget_total")
            else f"**전체 예산 {conds.get('budget')}**로 기록할게요. 배송비 포함 여부는 아직 정하지 않았어요."
        )
        rest = [x for x in cond_lines(conds) if "예산" not in x]
        if rest:
            md += " 나머지 조건(" + " · ".join(re.sub(r"\*", "", x) for x in rest) + ")은 그대로예요."
        return md, []
    if kind == "packs":
        need = need_count(conds)
        if not need:
            return "몇 명에게 몇 개씩 나눠 줄지 알려 주시면 필요한 묶음 수를 계산해 드릴게요.", []
        if not conds.get("_cards"):
            return (f"**총 {need}개**가 필요해요. 어떤 상품으로 준비하실지 정해지면 상품마다 필요한 묶음 수와 상품가 합계를 "
                    "계산해 드릴게요."), []
        return f"**총 {need}개**를 준비하려면:\n\n" + packs_md(conds["_cards"], need, _total(conds)), []
    if kind == "plan":
        # 2026-12-18 시험 PDF: 인원·총수량이 빠졌고 '식품 이름을 말씀해 주세요'를 다시 물었다 — 기억한 것만, 새 검색·상품 없이
        lines = cond_lines(conds)
        md = "지금은 사지 않고 **준비할 구성만** 정리할게요.\n\n**필요한 구성**\n"
        if q:
            md += f"- 상품: {q}\n"
        md += "\n".join(f"- {x}" for x in lines) if lines else "- 아직 정한 조건이 없어요"
        todo = []
        if conds.get("budget") and not conds.get("with_ship"):
            todo.append("배송비를 예산에 넣을지")
        if need_count(conds):
            todo.append("상품마다 실제 개별 포장 개수 (상품명 표기와 다를 수 있어요)")
        if conds.get("places"):
            todo.append("한 곳으로 받아도 묶음마다 배송비가 따로 붙는지")
        if todo:
            md += "\n\n**아직 확인이 필요한 것**\n" + "\n".join(f"- {x}" for x in todo)
        return md, []
    # bulk_people · bulk_detail — 바뀐 것을 먼저 말하고, 인원 × 1인당 = 총수량을 늘 다시 셈한다
    lines = cond_lines(conds)
    need = need_count(conds)
    if conds.get("_changed") == "people_unknown":
        md = "처음 인원을 아직 몰라서 더하거나 빼지 못했어요. **모두 몇 명**인지 알려 주세요."
    elif conds.get("_changed") == "people" and conds.get("people"):
        md = f"**{conds['people']}명**으로 바꿨어요."
        if need:
            md += f" 한 사람당 {conds['per']}개는 그대로라 총 **{need}개**가 필요해요."
    elif conds.get("_changed") == "per" and need:
        md = f"한 사람당 **{conds['per']}개**로 바꿨어요. {conds['people']}명이라 총 **{need}개**가 필요해요."
    elif need and conds.get("_changed") in ("new", None) and conds.get("people") and conds.get("per"):
        md = f"{conds['people']}명에게 {conds['per']}개씩이면 총 **{need}개**가 필요하겠네요."
    else:
        md = f"**{conds['people']}명**으로 적어 둘게요." if conds.get("people") else "알겠어요."
    rest = [x for x in lines if not re.match(r"\d+명", x)]
    if rest:
        md += " 나머지 조건(" + " · ".join(re.sub(r"\*", "", x) for x in rest) + ")은 그대로 둘게요."
    if conds.get("people") and not conds.get("per"):
        md += " 한 사람당 몇 개씩인지 알려 주시면 총 개수를 계산해 드려요."
    if conds.get("budget_total") and not conds.get("with_ship"):
        md += " 배송비도 그 예산에 포함해서 볼까요?"
    if q and need:
        md += f" 앞서 본 **{q}**에서 {need}개를 맞추려면 몇 묶음이 필요한지 견줘 드릴 수 있어요."
    elif not q:
        md += " 어떤 식품으로 준비하실지 말씀해 주세요."
    return md, (["몇 묶음 필요한지 계산해 줘"] if q and need and has_list else [])


def _total(c: dict) -> str | None:
    return c.get("budget") if c.get("budget_total") else None


def need_count(c: dict) -> int | None:
    return c["people"] * c["per"] if c.get("people") and c.get("per") else None


_PACK = re.compile(r"(\d{1,4})\s*(?:개입|개|입|봉|팩|매)(?![가-힣]*월)")


def pack_count(title: str) -> int | None:
    """상품명에 적힌 '나눠 줄 수 있는 개수' — 5개 이상 표기만. '100개+ 100개'는 더한다. 모르면 None."""
    t = title or ""
    nums = [int(n) for n in _PACK.findall(t)]
    big = [n for n in nums if n >= 5]
    if not big:
        return None
    return sum(big) if "+" in t and len(big) >= 2 else max(big)


def packs_md(cards: list[dict], need: int, budget: str | None = None) -> str:
    """'48개를 준비하려면' — 상품마다 필요한 묶음 수·남는 개수·상품가 합계. 개수 표기가 없으면 '확인 필요'."""
    import math

    from app.services.chat import list_talk

    rows, unknown = [], []
    for i, c in enumerate(cards[:8]):
        n = pack_count(c.get("title") or "")
        if not n or not c.get("price"):
            unknown.append(f"{list_talk.mark(i)}")
            continue
        k = math.ceil(need / n)
        rows.append((k * c["price"], f"| {list_talk.mark(i)} {(c.get('title') or '')[:22]} | {n}개 | {k}묶음 | {k * n - need}개 | {k * c['price']:,}원 |"))
    out = []
    if rows:
        rows.sort()
        out.append("| 상품 | 개수(상품명 표기) | 필요한 묶음 | 남는 개수 | 상품가 합계 |\n|---|---|---|---|---|")
        out += [r for _p, r in rows]
        out.append("\n개수는 **상품명 표기 기준**이에요. 낱개 과자 수인지 개별 포장 수인지는 판매처 상세에서 확인해 주세요. 배송비는 넣지 않았어요.")
        from app.services.chat.budget import parse_budget

        cap = (parse_budget(budget or "") or {}).get("max")
        if cap and (over := [r.split()[1] for p, r in rows if p > cap]):
            out.append(f"{' · '.join(over)}는 상품가 합계가 전체 예산({budget})을 **넘어요.**")
    if unknown:
        out.append(f"{' · '.join(unknown)}는 상품명에 개수 표기가 없어 **배분 수량 확인 필요**로 두었어요.")
    return "\n".join(out)
