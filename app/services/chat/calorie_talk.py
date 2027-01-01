"""음식별 칼로리와 칼로리 낮은 음식 추천 (2027-01-01 사용자: '음식별 칼로리 분석 … 음식 추천에서 저칼로리를 고객에게 맞게 제시').

- 값은 식약처 식품영양성분DB 것만 쓴다 (data/food_reports/calorie/facts.yaml · DB 표 food_report). 자료에 없는 음식은 숫자를 말하지 않는다.
- 셈은 '100g당 열량 × 자료에 적힌 1인분 중량'뿐이다. 국·찌개·반찬은 밥을 더한 한 끼로 견준다 — 국만 놓고 24kcal 라고 권하지 않는다.
- 추천은 끼니·목표 칼로리·당기는 것·뺄 것으로 고르고, 이 대화에서 이미 빼 달라고 한 식품(buy_conds.out)도 뺀다.
- 살이 빠진다고 말하지 않는다. 지나치게 적은 목표나 자라는 아이의 감량에는 음식을 골라 주지 않고 상담을 권한다.
- 포장 상품(저칼로리 간식·도시락·라면 제품)과 질환·임신이 든 말은 예전 길이 받는다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services import food_report

TOPIC = "calorie"
STAGE = "calorie_talk"
MOST = 80
MEAL_CAP, NIGHT_CAP = 500, 350  # 목표를 말하지 않았을 때 고르는 선 — 답에 그대로 밝힌다
MEAL_FLOOR = 200  # 한 끼로 권하는 가장 적은 열량
LEAST_MEAL, LEAST_DAY = 200, 1200  # 이보다 적은 목표에는 음식을 골라 주지 않는다
RICE = "쌀밥"
SOURCE = "출처: 식약처 식품영양성분DB. 만드는 법과 담는 양에 따라 달라져요. 괄호 안은 계산한 양이에요."

_K = r"(?:칼로리|열량|킬로\s*칼로리|kcal)"
_KCAL = re.compile(_K, re.I)
_CAP = re.compile(
    rf"(?P<n>\d{{2,4}})\s*{_K}?\s*(?:이하|미만|이내|아래|안\s*넘|안으로|안쪽|밑|내외|정도|언더|대)\S{{0,3}}|(?P<m>\d{{2,4}})\s*{_K}",
    re.I,
)
_LOW = re.compile(
    rf"저\s*칼로리|로우\s*칼로리|{_K}\s*(?:가|는|도|이|은)?\s*(?:제일\s*|가장\s*|좀\s*|많이\s*|더\s*)?(?:낮|적|안\s*높|덜\s*나|부담\s*(?:없|적)|걱정\s*(?:없|적))[가-힣]*"
    r"|(?:다이어트|체중\s*(?:조절|관리|감량)|식단\s*(?:조절|관리))\s*(?:중\s*(?:인데|이라|이야|이에요|에)?|할\s*때|하는데|용|식)?(?:\s*(?:에|으로)\s*(?:좋은|맞는))?"
    r"|살\s*(?:이|도)?\s*(?:안|덜|적게)\s*(?:찌|찔)[가-힣]*|살\s*(?:을)?\s*(?:빼|뺄)[가-힣]*(?:\s*(?:하는데|중인데|싶은데))?",
    re.I,
)
_DIET = re.compile(r"살\s*(?:이|도|을)?\s*(?:안|덜|적게|빼|뺄)|다이어트|체중|감량")
_NOT = re.compile(
    r"임신|임산부|수유|당뇨|혈당|혈압|콜레스테롤|신장|콩팥|투석|통풍|항암|환자|수술|처방|복용|약\s*먹|알레르기|알러지|강아지|고양이|반려"
    r"|상품|제품|브랜드|최저가|가격|시세|주문|배송|장바구니|담아|찾아|파는|\d\s*원|만\s*원|밀키트|키트|도시락|쉐이크|셰이크|보조제|보충제|영양제|간편식|냉동식|선물"
    r"|블로그|유튜브|영상|사진|식당|맛집|카페|편의점|운동|소모|태우|빼려면|걷|뛰|효능|효과|부작용|단백질바|프로틴|제로|무설탕|저당|곤약"
    r"|이\s*(?:거|것|레시피|음식|요리)|그\s*(?:거|것|레시피)(?!로)|위에|방금|아까|\d\s*번(?!째)\s*(?:의\s*)?칼|식단\s*(?:짜|표|추천|만들)|일주일|\d\s*일치"
)
_KID = re.compile(r"초등|중학생|고등학생|청소년|아이(?!스|디어|템)|아기|애기|유아|어린이|애들|사춘기")
_STARVE = re.compile(
    r"굶|단식|하루\s*(?:한\s*끼|1\s*끼)만|안\s*먹고\s*(?:살|버티)|먹고\s*토|아무것도\s*안\s*먹|최대한\s*안\s*먹|극단적"
)
_DAY = re.compile(r"하루|일일|1일")
_CRIT = re.compile(
    r"(?:저\s*칼로리|칼로리\s*낮\S*)\S{0,2}\s*(?:음식|식품)?\S{0,2}\s*(?:의\s*)?(?:기준|뜻|정의|얼마부터|몇\s*칼로리\s*부터)"
)

_MEAL = {
    "아": r"아침|조식|출근\s*전",
    "점": r"점심|런치",
    "저": r"저녁|퇴근\s*(?:후|하고)",
    "야": r"야식|밤참|(?:한)?밤중?에|새벽에?|자기\s*전에?",
}
MEAL_NAME = {"아": "아침", "점": "점심", "저": "저녁", "야": "야식"}
# 당기는 것 → (말, 표의 칸에서 맞는 값)
_WANT = {
    "국물": r"국물|따뜻한|따듯한|뜨끈\S*|국(?:이나|으로|\s*종류)|찌개(?:로|나)|탕으로",
    "매운": r"매운|매콤\S*|얼큰\S*|칼칼\S*",
    "면": r"(?<![가-힣])면(?:\s*(?:요리|종류|음식)|으로|이나)?(?![가-힣])|국수\s*종류|면류",
    "밥": r"밥\s*(?:요리|종류|메뉴)|밥으로|한\s*그릇\s*(?:밥|요리)",
    "고기": r"고기(?:\s*(?:요리|반찬|종류))?|육류",
    "닭고기": r"닭(?:고기|\s*가슴\s*살)?(?![가-힣]*[갈발볶도꼬죽])",
    "소고기": r"(?:소|쇠)고기",
    "돼지고기": r"돼지(?:고기)?",
    "생선": r"생선",
    "해물": r"해물|해산물",
    "채소": r"채소|야채|나물",
    "두부": r"두부",
    "달걀": r"달걀|계란",
    "버섯": r"버섯",
    "찬": r"시원한|차가운|찬\s*(?:음식|거|것|걸)",
}
WANT = {k: re.compile(p) for k, p in _WANT.items()}
WANT_NAME = {"찬": "시원한 것", "국물": "국물 있는 것", "매운": "매콤한 것", "면": "면", "밥": "밥 종류"}
_PROTEIN = re.compile(r"단백질\S{0,2}(?:\s*(?:많|높|챙|풍부|위주)[가-힣]*)?|고단백")
_FULL = re.compile(
    r"든든\S*|배\s*(?:부른|부르게|안\s*고픈|찬)|포만감?\S*(?:\s*있\S*)?|양\s*(?:이|은)?\s*(?:많|넉넉)\S*|푸짐\S*"
)
_MILD = re.compile(r"안\s*(?:맵|매운|매콤)[가-힣]*|맵지\s*않[가-힣]*|덜\s*(?:맵|매운)[가-힣]*|순한")
_NO_RICE = re.compile(r"밥\s*(?:없이|빼고|말고|안\s*먹)[가-힣]*")
_OUT = re.compile(
    r"(?P<w>[가-힣]{1,6}?)(?:\s*(?:거|것|건|걸|음식|종류))?\s*(?:은|는|을|를|이|가|도|만)?\s*(?:들어간\s*(?:거|것|건)\S?\s*|들어간\s*)?"
    r"(?:빼고|빼\s*(?:줘|주세요|주|달라\S*)|빼|제외(?:하고|해\s*줘|해)?|말고|없는|싫어\S*|싫은데|싫고|못\s*먹\S*|안\s*먹\S*)"
)
_AND = re.compile(
    r"([가-힣]{1,6}?)\s*(?:이랑|랑|하고|와|과|,)\s*(?=[가-힣]{1,6}?\s*(?:은|는|을|를|이|가|도)?\s*(?:빼|제외|말고|없는|싫|못\s*먹|안\s*먹))"
)
_THAN = re.compile(r"\s*(?:대신(?:에)?|말고|보다(?:는)?)")
_LESS = re.compile(r"(?:이것?보다|그것?보다|여기서|좀|조금)?\s*더\s*(?:낮|적|가벼|줄)[가-힣]*|더\s*(?:저칼로리|낮은)")
_MORE = re.compile(
    r"(?:또\s*)?(?:다른|딴)\s*(?:거|것|건|걸|메뉴|음식)?[가-힣]{0,2}|더\s*(?:있어|보여|추천|알려)[가-힣]*|또\s*(?:없어|있어|뭐)[가-힣]*"
)
_NTH = re.compile(
    r"^(?:(?P<n>[1-3])\s*번(?:째)?|(?P<w>첫|두|세)\s*번째)\s*(?:거|것|걸|메뉴|음식)?\s*(?:의|을|를|로|으로)?\s*(?:레시피|만드는\s*(?:법|방법)|어떻게\s*만들\S*)"
)
_COMPARE = re.compile(r"뭐가|뭘|어느|어떤\s*(?:게|것|쪽)|비교|vs|중에|둘\s*중|차이|더|덜", re.I)
_SUM = re.compile(
    r"합(?:치|하|쳐|계|산|해)[가-힣]*|총|모두|다\s*먹으면|같이\s*먹으면|함께\s*먹으면|더하면|까지\s*먹으면"
)
_FILL = re.compile(
    r"추천|알려|골라|보여|말해|궁금|음식|메뉴|먹거리|먹을거리|요리|식사|끼니|한\s*끼|반찬|식품|종류|목록|리스트|뭐|뭘|무엇|무슨|어떤|어떻게|얼마나|얼마|몇|높은|높아|높나|높|많아|많은|많|낮은|낮아|낮|적은|적|큰|되|돼|될|나가|나와|나오"
    r"|있을까|있나|있어|있는|없어|없을까|없나|먹지|먹을까|먹을|먹으면|먹어야|먹고|먹기|먹는|먹|어도|어|해줄까|해줄|줄까|차려|차릴까|차릴|드실|드시|마시|해\s*먹|만드는|만들|좋은|좋을까|좋아|좋|괜찮은|괜찮|맛있는|맛있게|맛있|가벼운|가볍게|가벼|부담\s*없|싶은데|싶어|싶|할까|할|해|하|줘|주세요|주|봐|좀|요즘|지금|오늘|내일|이번|나|저|내가|제가|우리|혼자|남편|아내|엄마|아빠|부모님|가족|친구|둘이|같이|함께"
    r"|그럼|그러면|그리고|근데|혹시|정도|기준|정보|분석|비교|계산|표|대해|대한|중에서|중에|중|둘|어느|쪽|제일|가장|진짜|정말|너무|조금|많이|그냥|인분|그릇|한|것들|것|거|걸|건|게|때|데|로|으로|에서|에|의|은|는|이|가|을|를|도|만|랑|이랑|와|과|하고|요|예요|이에요|인데|인가|일까|까|야|이야|지|죠|네|음|아|응|vs|관련|위주|더|덜|또|안|살"
)
_TAIL = r"(?=$|[\s?.!,~]|은|는|이|가|을|를|의|랑|과|와|하고|도|로|으로|에|칼|열|한|두|세|반|\d|대신|말고|보다|vs|먹|중|몇|얼)"
_QTY = re.compile(
    r"\s*(?:을|를|은|는)?\s*(?P<n>\d{1,4}(?:\.\d)?|한|두|세|네|반)\s*(?P<u>g(?![a-z])|그램|인분|그릇|줄|공기|봉지|접시|개|모|마리|컵|조각|장|알|팩|캔|잔|큰\s*술|숟(?:가락|갈))",
    re.I,
)
_N = {"한": 1.0, "두": 2.0, "세": 3.0, "네": 4.0, "반": 0.5}
_PORTION = {"인분", "그릇", "줄", "공기", "봉지", "접시"}

# 빼 달라는 말 → 표에서 볼 칸의 값
_BAN = {
    "고기": ("고기", "돼지고기", "소고기", "닭고기", "오리", "햄"), "육류": ("고기", "돼지고기", "소고기", "닭고기", "오리", "햄"),
    "돼지": ("돼지고기", "햄"), "돼지고기": ("돼지고기", "햄"), "소고기": ("소고기",), "쇠고기": ("소고기",), "닭": ("닭고기",), "닭고기": ("닭고기",),
    "해산물": ("해물", "새우", "생선"), "해물": ("해물", "새우", "생선"), "생선": ("생선",), "새우": ("새우",), "갑각류": ("해물", "새우"), "조개": ("해물",), "오징어": ("해물",),
    "계란": ("달걀",), "달걀": ("달걀",), "우유": ("유제품",), "유제품": ("유제품",), "치즈": ("유제품",), "밀가루": ("밀",), "밀": ("밀",), "면": ("면",), "국수": ("면",), "라면": ("면",),
    "매운": ("매운",), "매운거": ("매운",), "국물": ("국물",), "콩": ("콩", "두부"), "두부": ("두부", "콩"), "튀김": ("튀김",), "빵": ("빵",), "버섯": ("버섯",), "찬": ("찬",), "차가운": ("찬",), "채소": ("채소",), "야채": ("채소",),
}  # fmt: skip


def items() -> dict[str, dict]:
    return food_report.get(TOPIC)["items"]


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def josa(word: str, a: str, b: str) -> str:
    """받침이 있으면 a, 없으면 b."""
    c = re.sub(r"[^가-힣]", "", word)[-1:]
    return word + (a if c and (ord(c) - 0xAC00) % 28 else b)


def foods(text: str) -> tuple[list[dict], str]:
    """(적힌 음식과 양, 그 말을 지운 나머지). 긴 이름부터 — '참치김밥'을 김밥으로 읽지 않는다. '신라면'의 라면은 읽지 않는다."""
    hits = []
    for name, v in items().items():
        for m in re.finditer(rf"(?<![가-힣])(?:{v['say']}){_TAIL}", text):
            hits.append((m.start(), m.end(), name))
    hits.sort(key=lambda h: (h[0] - h[1], h[0]))
    took: list[tuple[int, int, str]] = []
    for h in hits:
        if all(h[1] <= k[0] or h[0] >= k[1] for k in took):
            took.append(h)
    out, left = [], text
    for a, b, name in sorted(took, reverse=True):
        q = _QTY.match(text, b)
        said = _QTY.search(text[a:b])  # '밥 한 공기'는 이름 안에 양이 있다
        n, unit, end = 1.0, "", b
        if q:
            n = _N.get(q["n"]) or float(q["n"])
            unit, end = re.sub(r"\s", "", q["u"]).lower().replace("그램", "g"), q.end()
        elif said:
            n, unit = _N.get(said["n"]) or float(said["n"]), said["u"]
        out.append({"name": name, "n": n, "unit": unit})
        left = left[:a] + " " + left[end:]
    return out[::-1], left


def _rest(text: str, *patterns: re.Pattern) -> str:
    """아는 말을 덜어 낸 나머지 — 한글이 남으면 이 답이 맡을 말이 아니다."""
    for p in patterns:
        text = p.sub(" ", text)
    words = [w for w in re.split(r"[\s?.!,~ㅠㅜㅋㅎ…·/]+", text) if w]
    return " ".join(w for w in words if not re.fullmatch(rf"(?:{_FILL.pattern})+", w, re.I))


def slots(text: str) -> tuple[dict, str]:
    """끼니·목표·당기는 것·뺄 것과 그 말을 지운 나머지."""
    got: dict = {"meal": None, "cap": None, "want": [], "out": [], "sort": None, "rice": True}
    t = text
    if _NO_RICE.search(t):
        got["rice"], t = False, _NO_RICE.sub(" ", t)
    if _MILD.search(t):
        got["out"].append("매운")
        t = _MILD.sub(" ", t)
    if m := _CAP.search(t):
        got["cap"] = int(m["n"] or m["m"])
        t = t[: m.start()] + " " + t[m.end() :]
    t = _AND.sub(r"\1 빼고 ", t)  # '땅콩이랑 새우 빼고'
    for m in list(_OUT.finditer(t)):
        w, after = re.sub(r"(?:들어간|거|것|음식)$", "", m["w"]), t[m.end("w") : m.end("w") + 1]
        if (
            w and after and after in "이은을" and (ord(w[-1]) - 0xAC00) % 28 == 0
        ):  # '오이 빼고' — 받침이 없으면 '이'는 이름의 글자다
            w += after
        if w and not re.fullmatch(_FILL.pattern, w):
            got["out"].append(w)
            t = t.replace(m.group(), " ")
    for p, kind in ((_PROTEIN, "protein"), (_FULL, "full")):
        if p.search(t):
            got["sort"], t = kind, p.sub(" ", t)
    for k, p in _MEAL.items():
        if re.search(p, t):
            got["meal"], t = got["meal"] or k, re.sub(p, " ", t)
    for k in ("소고기", "돼지고기", "닭고기", *WANT):
        if k not in got["want"] and WANT[k].search(t):
            got["want"].append(k)
            t = WANT[k].sub(" ", t)
    return got, t


# '저칼로리 간식'은 상품 이름처럼 읽혀 열량을 살피지 않은 상품이 나왔다. 뜻이 같은 말로 바꿔, 열량을 살피는 간식 추천으로 보낸다
_SNACK = re.compile(
    r"^저\s*칼로리\s*간식\s*(?:거리)?\s*(?:좀|으로|을)?\s*(?:(?:추천|골라|알려|찾아|보여)\s*(?:좀\s*)?(?:해\s*)?(?:줘|주세요|줄래|부탁해)?(?:요)?"
    r"|(?:뭐|뭐가|어떤\s*(?:거|게))?\s*(?:있어|있나|있을까|좋아|좋을까|먹지|먹을까)(?:요)?)?\s*[?.!~]*$"
)


def read(text: str | None, was: dict | None = None) -> dict | None:
    """무엇을 묻나 — {'kind': 'amount'|'unknown'|'pick'|'care'|'day'|'criterion'|'say', …} 또는 None(맡지 않는 말).
    was: 바로 앞 차례가 이 답이었으면 그때의 조건."""
    t = _t(text)
    if not 2 <= len(t) <= MOST:
        return None
    if was and (m := _NTH.match(t)):
        n = int(m["n"]) if m["n"] else {"첫": 1, "두": 2, "세": 3}[m["w"]]
        shown = (was.get("shown") or [])[-3:]
        return {"kind": "say", "say": f"{shown[n - 1]} 레시피 알려줘"} if n <= len(shown) else None
    low, kcal = bool(_LOW.search(t)), bool(_KCAL.search(t))
    if not (low or kcal or was) or _NOT.search(t):
        return None
    if (low or kcal) and _STARVE.search(t):
        return {"kind": "care", "why": "starve"}
    if low and _KID.search(t):
        return {"kind": "care", "why": "kid"}
    if _CRIT.search(t):
        return {"kind": "criterion"}
    if _SNACK.search(t):
        return {"kind": "say", "say": "칼로리 낮은 간식 추천해줘"}
    if kcal and _DAY.search(t):
        if m := _CAP.search(t):
            return {"kind": "care", "why": "starve"} if int(m["n"] or m["m"]) < LEAST_DAY else {"kind": "day"}
        named, left = foods(t)
        return (
            None
            if named or _rest(left, _KCAL, _DAY, re.compile(r"권장|섭취량?|필요|적당|성인|여자|남자|여성|남성"))
            else {"kind": "day"}
        )
    named, left = foods(_NO_RICE.sub(" ", t))
    # '떡볶이 대신 칼로리 낮은 거'
    if named and (low or re.search(r"가벼|낮은|낮출", t) and (kcal or was)):
        base = next((f for f in named if re.search(rf"(?:{items()[f['name']]['say']})\s*{_THAN.pattern}", t)), None)
        if base:
            got, left = slots(_THAN.sub(" ", left))
            got["out"] = [w for w in got["out"] if w not in base["name"]]
            return None if _rest(left, _LOW, _KCAL, _LESS) else {"kind": "pick", **got, "than": base["name"]}
    if named and kcal and not re.search(r"저\s*칼로리|이하|미만", t):
        if not _rest(left, _KCAL, _COMPARE, _SUM):
            mode = "sum" if _SUM.search(left) else "compare" if len(named) > 1 and _COMPARE.search(left) else "list"
            return {"kind": "amount", "foods": named, "mode": mode}
        if not low:
            return None
    if (
        was
        and named
        and not low
        and not re.search(r"추천|레시피|사고|살래|골라", t)
        and not _OUT.search(t)
        and not _rest(left)
    ):  # '그럼 우동은?'
        return {"kind": "amount", "foods": named, "mode": "list"}
    if low or kcal and _CAP.search(t) or was:
        got, left = slots(t)
        if re.search(r"간식|디저트|후식|안주|술", left) or (named and not got["want"] and not got["out"]):
            return None
        less, more = bool(was and _LESS.search(left)), bool(was and _MORE.search(left))
        if _rest(left, *((_LESS, _MORE) if was else ()), _LOW, _KCAL):
            return None
        if was:
            fresh = (
                low and not less and re.search(r"추천|메뉴|음식", t) and got["meal"] and got["meal"] != was.get("meal")
            )
            if not (
                low
                or less
                or more
                or got["meal"]
                or got["cap"]
                or got["want"]
                or got["out"]
                or got["sort"]
                or not got["rice"]
            ):
                return None
            if not fresh:
                got = _merge(was, got)
            got.update(less=less, more=more)
        cap = got["cap"]
        if cap is not None and cap < (100 if got["meal"] == "야" else LEAST_MEAL):
            return {"kind": "care", "why": "starve"}
        return {"kind": "pick", **got}
    if re.fullmatch(rf"{_K}\s*계산\S*(?:\s*(?:줘|주세요|돼\S*|가능\S*))?[\s?.!]*", t, re.I):
        return {"kind": "which"}
    if kcal and not named:
        name = _rest(t, _KCAL)
        if re.fullmatch(r"[가-힣]{2,10}(?: [가-힣]{1,8})?", name) and not re.search(
            r"^[이그저]\s|레시피|계산|방법|줄이|낮추|표시", name
        ):
            return {"kind": "unknown", "name": re.sub(r"(?<=[가-힣]{2})(?:은|는|이|가|의)$", "", name)}
    return None


def _merge(was: dict, got: dict) -> dict:
    """앞 조건에 이번 말을 더한다. 당기는 것은 새로 말한 것으로 바꾸고, 뺄 것은 쌓는다."""
    out = list(dict.fromkeys([*(was.get("out") or []), *got["out"]]))
    want = [w for w in (got["want"] or was.get("want") or []) if w not in got["out"]]
    return {
        "meal": got["meal"] or was.get("meal"),
        "cap": got["cap"] or (None if got["meal"] and got["meal"] != was.get("meal") else was.get("cap")),
        "want": want,
        "out": [w for w in out if w not in got["want"]],
        "sort": got["sort"] or was.get("sort"),
        "rice": got["rice"] and was.get("rice", True),
        "than": was.get("than"),
    }


# ── 고르기 ────────────────────────────────────────────────────────────────────────────────────────────────────────


def banned(name: str, v: dict, words: list[str]) -> bool:
    have = {*v["traits"], *v["has"]}
    for w in words:
        if have & set(_BAN.get(w, ())) or len(w) > 1 and w in name:
            return True
    return False


def can_tell(word: str) -> bool:
    return word in _BAN or any(len(word) > 1 and word in n for n, v in items().items() if v["meals"])


def plate(v: dict, rice: bool, cap: int | None) -> tuple[int, int]:
    """(한 끼 열량, 더한 밥의 g). 국·찌개·반찬은 밥 한 공기, 목표를 넘으면 반 공기를 더한다."""
    if v["form"] not in ("국", "반") or not rice:
        return v["kcal"], 0
    bowl = items()[RICE]
    for g in (bowl["g"], bowl["g"] // 2):
        total = v["kcal"] + round(bowl["per100"] * g / 100)
        if cap is None or total <= cap or g < bowl["g"]:
            return total, g
    return v["kcal"], 0


def _protein(v: dict, rice_g: int) -> float:
    return v["protein100"] * v["g"] / 100 + items()[RICE]["protein100"] * rice_g / 100


def pick(got: dict, out: list[str] | None = None) -> dict:
    """{'rows': [{'name', 'total', 'rice', 'protein'}], 'cap', 'than_total', 'loose'}"""
    meal, night = got.get("meal"), got.get("meal") == "야"
    ban = [*(got.get("out") or []), *(out or [])]
    rice = got.get("rice", True) and not night and not banned(RICE, items()[RICE], [w for w in ban if w == "밥"])
    cap = got.get("cap") or (NIGHT_CAP if night else MEAL_CAP)
    than = items().get(got.get("than") or "")
    than_total = plate(than, rice, None)[0] if than and "kcal" in than else None
    if than_total and not got.get("cap"):
        cap = min(cap, int(than_total * 0.8)) if than_total > MEAL_FLOOR else than_total - 1
    if got.get("less") and got.get("last_low"):
        cap = got["last_low"] - 1
    floor = 0 if got.get("less") or night or cap <= MEAL_FLOOR + 50 else MEAL_FLOOR
    shown = got.get("shown") or []
    rows = []
    for name, v in items().items():
        if "kcal" not in v or not v["meals"] or "range100" in v or name == got.get("than") or banned(name, v, ban):
            continue
        if (meal or "") not in v["meals"] and meal or not meal and not {"점", "저"} & set(v["meals"]):
            continue
        if "밥" in ban and (v["form"] == "밥" or "밥" in v["traits"]):
            continue
        if not rice and not night and v["form"] in ("국", "반"):  # 밥 없이 국 한 그릇을 한 끼라고 권하지 않는다
            continue
        total, g = plate(v, rice, cap)
        if floor <= total <= cap:
            rows.append({"name": name, "total": total, "rice": g, "protein": _protein(v, g), "v": v})
    want = got.get("want") or []
    full = [r for r in rows if all(w in r["v"]["traits"] or w in r["v"]["has"] for w in want)]
    some = [r for r in rows if any(w in r["v"]["traits"] or w in r["v"]["has"] for w in want)]
    loose = bool(want) and not full
    rows = full if want and full else some if want else rows
    if (got.get("more") or got.get("less")) and shown:
        rows = [r for r in rows if r["name"] not in shown]
    kin = set(than["traits"]) if than else set()  # '떡볶이 대신'이면 매운 것처럼 닮은 것부터
    sort = got.get("sort")

    def key(r: dict) -> tuple:
        like = -len(kin & set(r["v"]["traits"]))
        if sort == "protein":
            return (like, -r["protein"] / max(r["total"], 1), r["total"])
        if sort == "full":
            return (like, -r["v"]["g"] - r["rice"], r["total"])
        bare = (
            80 if r["v"]["form"] == "단" and "채소" not in r["v"]["traits"] else 0
        )  # 밥도 채소도 없는 단품은 한 끼로 뒤에 둔다
        return (like, r["total"] - 2 * r["protein"] + bare, r["total"])

    rows.sort(key=key)
    best: list[dict] = []
    for strict in (True, False):  # 비슷한 것 셋을 늘어놓지 않는다
        for r in rows:
            if len(best) == 3:
                break
            if r in best or strict and any(_alike(r, b) for b in best):
                continue
            best.append(r)
    plain = not (want or sort or than or got.get("less") or got.get("more"))
    if plain and len(best) == 3 and not any(r["rice"] for r in best):  # 말한 것이 없으면 밥과 먹는 집밥도 하나 넣는다
        best[2] = next((r for r in rows if r["rice"]), best[2])
    if not sort:  # 고르는 순서는 그대로 두고, 보여 줄 때만 낮은 것부터 적는다
        best.sort(key=lambda r: r["total"])
    return {"rows": best, "cap": cap, "than_total": than_total, "loose": loose, "rice": rice}


_KIND = re.compile(r"(?:국밥|국수|덮밥|초밥|볶음|무침|샐러드|냉채|찌개|전골|국|탕|죽|찜|구이)$")


def _alike(a: dict, b: dict) -> bool:
    """꼴(국·찜 …)이나 재료, 특징이 같은가."""
    ka, kb = _KIND.search(a["name"]), _KIND.search(b["name"])
    if ka and kb and ka.group() == kb.group():
        return True
    return any(a["v"][k] and set(a["v"][k]) == set(b["v"][k]) for k in ("has", "traits"))


# ── 답 ────────────────────────────────────────────────────────────────────────────────────────────────────────────


def _serving(v: dict) -> str:
    """자료의 중량이면 '1인분', 우리가 한 그릇·한 공기로 셈한 것이면 그렇게 적는다."""
    word = {"국": "한 그릇", "밥": "한 공기"}.get(v["form"]) if v.get("bowl") else None
    return f"{word or '1인분'}({v['g']}g)"


def _portion(f: dict) -> tuple[int | None, str]:
    """(말한 양의 열량, 양을 적은 말). 재료는 g 을 말했을 때만 셈한다."""
    v, n, unit = items()[f["name"]], f["n"], f["unit"]
    if unit == "g":
        return round(v["per100"] * n / 100), f"{n:g}g"
    if "kcal" not in v:
        return None, ""
    if not unit and n == 1:
        return v["kcal"], _serving(v)
    if unit in _PORTION or not unit:
        g, word = round(v["g"] * n), {"그릇": "그릇", "줄": "줄", "공기": "공기"}.get(unit, "인분")
        return round(
            v["per100"] * v["g"] * n / 100
        ), f"{n:g}{word}({g}g)" if n != 0.5 else f"반 {word if word != '인분' else '인분'}({g}g)"
    return v["kcal"], _serving(v)


def amount_md(got: dict) -> tuple[str, list[str]]:
    fs, parts = got["foods"], []
    if len(fs) == 1:
        f = fs[0]
        name, v = f["name"], items()[f["name"]]
        kcal, size = _portion(f)
        if kcal is None:
            parts.append(
                f"**{josa(name, '은', '는')}** 100g에 **약 {v['per100']:g}kcal**예요. 1개나 1팩의 무게는 제각각이라, 드실 g을 알려 주시면 계산해 드릴게요."
            )
            return _rough(parts, [f]), [f"{name} 200g 칼로리", "칼로리 낮은 저녁 추천"]
        each = "" if size == "100g" else f" 100g으로는 {v['per100']:g}kcal예요."
        parts.append(f"**{josa(name, '은', '는')}** {size}에 **약 {kcal:,}kcal**예요.{each}")
        if v["form"] in ("국", "반"):
            bowl = items()[RICE]
            parts.append(
                f"밥 한 공기({bowl['g']}g, 약 {bowl['kcal']}kcal)를 같이 드시면 모두 **약 {kcal + bowl['kcal']:,}kcal**예요."
            )
        chips = (
            [f"{name}보다 칼로리 낮은 음식"]
            if v["form"] not in ("밥", "재", "간") and plate(v, True, None)[0] > 400
            else []
        )
        return _rough(parts, [f]), [
            *chips,
            *([f"{name} 레시피 알려줘"] if v["form"] not in ("재",) else []),
            "칼로리 낮은 저녁 추천",
        ][:3]
    rows = []
    for f in fs:
        kcal, size = _portion(f)
        v = items()[f["name"]]
        rows.append({"name": f["name"], "kcal": kcal, "size": size, "per100": v["per100"]})
    known = all(r["kcal"] is not None for r in rows)
    lines = [
        f"- **{r['name']}** "
        + (
            f"{r['size']} 약 {r['kcal']:,}kcal (100g당 {r['per100']:g}kcal)"
            if r["kcal"] is not None
            else f"100g당 {r['per100']:g}kcal"
        )
        for r in rows
    ]
    if got["mode"] == "sum":
        sum_ = sum(r["kcal"] or 0 for r in rows)
        parts.append(
            f"모두 더하면 **약 {sum_:,}kcal**예요."
            if known
            else "무게를 모르는 것이 있어서 더한 값은 말씀드리지 못해요. g을 알려 주시면 계산해 드릴게요."
        )
    elif len(rows) > 1:
        k = "kcal" if known else "per100"
        rank = sorted(rows, key=lambda r: r[k])
        unit = "1인분으로 보면" if known else "같은 100g으로 보면"
        if rank[0][k] == rank[-1][k]:
            parts.append(f"{unit} 칼로리가 같아요.")
        else:
            parts.append(
                f"{unit} **{rank[0]['name']}** 쪽이 가장 낮아요."
                if len(rank) > 2
                else f"{unit} **{rank[0]['name']}** 쪽이 더 낮아요."
            )
        other = min(rows, key=lambda r: r["per100"])
        if known and other is not rank[0] and other["per100"] < rank[0]["per100"]:
            parts.append(f"100g으로 견주면 {other['name']} 쪽이 낮지만 한 그릇에 담기는 양이 더 많아요.")
    parts.insert(1, "\n".join(lines))
    low = min(rows, key=lambda r: r["kcal"] if known else r["per100"])["name"]
    dish = "kcal" in items()[low]
    return _rough(parts, fs), [*([f"{low} 레시피 알려줘"] if dish else []), "칼로리 낮은 저녁 추천"]


def _rough(parts: list[str], fs: list[dict]) -> str:
    for f in fs:
        if r := items()[f["name"]].get("range100"):
            parts.append(
                f"{josa(f['name'], '은', '는')} 자료마다 차이가 커요. 100g당 {r[0]:g}~{r[1]:g}kcal까지 있으니 어림으로만 봐 주세요."
            )
    return "\n\n".join(parts)


def _asked(got: dict, out: list[str]) -> str:
    """맞춘 조건을 한 줄로."""
    bits = [WANT_NAME.get(w, w) for w in got.get("want") or []]
    bits += {"protein": ["단백질이 많은 것"], "full": ["양이 넉넉한 것"]}.get(got.get("sort") or "", [])
    bits += ["밥 없이"] if not got.get("rice", True) else []
    gone = [w for w in dict.fromkeys([*(got.get("out") or []), *out]) if can_tell(w) or w == "밥"]
    bits += ["맵지 않은 것" if w == "매운" else f"{w} 뺌" for w in gone]
    return ", ".join(bits)


def pick_md(got: dict, out: list[str] | None = None) -> tuple[str, list[str], list[dict]]:
    out = [w for w in out or [] if isinstance(w, str)]
    res = pick(got, out)
    rows, cap, meal = res["rows"], res["cap"], MEAL_NAME.get(got.get("meal") or "", "한 끼")
    if not rows:
        if got.get("less"):
            return (
                "앞에서 보여 드린 것보다 더 낮은 음식은 지금 조건에서 찾지 못했어요. 조건을 하나 풀면 다시 골라 드릴게요.",
                ["밥 없이 추천해줘", "국물 있는 걸로"],
                [],
            )
        if got.get("more"):
            return (
                "지금 조건에 맞는 음식은 앞에서 보여 드린 것이 전부예요. 조건을 바꾸면 다시 골라 드릴게요.",
                ["국물 있는 걸로", "고기로", "시원한 걸로"],
                [],
            )
        return (
            f"{cap:,}kcal 이하에서 말씀하신 조건에 모두 맞는 음식을 찾지 못했어요. 목표를 조금 올리거나 조건을 하나 풀어 주시면 다시 골라 드릴게요.",
            ["500칼로리 이하로", "칼로리 낮은 저녁 추천"],
            [],
        )
    with_rice = any(r["rice"] for r in rows)
    parts = []
    if than := got.get("than"):
        parts.append(
            f"{'밥까지 더한 ' if items()[than]['form'] in ('국', '반') and res['rice'] else ''}**{than}**{josa(than, '은', '는')[len(than) :]} 약 {res['than_total']:,}kcal예요. 그보다 낮은 음식으로 골랐어요."
        )
    elif got.get("less"):
        parts.append(
            "앞에서 보여 드린 것보다 낮은 음식으로 골랐어요."
            + (" 국과 반찬은 밥까지 더한 값이에요." if with_rice else "")
        )
    else:
        head = "한 끼" if meal == "한 끼" else josa(meal, "은", "는")
        parts.append(
            f"{head} **{cap:,}kcal 이하**인 음식으로 골랐어요."
            + (" 국과 반찬은 밥까지 더한 값이에요." if with_rice else "")
        )
    if asked := _asked(got, out):
        parts.append(
            f"맞춘 조건: {asked}" + (". 모두 맞는 것은 없어서 일부만 맞는 음식이에요." if res["loose"] else "")
        )
    lines = []
    for i, r in enumerate(rows, 1):
        v = r["v"]
        bowl = {items()[RICE]["g"]: "밥 한 공기", items()[RICE]["g"] // 2: "밥 반 공기"}.get(r["rice"])
        name = f"**{r['name']}**" + (f" + {bowl}" if bowl else "")
        tail = f" ({r['name']} {v['kcal']} + 밥 {r['total'] - v['kcal']})" if bowl else f" ({v['g']}g)"
        lines.append(f"{i}. {name}: **약 {r['total']}kcal**{tail}, 단백질 약 {r['protein']:.0f}g")
    parts.append("\n".join(lines))
    blind = [w for w in got.get("out") or [] if not can_tell(w) and w != "밥"]
    if blind:
        parts.append(
            f"{', '.join(blind)}{'은' if josa(blind[-1], '1', '2').endswith('1') else '는'} 음식 이름만으로 들었는지 알 수 없어요. 만들 때 빼 주세요."
        )
    if [w for w in [*(got.get("out") or []), *out] if w not in (*blind, "매운", "국물", "면", "밥", "찬", "튀김")]:
        parts.append("같은 음식도 집마다 재료가 달라요. 못 드시는 재료는 만들거나 살 때 한 번 더 확인해 주세요.")
    if got.get("diet"):
        parts.append("살이 빠지는지는 하루 전체 식사와 활동에 달려 있어서, 저는 한 끼의 칼로리만 견줘 드려요.")
    first = rows[0]["name"]
    if got.get("want") or got.get("out") or got.get("sort") or got.get("more") or got.get("less"):
        chips = [f"{first} 레시피 알려줘", "다른 거 보여줘", "더 낮은 건?"]
    else:
        parts.append(
            "국물, 고기, 면 가운데 당기는 것이 있거나 못 드시는 것이 있으면 말씀해 주세요. 거기에 맞춰 다시 골라 드릴게요."
        )
        chips = [f"{first} 레시피 알려줘", "국물 있는 걸로", "단백질 많은 걸로", "안 매운 걸로"]
    return "\n\n".join(parts), chips, rows


CARE = {
    "starve": "그만큼 적게 드시는 것은 몸에 무리가 될 수 있어서, 거기에 맞춘 음식은 골라 드리지 않을게요.\n\n"
    "줄이는 양은 의사나 영양사와 정하시는 편이 안전해요. 먹는 일이 자꾸 걱정되거나 힘드시면 혼자 견디지 말고 가까운 병원이나 믿는 분께 꼭 이야기해 주세요.\n\n"
    "끼니를 거르지 않고 가볍게 드실 음식은 언제든 같이 골라 드릴게요.",
    "kid": "자라는 아이와 청소년은 칼로리를 줄이면 성장에 필요한 영양이 모자랄 수 있어서, 칼로리 낮은 순서로 골라 드리지 않을게요.\n\n"
    "체중이 걱정되시면 소아청소년과에서 먼저 확인해 보세요. 아이와 같이 먹을 집밥 메뉴는 바로 골라 드릴 수 있어요.",
}
CARE_CHIPS = {"starve": ["칼로리 낮은 저녁 추천", "속 편한 아침 메뉴 추천"], "kid": ["아이랑 먹을 저녁 메뉴 추천해줘"]}
CRITERION = (
    "포장 식품에 '저칼로리(저열량)'라고 적으려면 **100g당 40kcal 미만**이거나 **음료 100mL당 20kcal 미만**이어야 해요.\n\n"
    "집밥과 요리에는 이런 기준이 없어요. 그래서 저는 밥까지 더한 한 끼의 칼로리로 견줘서 골라 드려요."
)
DAY = (
    "하루에 필요한 칼로리는 나이, 성별, 키와 몸무게, 활동량에 따라 달라서 제가 숫자로 정해 드리지 않을게요. 정확한 양은 병원이나 보건소의 영양 상담에서 확인하실 수 있어요.\n\n"
    "한 끼 목표를 정해 두셨으면 알려 주세요. 거기에 맞는 음식을 골라 드릴게요."
)


def answer(got: dict, out: list[str] | None = None) -> dict:
    """{'md', 'chips', 'source', 'memo'} — memo 는 이어지는 말에 쓸 조건 (없으면 None)."""
    kind = got["kind"]
    if kind == "care":
        return {"md": CARE[got["why"]], "chips": CARE_CHIPS[got["why"]], "source": None, "memo": None}
    if kind == "criterion":
        return {
            "md": CRITERION,
            "chips": ["칼로리 낮은 저녁 추천"],
            "source": "출처: 식품안전나라 영양표시 안내",
            "memo": None,
        }
    if kind == "day":
        return {"md": DAY, "chips": ["500칼로리 이하 점심", "칼로리 낮은 저녁 추천"], "source": None, "memo": {}}
    if kind == "which":
        md = "어떤 음식인지 알려 주세요. '김밥 한 줄이랑 라면', '닭가슴살 200g'처럼 음식과 양을 적어 주시면 더해 드릴게요."
        return {
            "md": md,
            "chips": ["김밥 한 줄이랑 라면 합치면 몇 칼로리?", "닭가슴살 200g 칼로리"],
            "source": None,
            "memo": {},
        }
    if kind == "unknown":
        name = got["name"]
        md = (
            f"**{josa(name, '은', '는')}** 제가 가진 식약처 음식 자료에 없어서 숫자로 말씀드리지 않을게요.\n\n"
            "포장 제품이면 봉지나 상자의 영양성분표에 적힌 값이 가장 정확해요. 비슷한 음식 이름을 알려 주시면 그 값으로 견줘 드릴게요."
        )
        return {"md": md, "chips": [f"{name} 찾아줘", "칼로리 낮은 저녁 추천"], "source": None, "memo": {}}
    if kind == "amount":
        md, chips = amount_md(got)
        return {"md": md, "chips": chips, "source": SOURCE, "memo": {}}
    md, chips, rows = pick_md(got, out)
    keep = {k: got.get(k) for k in ("meal", "cap", "want", "out", "sort", "rice", "than")}
    shown = [*(got.get("shown") or []), *(r["name"] for r in rows)][-12:]
    low = min((r["total"] for r in rows), default=got.get("last_low"))
    return {
        "md": md,
        "chips": chips,
        "source": SOURCE if rows else None,
        "memo": {**keep, "shown": shown, "last_low": low},
    }


def dish_line(title: str | None) -> str | None:
    """레시피 카드의 음식과 이름이 꼭 같은 자료의 1인분 열량 한 줄."""
    v = items().get(_t(title))
    if not v or "kcal" not in v:
        return None
    return f"식약처 자료에서 {_t(title)} {_serving(v)}은 약 {v['kcal']:,}kcal예요."
