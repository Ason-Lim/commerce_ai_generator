"""견주거나 보여 준 메뉴를 기억하고 이어 간다 (2026-12-22, 고난도 세 묶음 측정에서 가장 많이 놓친 것).

무엇이 잘못됐나: '스테이크랑 파스타 비교'나 '크리스마스 음식'에 잘 답하고도 그 답을 기억하지 못했다.
'팬 하나만 있어'에 식품 이름을 되묻고, '그 메뉴로 살 수 있는 상품'을 '메뉴로'로 찾았다.

설계
- state['menu'] 한 곳에 후보(names) · 고른 것(pick) · 인원 · 도구 · 중요하게 보는 것 · 집에 있는/없는 재료 · 안 쓸 것 · 살 때 조건을 쌓는다.
- read(): 이번 말의 사실(facts)과 하려는 일(act)을 함께 읽는다. 다른 음식을 새로 찾는 말이면 받지 않는다.
- 고를 때는 손님이 말한 조건으로만 고르고, 고르지 않은 쪽의 까닭도 적는다. 인기·광고 순위로 고르지 않는다.

원칙: 굽는 시간을 정해 말하지 않는다 · 두께·팬 크기처럼 모르는 것은 확인할 것으로 적는다 · 색으로 안전을 말하지 않는다 ·
알레르기는 저장하지 않는다 · 재료가 있다고 메뉴를 정하지 않는다 · 말한 사실과 내가 가정한 것을 나눈다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import broad_follow, kind_compare, occasion, people_say

# prep·wash: 할 일과 씻을 것의 많고 적음(0~3) — 순서를 정할 때만 쓰고 숫자로 말하지 않는다
#   one: 팬 하나로 할 때의 차례 · check: 하기 전에 확인할 것 · fire/cold: 불 쓰는/안 쓰는 곁들임
OPT: dict[str, dict] = {
    "스테이크": {
        "say": r"스테이크|고기\s*(?:를|을)?\s*(?:굽|구|쪽)|소고기", "need": "고기", "tools": ["팬"], "prep": 1, "wash": 1,
        "do": "고기 겉면 물기를 닦고 간해서 구우면 돼요", "clean": "팬과 접시, 집게를 씻고 튄 기름을 닦아요",
        "one": ["고기 겉면의 물기를 닦고 소금으로 간하기", "팬을 달군 뒤 기름을 두르고 고기 굽기", "고기를 접시에 옮겨 잠시 두기", "같은 팬에 곁들임 채소 굽기"],
        "pan": "고기와 곁들임을 같은 팬에 차례로 구우면 돼서 팬 하나로 끝낼 수 있어요",
        "check": ["고기 두께", "냉장인지 냉동인지", "고기가 팬에 한 번에 들어가는지"],
        "fire": ["구운 채소", "구운 감자"], "cold": ["샐러드", "방울토마토"],
        "part": "소고기 스테이크", "kit": "스테이크 밀키트", "ok": r"스테이크|부채살|등심|안심|채끝|살치|갈비살",
        "no": r"함박|햄버그|시즈닝|소스(?!\s*(?:포함|증정))|접시|나이프|칼|기계|팬(?!프라이)|참치|연어|두부|버섯\s*스테이크",
    },
    "파스타": {
        "say": r"파스타|스파게티", "need": "면", "tools": ["냄비"], "prep": 2, "wash": 2,
        "do": "면을 삶고 소스를 준비해 버무려요", "clean": "보통은 냄비와 팬, 체를 씻어요",
        "one": ["팬에 물을 끓여 면 삶기", "면 삶은 물을 조금 남기고 따라 내기", "같은 팬에 소스를 넣고 버무리기"],
        "pan": "팬에서 면까지 삶아야 해서 물과 면이 들어갈 만큼 깊은 팬이어야 해요",
        "check": ["팬이 면과 물을 담을 만큼 깊은지", "면이 팬에 들어가는 길이인지", "소스가 따로 있는지"],
        "fire": ["마늘빵"], "cold": ["샐러드", "피클"],
        "part": "파스타 소스", "kit": "파스타 밀키트", "ok": r"파스타|스파게티|펜네|링귀네|푸실리", "no": r"접시|냄비|기계|그릇",
    },
    "치킨": {
        "say": r"치킨|통닭", "need": "치킨", "tools": [], "prep": 0, "wash": 0,
        "do": "사 온 것은 바로 차리고, 냉동 제품은 데우기만 하면 돼요", "clean": "사 온 것은 접시 정도, 데우면 팬이나 에어프라이어 바스켓을 씻어요",
        "one": ["냉동 제품이면 포장에 적힌 방법대로 팬에 데우기", "접시에 옮겨 담기"],
        "pan": "사 온 것은 조리 도구가 없어도 되고, 냉동 제품은 팬에 데울 수 있는지 포장에서 확인해야 해요",
        "check": ["몇 마리(봉지)가 필요한지", "냉동 제품이면 포장에 적힌 조리 도구"],
        "fire": ["감자튀김"], "cold": ["양배추 샐러드", "피클"],
        "part": "순살치킨", "kit": "순살치킨", "ok": r"치킨|통닭|닭강정", "no": r"파우더|가루|소스|양념\s*만|무\s*\d|튀김기",
    },
    "밀푀유나베": {
        "say": r"밀푀유|나베|전골", "need": "고기와 배추", "tools": ["냄비"], "prep": 1, "wash": 1,
        "do": "배추와 고기를 겹쳐 담아 끓여요. 밀키트면 손질이 줄어요", "clean": "냄비와 그릇을 씻어요",
        "one": [], "pan": "국물이 있어 냄비나 깊은 팬이 필요해요", "check": ["냄비 크기", "국물 양념이 들어 있는지"],
        "fire": ["칼국수 사리"], "cold": ["겉절이"],
        "part": "밀푀유나베 밀키트", "kit": "밀푀유나베 밀키트", "ok": r"밀푀유|나베|전골", "no": r"냄비|그릇",
    },
}  # fmt: skip
SAME = {"소고기 스테이크": "스테이크", "순살치킨": "치킨"}
_HOW = {"사기": (0, 0), "간편": (1, 1), "둘다": (1, 1), "직접": (2, 2)}


def canon(name: str) -> str:
    return SAME.get(name, name)


def opt(name: str) -> dict:
    """메뉴 한 가지의 준비·정리 — 표에 없으면 occasion·kind_compare 의 흔한 모습으로 채운다."""
    if name in OPT:
        return OPT[name]
    f, k = occasion.FOODS.get(name), kind_compare.KINDS.get(name)
    prep, wash = _HOW[f[1]] if f else (1, 1)
    return {
        "say": re.escape(name), "need": name, "tools": list(f[2]) if f else [], "prep": prep, "wash": wash,
        "do": (k or {}).get("prep") or (f[4] if f else "제품에 적힌 방법대로 준비해요"),
        "clean": (k or {}).get("left") or "쓴 그릇과 도구를 씻어요", "one": [], "pan": "", "check": ["제품에 적힌 조리법"],
        "fire": [], "cold": ["샐러드"], "part": kind_compare.SEARCH.get(name, name), "kit": f"{name} 밀키트",
        "ok": re.escape(name.split()[-1]), "no": r"그릇|접시|냄비|상자|박스\s*\d|토퍼|틀|몰드|장식|소품|모형|용기|포장지",
    }  # fmt: skip


def _dessert(name: str) -> bool:
    f = occasion.FOODS.get(name)
    return bool(f and "sweet" in f[3])


def begin(old: dict | None, names: list[str], src: str, text: str = "", occ: dict | None = None) -> dict:
    """후보를 새로 둔다 — 앞에서 말한 인원·도구 같은 사정은 이어 간다."""
    keep = {k: v for k, v in (old or {}).items() if k not in ("pick", "why", "shown", "names", "shop", "item")}
    m = dict(keep, names=list(dict.fromkeys(canon(n) for n in names)), src=src)
    if occ:
        m = _from_occ(m, occ)
    return merge(m, facts(text, m)) if text else m


# occasion 이 모르는 사실 — 이것을 말하면 고르기 전이라도 여기서 받는다
OWN = {"mood", "no_make", "tastes", "rest_unknown", "not_by_have", "not_bought", "one_pan", "first", "max_min",
       "side_cold", "small_af", "fire_simple", "no_buy", "no_use", "weight", "no_double", "no_time"}  # fmt: skip


def occ_first(got: dict, m: dict, last: str) -> bool:
    """고르기 전의 조건 말은 상황 이야기(occasion)가 먼저 본다 — 메뉴를 다시 맞추고 기한·재료·역할까지 알기 때문."""
    f = dict(got["facts"])
    if [x for x in f.get("no_use") or [] if x != "와인"] == []:  # '와인은 안 써'는 occasion 도 안다
        f.pop("no_use", None)
    return (
        got["acts"] == ["facts"] and last.startswith(("occ_", "kinds_")) and not m.get("pick") and not (f.keys() & OWN)
    )


def to_occ(occ: dict | None, m: dict) -> dict | None:
    """상황 이야기의 기억도 함께 고친다 — 인원·도구가 두 곳에서 다르지 않게."""
    if not occ or m.get("src") != "occ":
        return None
    o = dict(occ, **{k: m[k] for k in ("people", "tools", "no_tools", "sides", "mains") if m.get(k)})
    return dict(o, shown=[n for n in occ.get("shown") or [] if canon(n) in m["names"]] or occ.get("shown"))


def _from_occ(m: dict, o: dict) -> dict:
    m = dict(m)
    for k in ("people", "tools", "no_tools", "avoid", "sides", "mains"):
        if o.get(k):
            m[k] = o[k]
    return m


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────
_STUFF = (
    r"부채살|채끝|살치살|갈비살|등심|안심|스테이크용\s*고기|소고기|돼지고기|고기|닭고기|파스타\s*면|스파게티\s*면|면|버터|식용유|올리브유|기름|소금|후추|간장|"
    r"파스타\s*소스|토마토\s*소스|크림\s*소스|소스|생크림|우유|치즈|마늘|양파|버섯|감자|아스파라거스|채소|샐러드|와인|맛술|밥|김치|계란|달걀|파슬리|빵"
)
_AMT = r"(?:\d+(?:\.\d+)?\s*(?:kg|g|그램|킬로|개|팩|장|봉지?|인분)|(?:한|두|세|네|다섯)\s*(?:조각|덩이|팩|장|개|봉지?|쪽|줌))"
_NOT_HAVE = re.compile(r"[^.!?]*있다고\s*(?:치지|하지|생각하지|보지|가정하지)\s*(?:는\s*)?(?:마|말)[^.!?]*")
_BY_HAVE = re.compile(
    r"[^.!?]*있다는\s*(?:이유|것|거|걸)\S{0,3}\s*[^.!?]*(?:확정|결정|정하|고르)[^.!?]*(?:마|말)[^.!?]*"
)
_PAN1 = re.compile(
    r"원\s*팬(?!\s*파스타면\s*된다)|(?:프라이|후라이)?팬\s*(?:딱\s*)?(?:하나|한\s*개|1\s*개)(?!\s*(?:랑|이랑|하고|와|더))"
)
_FEW = re.compile(
    r"설거지\S{0,3}\s*(?:(?:거리\S{0,2}\s*)?(?:적|줄|덜|최소|귀찮|싫|많|지옥|부담)|(?:하기\s*)?싫)|씻을\s*(?:것|거|게)\S{0,2}\s*(?:적|없|줄)"
)
_EASY = re.compile(
    r"(?:준비|손질|조리|요리)\S{0,3}\s*(?:부담\S{0,2}\s*)?(?:쉬|적|덜|간단|편|줄)|(?:쉬운|간단한|편한|손\s*덜\s*가는)\s*(?:쪽|거|걸|것|메뉴)|부담\S{0,2}\s*적"
)
_MAXH = re.compile(
    r"(?P<n>\d{1,3}|한|두|반)\s*(?P<u>시간|분)\s*(?:씩|이나|넘게|이상)?\s*(?:\S+\s*){0,2}?(?:싫|안\s*(?:돼|되)|못|말고|힘들|곤란)"
)
_PERSON_TAIL = re.compile(r"(?:취향|입맛)\S*\s*.{0,8}(?:마|말)")


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


def _stuff(t: str) -> tuple[dict, list[str], list[str], list[str]]:
    """(있는 것 {이름: 양}, 없는 것, 새로 안 살 것, 안 쓸 것) — 절마다 따로 읽는다."""
    have, lack, no_buy, no_use = {}, [], [], []
    for cl in re.split(r"[.,!?]|(?<=[가-힣])(?:고|는데|은데|지만)\s", t):
        names = re.findall(rf"(?<![가-힣])({_STUFF})(?=\S{{0,3}}(?:\s|$))", cl)
        if not names:
            continue
        if re.search(
            r"사야\s*(?:만\s*)?.{0,10}(?:안|싫|말)|(?:새로|따로|더)\s*(?:는\s*)?(?:안\s*사|사기\s*싫|사지)|사기\s*싫",
            cl,
        ):
            no_buy += names
        elif re.search(r"안\s*(?:쓸|써|쓰|넣|마실)|(?:쓰|넣)지\s*(?:마|않|말)|못\s*(?:써|쓰)", cl):
            no_use += names
        elif re.search(r"없|떨어졌|다\s*썼", cl):
            lack += names
        elif re.search(r"있(?!는\s*구성|는\s*상품|게)|남았|사\s*뒀|샀(?!\S*\s*\?)", cl) and not re.search(
            r"안\s*샀|살\s*수\s*있|수\s*있", cl
        ):
            amt = " ".join(re.findall(_AMT, cl))
            have.update({n: amt if i == 0 else "" for i, n in enumerate(names)})
    return have, lack, no_buy, no_use


def facts(text: str | None, m: dict | None = None) -> dict:
    """이번 말에서 읽은 것만."""
    from app.services.chat import meal_talk

    raw, m = _t(text), m or {}
    out: dict = {}
    if _BY_HAVE.search(raw):
        out["not_by_have"] = True
    if x := _NOT_HAVE.search(raw):
        out["not_bought"] = re.findall(rf"(?<![가-힣])({_STUFF})(?=이나|나|이|가|랑|도|\s)", x[0])
    if re.search(r"(?:아직|둘\s*다)\s*.{0,12}(?:안\s*샀|사지\s*않았)", raw):
        out.setdefault("not_bought", [])
    t = _t(_BY_HAVE.sub(" ", _NOT_HAVE.sub(" ", raw)))
    f = meal_talk.facts(t, {"people": m.get("people")})
    if f.get("people"):
        out["people"], out["people_how"] = f["people"], f.get("people_how")
    elif f.get("people_how") == "unknown_base":
        out["people_how"] = "unknown_base"
    fire_simple = re.search(r"불\s*쓰는\s*(?:것|거|일|건|게)\S{0,2}\s*.{0,10}(?:간단|적|줄|짧|최소|덜)", t)
    side_cold = re.search(r"(?:하나|한\s*가지)\S{0,2}\s*(?:는|은)?\s*불\S{0,2}\s*(?:안|없이|쓰지)", t)
    for k in ("tools", "no_tools"):
        if got := [x for x in f.get(k) or [] if x != "불" or not (fire_simple or side_cold)]:
            out[k] = got
    if fire_simple:
        out["fire_simple"] = True
    if re.search(r"(?:에프|에어\s*프라이어)\S{0,3}\s*(?:가\s*)?작", t):
        out["small_af"] = True
        out["tools"] = list(dict.fromkeys([*(x for x in out.get("tools") or []), "에어프라이어"]))
        out["no_tools"] = [x for x in out.get("no_tools") or [] if x != "에어프라이어"]
    if (
        (p := _PAN1.search(t))
        and not re.search(r"냄비\S{0,2}\s*(?:하나|한\s*개|있)", t)
        and not re.search(r"원\s*팬\S*\s*(?:아니|말고|안)", t)
    ):
        out["one_pan"] = p[0]
        out["tools"] = list(dict.fromkeys(["팬", *(out.get("tools") or [])]))
    if _FEW.search(t):
        out["first"] = "wash"
    elif _EASY.search(t):
        out["first"] = "prep"
    if re.search(r"삶\S*\s*.{0,14}(?:따로|또)\s*.{0,10}(?:싫|귀찮|지옥|안\s*할)", t):
        out["no_double"] = True
    if x := _MAXH.search(t):
        n = {"한": 1, "두": 2, "반": 0.5}.get(x["n"]) or int(x["n"])
        out["max_min"] = int(n * (60 if x["u"] == "시간" else 1))
    have, lack, no_buy, no_use = _stuff(t)
    if (
        re.search(r"(?:총|합쳐|전부|고기\S{0,2})\s*.{0,6}\d", t)
        and not have
        or re.search(r"g\s*(?:쯤|정도|으로)", t)
        and not have
    ):
        if x := re.search(r"(?P<n>\d+(?:\.\d+)?)\s*(?P<u>kg|킬로|g|그램)", t, re.I):
            out["weight"] = int(float(x["n"]) * (1000 if x["u"].lower() in ("kg", "킬로") else 1))
    for k, v in (("have", have), ("lack", lack), ("no_buy", no_buy), ("no_use", no_use)):
        if v:
            out[k] = v
    if some := people_say.some(t):
        out["tastes"] = some
    if _PERSON_TAIL.search(t):
        out["rest_unknown"] = True
    if re.search(r"알레르기|알러지|알레지", t) and not re.search(r"알레르기\S{0,2}\s*(?:는\s*)?아니", t):
        out["allergy"] = True
    of = occasion.facts(re.sub(r"[^.,!?]*(?:알레르기|알러지|알레지)[^.,!?]*?있\S*", " ", t))
    if of.get("avoid"):
        out["avoid"] = of["avoid"]
    if x := re.search(r"(?<![가-힣])(?P<w>새우|게|오징어|조개|해물|해산물|땅콩|견과류?|우유|치즈|버섯|양파|마늘|돼지고기|닭고기)\S{0,2}\s*(?:들어간|든|들어\s*있는)?\s*(?:거|건|것|걸|음식|메뉴)?\S{0,2}\s*(?:싹\s*|다\s*|전부\s*)?(?:빼|제외|말고)", t):  # fmt: skip
        out["no_ingr"] = [x["w"]]
    if x := re.search(r"곁들임\S{0,2}\s*(?P<n>하나|한|두|둘|세|셋|\d)", t):
        out["sides"] = {"하나": 1, "한": 1, "두": 2, "둘": 2, "세": 3, "셋": 3}.get(x["n"]) or int(x["n"])
    if side_cold:
        out["side_cold"] = 1
    if of.get("mains"):
        out["mains"] = of["mains"]
    if x := re.search(
        r"(?P<w>[가-힣]{2,8}?)(?:를|을|은|는)?\s*(?:\S+\s+)?(?:추가하|넣|더하|끼우)(?:진|지|지는)\s*(?:마|말)", t
    ):
        if hits := [
            n for n in (*OPT, *occasion.FOODS) if n in x["w"]
        ]:  # '확정 후보에 넣지 마'의 '확정'은 메뉴가 아니다
            out["no_add"] = hits[:1]
    if x := re.search(r"(?P<w>[가-힣]{2,8})\s*(?:느낌|분위기)\S{0,2}\s*.{0,6}(?:좋|마음)", t):
        out["mood"] = x["w"]
    if x := re.search(r"(?P<w>[가-힣]{1,8}\s*[가-힣]{1,6})자는\s*(?:뜻|말|얘기|이야기|소리)\S{0,2}\s*아니", t):
        out["no_make"] = re.sub(r"^(?:집에서|직접)\s*", "", x["w"])
    if re.search(r"냉장(?!고)", t) and not re.search(r"냉장\S{0,2}\s*(?:말고|아니|싫)", t):
        out["fresh"] = True
    if re.search(r"생고기|양념\s*(?:육|된|고기)\S{0,3}\s*.{0,16}(?:마|말|빼|제외|싫)|양념\s*안\s*(?:된|한)", t):
        out["raw"] = True
    if re.search(r"(?:대용량|업소용|업소)\S{0,3}\s*.{0,8}(?:빼|말고|제외|싫|안)", t):
        out["no_big"] = True
    if re.search(r"시간\S{0,2}\s*.{0,10}(?:말하지|단정하지|장담하지|정하지|잘라\s*말)\S*\s*(?:마|말)?", t):
        out["no_time"] = True
    if re.search(r"두께\S{0,3}\s*.{0,6}(?:모르|몰라)", t):
        out["unsure"] = ["고기 두께"]
    if money := meal_talk._money(meal_talk._t(t)):
        out["money"] = money
    if re.search(r"(?:예산|금액)\S{0,2}\s*(?:그대로|유지)", t):
        out["same_money"] = True
    if re.search(r"(?:양|고기)\S{0,3}\s*(?:\S+\s*){0,2}?(?:자동으로\s*)?늘리(?:진|지)\s*(?:마|말)", t):
        out["same_weight"] = True
    return out


def merge(m: dict, got: dict) -> dict:
    """나중에 한 말이 이긴다. 있다와 없다는 서로 지운다."""
    m = dict(m)
    for k in ("people", "one_pan", "first", "no_double", "max_min", "weight", "allergy_said", "sides", "side_cold", "mains", "mood",
              "no_make", "fresh", "raw", "no_big", "no_time", "money", "fire_simple", "small_af", "not_by_have"):  # fmt: skip
        if got.get(k):
            m[k] = got[k]
    for a, b in (("tools", "no_tools"), ("no_tools", "tools")):
        if got.get(a):
            m[a] = list(dict.fromkeys([*(m.get(a) or []), *got[a]]))
            m[b] = [x for x in m.get(b) or [] if x not in got[a]]
    if "냄비" in (got.get("tools") or []):
        m.pop("one_pan", None)
    if got.get("have"):
        m["have"] = {**(m.get("have") or {}), **got["have"]}
        m["lack"] = [x for x in m.get("lack") or [] if x not in got["have"]]
        m.pop("not_bought", None)
    if "not_bought" in got:
        m["not_bought"] = got["not_bought"] or ["주재료"]
    for k in ("lack", "no_buy", "no_use", "avoid", "no_ingr", "no_add", "unsure"):
        if got.get(k):
            m[k] = list(dict.fromkeys([*(m.get(k) or []), *got[k]]))
    for x in got.get("lack") or []:
        (m.get("have") or {}).pop(x, None)
    if got.get("tastes"):
        m["tastes"] = [*(m.get("tastes") or []), *(x for x in got["tastes"] if x not in (m.get("tastes") or []))]
    if got.get("people_how") == "more":
        m["newcomer"] = True
    return m


_SUMMARY = re.compile(
    r"(?:확정|정한|고른|사실|확인|가정|말한)\S*\s*.{0,40}(?:나눠|나누|구분|갈라|따로)|^(?:그럼\s*|이제\s*|다\s*|좀\s*)*정리\S{0,2}\s*(?:해|줘|좀)\S*\s*(?:줘|주세요)?[.!]?$|한\s*문장\S*\s*.{0,8}(?:정리|요약)|(?:최종|지금까지)\S*\s*(?:조건|계획|내용)?\S*\s*.{0,10}(?:정리|요약)"
)
_FACTS = re.compile(r"(?:사실|말한)\S*\s*.{0,30}(?:가정|추정|짐작)")
_PACKS = re.compile(r"(?:두|2|여러)\s*팩.{0,24}(?:한|큰|1)\s*팩|(?:한|큰|1)\s*팩.{0,24}(?:두|2|여러)\s*팩")
_CHECK = re.compile(r"확인\S{0,3}\s*(?:안|못)\s*(?:된|한|되|돼)\S*\s*.{0,16}(?:짚|알려|적어|표시|뭐|말해|보여)")
_SHOP = re.compile(
    r"(?:상품|제품|밀키트|재료|장보기|살\s*(?:거|것|수\s*있는\s*\S+))\S{0,3}\s*.{0,14}(?:보여|찾|비교|추천|골라|알려)|살\s*수\s*있는\s*(?:구성|세트|걸로|것)|(?:상품|제품)\S{0,2}\s*(?:으로|로)\s*(?:보여|이어)|이제\s*(?:살|사)"
)
_ORDER = re.compile(r"(?:실행|조리|요리|하는|할)?\s*순서(?:로|대로|를|만|부터|$|\s*.{0,6}(?:알려|짜|정리|적어))")
_STEPS = re.compile(r"(?:뭘|무엇을|뭐를|어떻게)\s*(?:해야|하는지|하면)")
_COMPARE = re.compile(r"비교(?!한|했|하던|하고\s*있던)|견줘|견주(?!던)")
_FEWER = re.compile(
    r"(?P<n>[2-4]|두|둘|세|셋)\s*(?:가지|개)\S{0,3}\s*(?:메뉴\S{0,3}\s*)?(?:만\s*)?(?:로만\s*|만\s*)?(?:추려|줄여|골라|남겨|정해)"
)
_PICK = re.compile(
    r"(?:하나|한\s*가지)\S{0,2}\s*(?:만\s*|딱\s*)?(?:골라|정해|추천|찍어|정하|고르)|(?:더\s*)?(?:나은|쉬운|적은|편한|간단한|맞는|가능한)\s*(?:쪽|거|걸|것|메뉴)\S{0,3}\s*.{0,8}(?:추천|골라|정해|고를|할래|갈래)"
)
_CHOOSE = re.compile(
    r"(?:(?:으|\s)?로|걸로|거로)\s*(?:그냥\s*)?(?:할게|할래|하자|갈게|갈래|가자|볼게|정할게|정했|결정|살래|살게|하고\s*싶)|(?:골랐|정했)(?:어|다)"
)
_LESS = re.compile(r"왜\s*.{0,16}(?:덜|안)\s*(?:추천|골|권)|다른\s*(?:하나|쪽|거|것)\S{0,2}\s*.{0,6}왜")
_OTHER1 = re.compile(r"(?:덜\s*추천한|다른|나머지|안\s*고른|반대)\s*(?:쪽|거|것|하나|메뉴)|그걸로|그거로")
_AWAY = re.compile(
    r"레시피|만드는\s*(?:법|방법)|왜\s*(?:뜨|인기)|뉴스|환불|배송\s*(?:조회|언제)|주문\s*(?:취소|조회)|안녕|고마워|그만|처음부터|새\s*대화"
)
_NTH = {"첫": 0, "1": 0, "두": 1, "2": 1, "세": 2, "3": 2}
_BACKREF = re.compile(r"(?:그|이|고른|정한|아까\s*(?:고른|정한|비교한)?|비교한|비교하던)\s*(?:다른\s*)?메뉴")


_TAKE = re.compile(
    r"(?:(?P<c>[①②③])\s*번?|(?P<d>[1-3])\s*번(?:째)?|(?P<n>첫|두|세)\s*번째)\S{0,2}\s*(?:상품|제품|거|걸|것)?\S{0,2}\s*(?:살래|살게|할래|할게|사고\s*싶|고를게|정할게|갈게|가자)"
)


def live(state: dict, text: str = "") -> bool:
    m = (state or {}).get("menu") or {}
    if not m.get("names"):
        return False
    stages = [str((x or {}).get("stage") or "") for x in (state.get("turns") or [])[-4:]]
    ok = [s.startswith(("menu_", "kinds_", "occ_", "list_menu")) for s in stages]
    return bool(ok and (ok[-1] or any(ok) and _BACKREF.search(text or "")))


def named(t: str, m: dict) -> list[str]:
    """이번 말에 나온 메뉴 — 후보에 있던 것과 표에 있는 것. 말한 순서대로."""
    hits = []
    for n in dict.fromkeys([*(m.get("names") or []), *OPT]):
        if x := re.search(opt(n)["say"], t):
            hits.append((x.start(), n))
    return [n for _i, n in sorted(hits)]


def _new_food(t: str, m: dict) -> bool:
    """메뉴·재료와 상관없는 음식을 새로 찾는 말인가 — '딸기 추천해줘'."""
    from app.services.chat import search_gate

    t = re.sub(r"(?<![가-힣])(?:갈게|할게|볼게|살게|정할게)", " ", t)  # 끝의 '게'를 식품으로 읽는다

    rest = re.sub("|".join(opt(n)["say"] for n in [*(m.get("names") or []), *OPT]), " ", t)
    rest = re.sub(_STUFF + r"|밀키트|재료|상품|제품|곁들임|메인|\S*팩|구성|팬|냄비|한\s*끼|쪽|단품", " ", rest)
    got = search_gate.new_food(_t(rest), None)
    return bool(got and search_gate.known_food(got))


def _positive(t: str) -> str:
    """하지 말라는 절을 뗀 글 — '파스타를 메인으로 추가하진 마'의 파스타를 고른 것으로 읽지 않는다."""
    return " ".join(
        s
        for s in re.split(r"(?<=[.!?])\s+|,\s*", t)
        if not re.search(r"(?:지|진|지는)\s*(?:마|말)|싫|빼고|자는\s*뜻", s)
    )


def read(text: str | None, m: dict) -> dict | None:
    """{'acts': [...], 'facts': {...}, 'names': [...], 'pick': 이름|None, 'n': 개수} — 받지 않는 말이면 None."""
    t = _t(text)
    if not t or len(t) > 160 or _AWAY.search(t) or _new_food(t, m):
        return None
    got, acts, pos = facts(t, m), [], _positive(t)
    names, shop = named(pos, m), m.get("shop") or {}
    out: dict = {"facts": got, "names": names, "text": t}
    if _SUMMARY.search(t):
        kind = "one" if re.search(r"한\s*문장|한\s*줄", t) else "facts" if _FACTS.search(t) else "state"
        return dict(out, acts=["summary"], kind=kind)
    if (cards := shop.get("cards")) and "메뉴" not in t and (x := _TAKE.search(t)):
        i = "①②③".index(x["c"]) if x["c"] else _NTH[x["n"] or x["d"]]
        if i < len(cards):
            return dict(out, acts=["take_item"], item=i)
    if shop.get("cards") and _PACKS.search(t):
        return dict(out, acts=["packs"])
    if shop.get("cards") and (_CHECK.search(t) or re.search(r"확인\s*(?:할|필요한)\s*(?:것|거|점)", t)):
        return dict(out, acts=["check"])
    if _LESS.search(t) and not (
        _PICK.search(t) and not m.get("pick")
    ):  # '하나 골라 줘. 왜 다른 쪽을 안 골랐는지도' — 먼저 고른다
        out["take"] = bool(_CHOOSE.search(t) or re.search(r"살래|살게", t))
        return dict(out, acts=["less_item" if len(shop.get("cards") or []) > 1 else "less_menu"])
    if x := _FEWER.search(t):
        out["n"] = {"두": 2, "둘": 2, "세": 3, "셋": 3}.get(x["n"]) or int(x["n"])
    if x := re.search(r"(?P<n>첫|두|세|[1-3])\s*(?:번째|번)\s*(?:메뉴|거|걸|것|로|으로)", t):
        i = _NTH[x["n"]]
        if i < len(m["names"]) and (not shop.get("cards") or "메뉴" in t):
            out["pick"] = m["names"][i]
    if not out.get("pick") and _CHOOSE.search(pos):
        if len(names) == 1:
            out["pick"] = names[0]
        elif _OTHER1.search(t) and m.get("pick") and len(m["names"]) == 2:
            out["pick"] = next(n for n in m["names"] if n != m["pick"])
    if out.get("pick"):
        acts.append("choose")
    if set(got) == {"money"} and not acts and not _SHOP.search(t) and not broad_follow._only_budget(t):
        return None  # '팥죽 만 원 이하로' — 금액에 다른 음식 이름이 붙은 말
    wants_shop = bool(_SHOP.search(t)) and not re.search(
        r"아직\s*(?:살|상품|사)|살\s*건\s*아니|상품은?\s*(?:아직|말고)", t
    )
    if _STEPS.search(t) and not wants_shop:
        acts.append("steps")
    elif _COMPARE.search(t) and not wants_shop:
        if len(kind_compare.names_in(t)) >= 2 and set(map(canon, kind_compare.names_in(t))) != set(m["names"]):
            return None  # 다른 두 종류를 견주는 말은 종류 비교가 받는다
        acts.append("compare")
    elif not acts and out.get("n") and not wants_shop:
        acts.append("narrow")
    elif not acts and not wants_shop and _PICK.search(t):
        acts.append("pick")
    elif not wants_shop and _ORDER.search(t) and (m.get("pick") or out.get("pick")):
        acts.append("order")
    if wants_shop or shop.get("cards") and any(got.get(k) for k in ("fresh", "raw", "no_big", "weight", "money")):
        if x := re.search(r"(?P<n>[1-5]|한|하나|두|세)\s*개\S{0,2}\s*(?:만|까지|상품|골라)", t):
            out["n"] = {"한": 1, "하나": 1, "두": 2, "세": 3}.get(x["n"]) or int(x["n"])
        out["kit"] = bool(re.search(r"밀키트|재료까지|같이\s*살|구성|세트", t))
        acts.append("shop")
    if got.get("no_time") and "shop" not in acts:
        acts.append("no_time")
    if not acts:
        if not set(got) - {"people_how"}:
            return None
        acts.append("facts")
    return dict(out, acts=acts)


# ── 견주고 고르기 ────────────────────────────────────────────────────────────────────────────────────────────────
def burden(name: str, m: dict) -> float:
    """손님이 말한 조건으로 본 부담 — 작을수록 낫다. 재료가 있다는 것은 넣지 않는다."""
    o = opt(name)
    s = {"wash": o["wash"] * 2 + o["prep"] * 0.5, "prep": o["prep"] * 2 + o["wash"] * 0.5}.get(
        m.get("first") or "", o["prep"] + o["wash"]
    )
    no = set(m.get("no_tools") or [])
    if m.get("one_pan"):
        no |= {"냄비"}
    if "불" in no:
        no |= {"팬", "냄비"}
    if o["tools"] and all(x in no for x in o["tools"]):
        s += 3 if o["one"] else 20
    if m.get("no_double") and name == "파스타":
        s += 2
    return s + (30 if _dessert(name) else 0) + (50 if name in (m.get("no_add") or []) else 0)


def ranked(m: dict) -> list[str]:
    return sorted(m["names"], key=lambda n: burden(n, m))


def fit(name: str, m: dict) -> str:
    """지금 조건에서 이 메뉴가 어떤가 — 한 문장."""
    o = opt(name)
    if m.get("one_pan") and o["pan"]:
        return o["pan"]
    miss = [x for x in o["tools"] if x in (m.get("no_tools") or [])]
    if miss and len(miss) == len(o["tools"]):
        return f"{'·'.join(miss)}{'이' if _bat(miss[-1]) else '가'} 필요해서 지금 도구로는 어려워요"
    s = o["clean"] if m.get("first") == "wash" else o["do"]
    if s.endswith(("요", "요)")):
        return s
    if s.endswith("하기"):
        return s[:-2] + "하면 돼요"
    return s + (" 과정이 있어요" if s.endswith("기") else "이에요" if _bat(s) else "예요")


def _bat(w: str) -> bool:
    c = w[-1:]
    return bool(c and "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28)


def _eul(w: str) -> str:
    return "을" if _bat(w) else "를"


def _ro(w: str) -> str:
    c = w[-1:]
    return "로" if not _bat(w) or (ord(c) - 0xAC00) % 28 == 8 else "으로"


_AVOID = occasion._AVOID


def lines(m: dict) -> list[str]:
    """손님이 말한 것만."""
    out = []
    if m.get("people"):
        out.append(f"{m['people']}명")
    if m.get("one_pan"):
        out.append("팬 하나로 끝내기")
    elif m.get("tools"):
        out.append("쓸 도구: " + "·".join(m["tools"]))
    if m.get("small_af"):
        out.append("에어프라이어가 작아 통닭처럼 큰 것은 어려움")
    if m.get("no_tools"):
        out.append("없는 도구: " + "·".join(m["no_tools"]))
    if m.get("first"):
        out.append({"wash": "설거지 적은 것 먼저", "prep": "준비 쉬운 것 먼저"}[m["first"]])
    if m.get("fire_simple"):
        out.append("불 쓰는 일은 간단하게")
    if m.get("max_min"):
        n = m["max_min"]
        out.append(f"{f'{n // 60}시간' if n % 60 == 0 else f'{n}분'}씩 걸리는 것은 싫음")
    if m.get("mains"):
        out.append(f"메인 {m['mains']}가지")
    if m.get("sides"):
        out.append(f"곁들임 {m['sides']}가지까지" + (" (하나는 불 없이)" if m.get("side_cold") else ""))
    if m.get("have"):
        out.append("있는 재료: " + ", ".join(f"{k} {v}".strip() for k, v in m["have"].items()))
    if m.get("lack"):
        out.append("없는 재료: " + "·".join(m["lack"]))
    if m.get("not_bought"):
        out.append("주재료는 아직 안 삼")
    if m.get("no_buy"):
        out.append("새로 안 살 것: " + "·".join(m["no_buy"]))
    if m.get("no_use"):
        out.append("안 쓸 것: " + "·".join(m["no_use"]))
    drop = [_AVOID[a] for a in m.get("avoid") or []] + [
        x
        for x in m.get("no_ingr") or []
        if not (x in ("새우", "해물", "해산물") and "seafood" in (m.get("avoid") or []))
    ]
    if drop:
        out.append("빼기: " + "·".join(drop))
    if m.get("no_add"):
        out.append(f"{'·'.join(m['no_add'])}{'은' if _bat(m['no_add'][-1]) else '는'} 메인으로 더하지 않기")
    if m.get("mood"):
        out.append(f"{m['mood']} 느낌")
    if m.get("no_make"):
        out.append(f"직접 {m['no_make']}기는 빼기")
    out += [f"{x['n']}명은 {x['say']}" for x in m.get("tastes") or []]
    if m.get("weight"):
        out.append(f"고기 총 {m['weight']:,}g쯤")
    if m.get("money"):
        out.append(f"예산 {m['money']}")
    if m.get("fresh"):
        out.append("냉장")
    if m.get("raw"):
        out.append("양념하지 않은 생고기")
    if m.get("no_big"):
        out.append("업소용 대용량 빼기")
    return out


def _kept(m: dict, before: list[str]) -> str:
    """바뀐 조건을 먼저 — 조건이 많으면 앞서 말한 것은 몇 개인지만 (답마다 길게 되풀이하지 않게)."""
    got = lines(m)
    new = [x for x in got if x not in before]
    if not new:
        return ""
    if len(got) <= 5:
        return f"기억한 조건: {' · '.join(got)}"
    old = len(got) - len(new)
    return f"새로 기억한 조건: {' · '.join(new)}" + (f" (앞서 말씀하신 {old}가지도 그대로예요)" if old else "")


def _join(names: list[str]) -> str:
    """'치킨과 스테이크'."""
    if len(names) < 2:
        return f"**{names[0]}**"
    return f"**{names[0]}**{'과' if _bat(names[0]) else '와'} " + ", ".join(f"**{n}**" for n in names[1:])


def _rows(m: dict, names: list[str], what: str) -> str:
    want = [k for k, rx in (("준비", r"준비|쉬|간단|조리"), ("설거지", r"설거지|정리|씻")) if re.search(rx, what)] or [
        "준비",
        "설거지",
    ]
    out = []
    for n in names:
        o = opt(n)
        out.append(f"\n**{n}**" + "".join(f"\n- {w}: {o['do'] if w == '준비' else o['clean']}" for w in want))
        if (m.get("one_pan") or m.get("no_tools")) and fit(n, m) not in (o["do"], o["clean"]):
            out[-1] += f"\n- 지금 도구로: {fit(n, m)}"
    return "\n".join(out)


def _why_not(m: dict, pick: str) -> str:
    rest = [n for n in ranked(m) if n != pick and not _dessert(n)][:2]
    if not rest:
        return ""
    return "\n\n**고르지 않은 쪽**\n" + "\n".join(f"- {n}: {fit(n, m)}" for n in rest)


def picked_md(m: dict, pick: str, auto: bool) -> str:
    """고른 메뉴와 까닭. auto 면 제가 고른 것이라 바꿀 수 있다고 말한다."""
    head = f"말씀하신 조건이라면 **{pick}** 쪽을 권해 드려요." if auto else f"네, **{pick}**{_ro(pick)} 정해 둘게요."
    md = f"{head} {fit(pick, m)}."
    if auto:
        md += _why_not(m, pick)
        if have := [k for k in m.get("have") or {} if re.search(OPT["스테이크"]["ok"] + "|고기", k)]:
            md += f"\n\n{'·'.join(have)}{'이' if _bat(have[-1]) else '가'} 있다는 것은 고른 까닭에 넣지 않았어요."
    if set(m.get("no_buy") or []) | set(m.get("lack") or []) & {"버터"} and pick == "스테이크":
        md += (
            "\n\n버터 없이 "
            + ("집에 있는 식용유로" if "식용유" in (m.get("have") or {}) else "식용유 같은 기름으로")
            + " 구울 수 있어서 버터를 새로 사지 않아도 돼요."
        )
    if m.get("max_min"):
        md += "\n\n걸리는 시간은 재료의 두께와 양에 따라 달라 확정하지 못해요. 오래 끓이거나 조리는 메뉴는 고르지 않았어요."
    return md


def order_md(m: dict, pick: str) -> str:
    """고른 메뉴 하나의 차례 — 시간은 적지 않는다."""
    o = opt(pick)
    steps = list(o["one"]) or [o["do"], "접시에 옮겨 담기"]
    if m.get("sides") and pick == "스테이크" and m.get("side_cold"):
        steps.insert(0, f"불을 안 쓰는 곁들임({o['cold'][0]}) 먼저 그릇에 담아 두기")
    if "식용유" in (m.get("have") or {}):
        steps = [s.replace("기름을 두르고", "식용유를 두르고") for s in steps]
    md = f"**{pick}**만 차례로 적었어요." + (" 팬 하나로 할 때의 순서예요." if m.get("one_pan") else "") + "\n"
    md += "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    md += f"\n\n**먼저 확인할 것**: {' · '.join(o['check'])}. 이것에 따라 걸리는 시간이 달라서 몇 분이라고 말씀드리지 않을게요."
    if rest := [n for n in m["names"] if n != pick]:
        md += f"\n\n비교하던 {'·'.join(f'**{n}**' for n in rest)}{_eul(rest[-1])} 지우지 않고 남겨 뒀어요."
    return md


def steps_md(m: dict, names: list[str]) -> str:
    pan = "팬 하나로 " if m.get("one_pan") else ""
    md = f"{pan}실제로 하실 일을 나란히 적었어요.\n"
    for n in names:
        o = opt(n)
        md += f"\n**{n}**\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(o["one"] or [o["do"]], 1))
        md += f"\n- 확인할 것: {' · '.join(o['check'])}\n"
    if m.get("one_pan") and "파스타" in names:
        md += "\n이름이 '원팬'이어도 팬이 얕으면 면을 삶기 어려워요. **팬 깊이**를 알려 주시면 파스타가 되는지부터 볼게요."
    return md.rstrip()


def sides_md(m: dict, pick: str) -> str:
    o, n = opt(pick), m.get("sides") or 1
    cold = [f"{x} (불 없이)" for x in o["cold"][: 1 if m.get("side_cold") else 0]]
    rows = [*cold, *(f"{x} (팬이나 불 사용)" for x in o["fire"]), *(f"{x} (불 없이)" for x in o["cold"][len(cold) :])][
        :n
    ]
    return f"**{pick}**에 곁들일 것은 이렇게 {len(rows)}가지면 돼요. 흔한 짝이라 바꾸셔도 괜찮아요.\n" + "\n".join(
        f"- {x}" for x in rows
    )


def changed_md(got: dict, m: dict) -> str:
    """이번 말에서 바뀐 것을 짧게."""
    out = []
    if got.get("mood") or got.get("no_make"):
        s = f"**{got['mood']} 느낌**이 좋으신 것만 기억할게요." if got.get("mood") else ""
        if got.get("no_make"):
            s += f" 집에서 {got['no_make']}는 계획은 넣지 않을게요."
        if re.search(r"치킨|통닭", got.get("mood") or ""):
            s += " 그 느낌은 **사 오거나 데우는 치킨**으로도 낼 수 있어요. 직접 할지는 아직 정하지 않은 것으로 둘게요."
        out.append(s.strip())
    for x in got.get("tastes") or []:
        rest = (m.get("people") or 0) - x["n"]
        s = f"**{x['n']}명**의 취향으로만 적어 둘게요: {x['say']}."
        s += (
            f" 나머지 {rest}명의 취향은 듣지 못했으니 **미정**으로 둘게요."
            if rest > 0
            else " 다른 분의 취향은 미정으로 둘게요."
        )
        if re.search(r"붉은|핏|레어|덜\s*익", x["say"]):
            s += " 그분 것은 따로 더 익히면 돼요. 속 색만 보고 안전하게 익었다고 말씀드리지는 않을게요."
        out.append(s)
    if got.get("people_how") == "more":
        s = f"이제 **{m['people']}명**으로 볼게요."
        s += f" 예산은 {m['money']} 그대로예요." if m.get("money") else " 예산은 바꾸지 않았어요."
        if w := m.get("weight"):
            s += f" 고기도 총 {w:,}g 그대로 두면 한 사람에 {w // m['people']:,}g쯤이에요. 넉넉한지는 드시는 양에 따라 달라요."
        elif got.get("same_weight"):
            s += " 고기 양도 늘리지 않을게요. 한 사람 몫이 줄어드는 것만 알아 두세요."
        out.append(s + " 새로 오시는 분의 취향은 아직 몰라요.")
    elif got.get("people_how") == "unknown_base":
        out.append("한 분이 더 오시는군요. 원래 **몇 분**이었는지 알려 주시면 더해서 볼게요.")
    if got.get("not_by_have"):
        out.append("네, 재료가 있다는 이유로 메뉴를 정하지 않을게요. **아직 정하지 않은 것**으로 둘게요.")
    if "not_bought" in got:
        out.append(
            "네, 고기나 면은 **아직 없는 것**으로 볼게요. 양념이 있는지는 말씀하지 않으셔서 모르는 것으로 둘게요."
        )
    if got.get("have") or got.get("lack"):
        bits = [f"있음: {', '.join(f'{k} {v}'.strip() for k, v in got['have'].items())}"] if got.get("have") else []
        bits += [f"없음: {'·'.join(got['lack'])}"] if got.get("lack") else []
        s = f"집에 있는 것을 적어 뒀어요. {' / '.join(bits)}."
        if any(re.search(r"조각|덩이", v) and "g" in v for v in (got.get("have") or {}).values()):
            s += " 조각마다 몇 g인지는 모르는 것으로 둘게요."
        if got.get("have") and not m.get("pick"):
            s += " 있다고 해서 그 메뉴로 정한 것은 아니에요."
        out.append(s)
    if got.get("no_buy") or got.get("no_use"):
        bits = (
            [f"{'·'.join(got['no_buy'])}{_eul(got['no_buy'][-1])} 새로 사야 하는 방법은 빼고"]
            if got.get("no_buy")
            else []
        )
        bits += (
            [f"{'·'.join(got['no_use'])}{'은' if _bat(got['no_use'][-1]) else '는'} 쓰지 않는 것으로"]
            if got.get("no_use")
            else []
        )
        out.append("네, " + ", ".join(bits) + " 볼게요.")
    if got.get("allergy"):
        out.append(
            "알레르기는 건강 정보라 저장하지 않아요. 메뉴 이름만으로 안전하다고 말씀드리지 못하니, 드시기 전에 **원재료와 알레르기 표시**를 꼭 확인해 주세요."
        )
    return "\n\n".join(out)


def answer(got: dict, m: dict) -> tuple[str, list[str], dict]:
    """(답, 이어 할 말, 고친 menu). 상품을 찾는 일은 service 가 맡는다."""
    acts, f = got["acts"], got["facts"]
    before = lines(m)
    m = merge(m, f)
    said = changed_md(f, m)
    parts, chips = [said] if said else [], []
    names = got["names"] if len(got["names"]) >= 2 else m["names"]
    if "narrow" in acts:
        main = [n for n in ranked(m) if not _dessert(n)][: got["n"]]
        m["names"], m["pick"] = main, None
        parts.append(
            f"**{len(main)}가지**로 추렸어요.\n"
            + "\n".join(f"{i}. **{n}**: {fit(n, m)}" for i, n in enumerate(main, 1))
        )
        if len(main) < got["n"]:
            parts.append("조건을 지키는 것이 더 없어 억지로 채우지 않았어요.")
        chips = [f"{n}{_ro(n)} 할게" for n in main]
    if "compare" in acts:
        m["names"] = list(dict.fromkeys([*names, *(m["names"] if len(names) < 2 else [])]))[:3]
        parts.append(f"{_join(m['names'])}{_eul(m['names'][-1])} 비교했어요.\n" + _rows(m, m["names"], got["text"]))
        best = ranked(m)[0]
        tail = f"지금 말씀하신 조건만 보면 **{best}** 쪽이 부담이 적어요."
        if (m.get("people") or 0) > 1:
            tail += f" 값은 {m['people']}명에게 필요한 양과 배송비를 더해야 해서, 상품을 찾기 전에는 비교하지 않을게요."
        parts.append(tail)
        chips = [f"{n}{_ro(n)} 할게" for n in m["names"]]
    if "steps" in acts:
        parts.append(steps_md(m, names))
        chips = ["그 기준으로 하나 골라 줘"]
    if "pick" in acts:
        m["pick"], m["auto"] = ranked(m)[0], True
        parts.append(picked_md(m, m["pick"], True))
        chips = ["그 메뉴로 살 수 있는 상품 보여줘", "실행 순서로 알려줘"]
    if "choose" in acts:
        m["pick"], m["auto"] = got["pick"], False
        if got["pick"] not in m["names"]:
            m["names"] = [*m["names"], got["pick"]]
        if "shop" not in acts:
            parts.append(picked_md(m, got["pick"], False))
            chips = ["그 메뉴로 살 수 있는 상품 보여줘", "실행 순서로 알려줘"]
    if "less_menu" in acts:
        pick = m.get("pick") or ranked(m)[0]
        parts.append(f"**{pick}** 쪽을 먼저 권한 까닭은 이래요. {fit(pick, m)}." + _why_not(m, pick))
        if got.get("take") and (other := next((n for n in m["names"] if n != pick), None)):
            m["pick"], m["auto"] = other, False
            parts.append(f"그래도 마음에 드시는 쪽이 좋아요. **{other}**{_ro(other)} 바꿔 둘게요.")
    if "order" in acts:
        parts.append(order_md(m, m.get("pick") or got["pick"]))
        chips = ["그 메뉴로 살 수 있는 상품 보여줘"]
    if "no_time" in acts and "order" not in acts:
        pick = m.get("pick") or ranked(m)[0]
        parts.append(f"네, 굽거나 끓이는 시간을 몇 분이라고 정해 말씀드리지 않을게요. **{pick}**에서 먼저 확인할 것은 이거예요.\n"
                     + "\n".join(f"- {x}" for x in opt(pick)["check"]))  # fmt: skip
    if "summary" in acts:
        parts.append(summary_md(m, got["kind"]))
    if "facts" in acts:
        if f.get("sides") and (pick := m.get("pick")):
            parts.append(sides_md(m, pick))
        elif (
            not m.get("pick")
            and len(m["names"]) >= 2
            and {"one_pan", "tools", "no_tools", "first", "no_double", "max_min", "small_af", "fire_simple"} & set(f)
        ):
            rest = [n for n in ranked(m) if not _dessert(n)][:3]
            parts.append(
                "비교하던 메뉴를 그 조건으로 다시 봤어요.\n" + "\n".join(f"- **{n}**: {fit(n, m)}" for n in rest)
            )
            chips = ["그 기준으로 하나 골라 줘"]
        elif m.get("pick") and {"no_buy", "no_use", "lack", "one_pan", "no_tools"} & set(f):
            parts.append(picked_md(m, m["pick"], False).replace("정해 둘게요", "그대로 둘게요"))
    if "summary" not in acts and (kept := _kept(m, before)):
        parts.append(kept)
    return "\n\n".join(p for p in parts if p), chips, m


def size(title: str, n: int) -> str:
    """상품명에 적힌 인분 그대로 — '3~4인분'을 4인분이라고 줄여 말하지 않는다."""
    x = re.search(r"(\d+)\s*[~\-]\s*(\d+)\s*인분?", title)
    return f"{x[1]}~{x[2]}인분" if x else f"{n}인분"


def unknowns(m: dict) -> list[str]:
    """아직 모르는 것 — 고른 메뉴와 사정에 맞춰."""
    pick = m.get("pick")
    out = [x for x in opt(pick)["check"] if not (m.get("fresh") and "냉장인지" in x)] if pick else []
    if any(re.search(r"조각|덩이", v) and "g" in v for v in (m.get("have") or {}).values()):
        out.append("조각마다의 무게")
    n = sum(x["n"] for x in m.get("tastes") or [])
    if m.get("tastes") and (m.get("people") or 0) > n:
        out.append(f"나머지 {m['people'] - n}명의 취향")
    if m.get("people") and m.get("weight"):
        out.append(f"고기 {m['weight']:,}g이 {m['people']}명에게 넉넉한지")
    if m.get("money"):
        out.append("곁들임까지 더한 값과 배송비가 예산 안인지" if m.get("sides") else "배송비를 더한 값이 예산 안인지")
    if not m.get("people"):
        out.append("몇 분이 드시는지")
    return list(dict.fromkeys(out))


def summary_md(m: dict, kind: str) -> str:
    pick, cond = m.get("pick"), lines(m)
    item = m.get("item")
    if kind == "one":
        what = (
            f"**{item}**{_eul(item)} 사고 싶으신 상품으로 두고"
            if item
            else f"메뉴는 **{pick}**{_ro(pick)} 두고"
            if pick
            else f"{_join(m['names'][:2])} 가운데에서 고르는 중이고"
        )
        return f"{what}, {', '.join(f'**{c}**' for c in cond) or '따로 정한 조건은 없는'} 조건으로 보고 있어요."
    if kind == "facts":
        md = "**말씀하신 사실**\n" + ("\n".join(f"- {c}" for c in cond) or "- 아직 없어요")
        guess = []
        if pick:
            guess.append(
                f"메뉴는 {pick}{_ro(pick)} 봤어요"
                + (" (제가 조건을 보고 고른 것이라 바꾸셔도 돼요)" if m.get("auto") else " (직접 고르신 것)")
            )
        if m.get("one_pan"):
            guess.append("그 팬을 불 위에서 쓸 수 있다고 봤어요")
        guess.append("소금 같은 기본 양념은 있는지 여쭤보지 않았어요")
        return (
            md
            + "\n\n**제가 가정한 것**\n"
            + "\n".join(f"- {g}" for g in guess)
            + "\n\n**아직 모르는 것**\n"
            + "\n".join(f"- {u}" for u in unknowns(m))
        )
    md = "**확정한 메뉴**\n- " + (f"{pick}" if pick else f"아직 없어요 (보던 후보: {'·'.join(m['names'])})")
    md += "\n\n**살 상품**\n- "
    md += (
        f"{item} (고르기만 하셨고 산 것은 아니에요)"
        if item
        else "아직 고르지 않으셨어요"
        + (f". 보여 드린 후보는 {len(m['shop']['cards'])}개예요" if (m.get("shop") or {}).get("cards") else "")
    )
    if cond:
        md += "\n\n**지킬 조건**\n" + "\n".join(f"- {c}" for c in cond)
    return md + "\n\n**아직 확인하지 못한 것**\n" + "\n".join(f"- {u}" for u in unknowns(m))
