"""'떡은 일단 빼고'·'캡슐이랑 피부용은 제외'·'2kg 업소용은 빼' — 빼 달라는 말을 끝까지 지킨다 (2026-12-22 측정).

측정에서 '2kg 업소용은 빼'에 업소용 2kg 을 1번으로 골랐고, '과일은 냉장 공간 부담이라 제외'에 과일을 검색했고,
'견과류 알러지 있어서 아몬드·피스타치오 들어간 건 다 빼고'에 아몬드 제품이 남았다.

- 뺄 말은 이 대화에 남기고(buy_conds.out · out_g), 판매처 결과를 받는 한 곳에서 거른다 — 어느 길로 찾아도 같다.
- 알레르기와 함께 말한 재료는 적어 두지 않는다. 그 차례에만 거르고 '성분 표시 확인'만 남긴다.
- 상품명으로만 거른다. 원재료에 들었는지는 판매처에서 확인하도록 알린다. AI 호출 없음.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

from app.services.commerce import made_out, wheat_free

# 이번 차례에 거를 말과 무게. hit 는 실제로 뺀 상품 이름 (고객 알림용)
NOW: ContextVar[dict | None] = ContextVar("out_say_now", default=None)

_FLOUR = re.compile(r"(?<!글루텐프리 )(?:밀가루|통밀|호밀|우리밀)")
_ALLERGY = re.compile(r"알레르기|알러지|알레지")
_VERB = re.compile(r"제외|빼(?:고|줘|주|자|면|달|(?=\s|[.!,]|$))|치워|걸러|거르")
_KG = re.compile(
    r"(?P<n>\d+(?:\.\d+)?)\s*(?:kg|킬로)\s*(?:짜리|이상|넘는)?\s*(?:업소용|대용량|벌크)?\S{0,3}\s*(?:다\s*)?(?:빼|제외)",
    re.I,
)
_FREE = re.compile(r"(?P<w>[가-힣]{1,8}?)\s*(?:제외|빼\s*달라는\s*(?:거|건|것))\S{0,2}\s*(?:풀|취소|없던)")
# '새우는 다시 넣어도 돼' (2026-12-24)
_PUT_BACK = re.compile(r"(?P<w>[가-힣]{1,8}?)(?:은|는|도|를|을)?\s*(?:이제\s*)?다시\s*(?:넣어\s*(?:줘|주|도)|포함)")
_NOT_IT = re.compile(
    r"(?P<w>[가-힣]{1,8}?)\s*(?:자체보다|(?:전체|전부|종류)\s*(?:가\s*)?말고)\S*\s*(?P<y>[가-힣]{2,8}?)(?:이|가)?\s*(?:잔뜩|많|범벅|너무)\S*\s*.{0,8}?싫"
)
_OKAY = re.compile(
    r"(?P<w>[가-힣]{1,8}?)\s*(?:토핑\s*)?(?:같이\s*)?(?:들어\s*있는|들어간|든)\s*(?:거|것|건)도\s*(?:괜찮|좋|상관없)"
)
_TAKE_BACK = re.compile(
    r"(?P<w>[가-힣]{1,8}?)\s*(?P<top>토핑)?\s*(?:허용한|괜찮다고\s*한|된다고\s*한)\s*(?:것|거|건)\S{0,2}\s*(?:만\s*)?(?:취소|빼|없던)"
)
# 식품 이름은 아니지만 상품명에서 가릴 수 있는 말
_FORMS = {
    "떡",
    "엿",
    "캡슐",
    "피부용",
    "마사지용",
    "업소용",
    "대용량",
    "벌크",
    "콩고물",
    "생지",
    "즉석밥",
    "토핑",
    "선물세트",
    "세트",
    "분말",
    "냉동",
}
_NOT_FOOD = {
    "너무",  # 2026-12-24: '너무 단 건 빼고'·'냄새 강하게 나는 것도 빼 주세요'에서 뺄 식품으로 적었다
    "강하게",
    "크게",
    "간식",
    "음식",
    "식품",
    "메뉴",
    "종류",
    "요리",
    "디저트",
    "과자",
    "배송비",
    "포장",
    "선물가방",
    "쇼핑백",
    "소스",
}
_FAMILY = {
    "떡": r"떡(?!볶이\s*소스)|인절미|찹쌀모찌|모찌|경단|송편",
    "엿": r"(?<!물)엿(?!기름)|강엿",
    "캡슐": r"캡슐|소프트젤|\d+\s*정(?![가-힣])",
    "피부용": r"피부|마사지|바디|스킨|미용|화장품|아로마",
    "업소용": r"업소용|식자재|대용량|벌크",
    "대용량": r"대용량|업소용|벌크",
    "콩고물": r"콩고물|콩가루|인절미",
    # 2026-12-24: '치즈 들어간 거 왜 나와. 유제품 빼라니까' — 유제품이라고만 해도 이름에 치즈·우유가 적힌 상품을 뺀다
    "유제품": r"유제품|(?<!아몬드)(?<!귀리)우유|치즈|(?<!땅콩)(?<!땅콩 )버터(?!넛)|요거트|요구르트|요플레|생크림|휘핑\s*크림|연유|분유"
    r"|(?<!코코넛)(?<!코코넛 )밀크(?!\s*[시씨]슬)",
    "과일": r"과일|사과|(?<![가-힣])배(?![가-힣])|딸기|복숭아|블루베리|망고|샤인머스캣|포도|한라봉|감귤|레몬|토핑",
}
# 한 글자 식품 — '새우랑 게는 빼줘'에서 새우만 기억하고 게를 놓쳤다 (2026-12-24). 상품명에서는 그 식품을 뜻하는 꼴만 본다
_ONE = {
    "게": r"꽃게|대게|홍게|참게|돌게|털게|킹크랩|크랩|게살|게장|게맛살|(?<![가-힣])게(?![가-힣])",
    "굴": r"생굴|깐굴|석화|굴전|굴국|굴밥|굴소스|굴튀김|어리굴젓|(?<![가-힣])굴(?![가-힣])",
}
_FAMILY |= _ONE
# '매운 게는'의 게는 '것'이다 — 앞말이 꾸미는 말이면 식품으로 읽지 않는다
_MODIFIES = re.compile(r"(?:[은는던]|[가-힣]*(?:운|한|른|큰|단|짠|쓴|신|찬|된|린|간|든|온|난|본|산|긴|좋을|싫을|을))$")
_FOOD_LIST = re.compile(r"(?:이랑|랑|이나|나|하고|과|와)$")
# 쉼표로 이어 말할 때 함께 뺄 재료 ('새우, 게는 빼줘') — 찾는 상품 이름('밀키트, 새우는 빼고')과 섞이지 않게 재료만
_INGREDIENT = re.compile(
    r"새우|게|꽃게|굴|조개|홍합|전복|오징어|문어|낙지|고등어|견과류?|땅콩|아몬드|호두|잣|우유|치즈|계란|달걀|버섯|오이|당근|가지|고수|양파|마늘|파|콩|팥|돼지고기|소고기|닭고기|해산물|해물"
)


def _is_food(token: str, prev: str, between: str) -> bool:
    """한 글자 식품이 정말 식품인가 — '새우랑 게'는 식품, '비싼 게 있으면'·'매운 게는'의 게는 '것'."""
    if _FOOD_LIST.search(prev) or between.strip() in ("·", "/") or _INGREDIENT.fullmatch(prev):
        return True
    return len(token) > 1 and not _MODIFIES.search(prev)


_FAMILY["마사지용"] = _FAMILY["피부용"]
_FAMILY["매운 것"] = r"매운|매콤|불닭|청양|마라|핫\s*칠리|땡초"
_FAMILY["양념된"] = r"(?<!무)양념|불고기|주물럭|훈제|시즈닝"
_FAMILY["벌크"] = _FAMILY["대용량"]


def _rx(word: str) -> re.Pattern:
    from app.services.chat import followup

    if word in _FAMILY:
        return re.compile(_FAMILY[word])
    return followup.family(word) or re.compile(re.escape(word))


def _ok(w: str) -> bool:
    from app.services.chat import followup, search_gate

    return w not in _NOT_FOOD and (
        w in _FORMS or w in _FAMILY or bool(followup.family(w)) or len(w) >= 2 and search_gate.known_food(w)
    )


def _strip(token: str) -> str:
    """받침에 맞는 조사만 뗀다 — '강정이나' → 강정 · '모링가'는 그대로."""
    from app.services.chat import trend_why

    base = re.sub(r"(?:이랑|이나|하고)$", "", token)
    if base != token:
        return base
    if len(token) >= 3 and re.search(r"(?:랑|나|와|과)$", token):
        return token[:-1]
    if len(token) == 2 and token[0] in _ONE and token[-1] in "는를도만랑나와은을이":
        return token[0]
    if len(token) == 2 and token[-1] in "은을이도" and token[0] in "떡엿김":
        return token[0]
    return trend_why._bare(token)


def _name(token: str) -> str | None:
    """말끝 조사를 떼 보고 아는 이름이면 그 이름, 뺄 수 없는 말(배송비)이면 빈 말, 모르면 None."""
    if re.search(r"(?:되|하|사|으|이|가|오)면$", token):  # '안 되면'·'사면' — 라면이 아니다
        return None
    for cand in (_strip(token), token):
        if cand in _NOT_FOOD:
            return ""
        if cand and _ok(cand):
            return cand
    return None


def _spans(t: str) -> list[tuple[int, int, list[str]]]:
    """빼 달라는 절마다 (시작, 끝, 뺄 이름들) — 동사에서 거꾸로 가장 가까운 이름과, 이어 말한 이름까지."""
    got = []
    for v in _VERB.finditer(t):
        start = max((t.rfind(c, 0, v.start()) for c in ",.!?"), default=-1) + 1
        toks = [(m[0], start + m.start()) for m in re.finditer(r"[가-힣A-Za-z0-9]+", t[start : v.start()])]
        names: list[str] = []
        at = v.start()
        for i in range(len(toks) - 1, max(-1, len(toks) - 7), -1):
            w = _name(toks[i][0])
            if w in _ONE and i and not _is_food(toks[i][0], toks[i - 1][0], t[toks[i - 1][1] + len(toks[i - 1][0]) : toks[i][1]]):
                w = None
            if w is None and not names:
                continue
            if not w:
                break
            if names:
                between = t[toks[i][1] + len(toks[i][0]) : toks[i + 1][1]].strip()
                if between not in ("·", "/") and not re.search(r"(?:이랑|랑|이나|나|하고|과|와)$", toks[i][0]):
                    break
            names.insert(0, w)
            at = toks[i][1]
        if names and at == start + len(t[start:at]) - len(t[start:at].lstrip()):
            # 절이 이름으로 시작하고 쉼표 앞도 재료뿐이면 이어 말한 것이다
            while (m := re.search(rf"(?:^|(?<=[\s,.!?]))({_INGREDIENT.pattern}),\s*$", t[:at])) and _ok(m[1]):
                names.insert(0, m[1])
                at = m.start()
        if names:
            got.append((at, v.end(), names))
    return got


def words(text: str | None) -> list[str]:
    from app.services.chat import brief, followup, search_gate

    t = " ".join((text or "").split())
    if re.search(r"레시피|만드는|만들|끓이|조리", t):  # 요리에서 빼는 재료는 요리 상담이 받는다
        return []
    free = freed(t)
    got = [w for w in dict.fromkeys(w for _a, _b, ws in _spans(t) for w in ws) if w not in free]
    if (wheat := wheat_free.told(t)) and wheat not in free:  # '글루텐 없는'·'밀가루 안 들어간'도 빼 달라는 말이다
        return [*got, wheat] if wheat not in got else got
    got = list(dict.fromkeys([*got, *(inside := [w for w in not_in(t) if w not in free])]))
    if inside or grams(t) or allergy(t) or took_back(t):
        return got
    # 이미 받던 꼴('초콜릿 빼고')만 있으면 하던 대로 둔다 (service._said_out)
    was = {"생지"} | {w for w in brief.excluded(t) if followup.family(w) or search_gate.known_food(w)}
    return got if [w for w in got if w not in was and not followup.family(w)] else []


# '고기 안 들어간 걸로'·'새우 없는 만두' — 재료 이름에만. '설탕 없는'·'뼈 없는'은 저마다의 길이 있다 (2026-12-30)
_NOT_IN = re.compile(
    rf"(?<![가-힣])(?P<w>고기|육류|{_INGREDIENT.pattern})(?:이|가|는|은|도)?\s*(?:(?:전혀|아예|하나도)\s*)?(?:안\s*(?:들어간|들어가는|들어\s*있는|든|들은|넣은)|들어가지\s*않은|들어\s*있지\s*않은|(?:이|가)?\s*없는)"
)


def not_in(text: str | None) -> list[str]:
    """들어 있지 않은 것으로 찾아 달라는 재료."""
    from app.services.chat import shop_ask

    t = " ".join((text or "").split())
    if not re.search(r"고기|육류", t) and shop_ask.broad(_NOT_IN.sub(" ", t).strip()):
        return []  # '새우 없는 간식 추천해줘' — 여러 종류를 함께 찾는 길이 뺄 것도 읽는다 (snack_wide)
    got = [m["w"] for m in _NOT_IN.finditer(t)]
    return [w for w in dict.fromkeys(got) if len(w) > 1 or w in _ONE]  # '파'는 상품명의 '파스타'까지 걸린다


_OVER_G = re.compile(
    r"(?P<n>\d+(?:\.\d+)?)\s*(?P<u>kg|킬로|키로|g|그램|그람)(?:그램|그람)?\s*(?:을|를|이)?\s*(?:넘는|넘어가는|초과\S*)\s*(?:거|것|건|게|상품)?(?:은|는)?\s*(?:다\s*)?(?:빼|제외|말고|필요\s*없|싫|안\s*(?:돼|되|사|살|봐))",
    re.I,
)


def grams(text: str | None) -> float | None:
    t = " ".join((text or "").split())
    if m := _OVER_G.search(t):  # '500그람 넘는 건 필요 없어' — 500g 까지는 본다
        return float(m["n"]) * (1 if m["u"].lower() in ("g", "그램", "그람") else 1000) + 1
    m = _KG.search(t)
    return float(m["n"]) * 1000 if m else None


def allergy(text: str | None) -> bool:
    return bool(_ALLERGY.search(text or ""))


def freed(text: str | None) -> list[str]:
    """다시 넣어도 된다는 말 — '떡 제외는 풀고'·'떡 자체보다 콩고물 잔뜩인 게 싫은 거야'·'과일 들어 있는 것도 괜찮아'."""
    t = " ".join((text or "").split())
    return [m["w"] for rx in (_FREE, _PUT_BACK, _NOT_IT, _OKAY) if (m := rx.search(t)) and _ok(m["w"])]


def not_yet_out(text: str | None, had: list[str]) -> bool:
    """뺀 적 없는 재료를 '다시 넣어도 돼?'라고 묻는 말('라면에 계란 다시 넣어도 돼?')은 조건을 푸는 말이 아니다."""
    m = _PUT_BACK.search(" ".join((text or "").split()))
    return bool(m) and m["w"] not in had


def took_back(text: str | None) -> str | None:
    """'과일 토핑 허용한 것만 취소해 줘' → '과일'."""
    m = _TAKE_BACK.search(" ".join((text or "").split()))
    return m["w"] if m and _ok(m["w"]) else None


def remember(text: str, conds: dict) -> dict:
    c = dict(conds or {})
    free = freed(text)
    # 2026-12-24 사용자 결정: 알레르기를 말하며 빼 달라고 한 식품도 그 대화 동안 뺀다 (식품 이름만, 알레르기라는 말은 남기지 않는다)
    add = [w for w in words(text) if w not in free]
    if (wheat := wheat_free.asked(text)) and wheat not in [*free, *add]:  # '글루텐프리 과자'를 찾은 뒤의 '빵도 추천해줘'
        add.append(wheat)
    if m := _NOT_IT.search(" ".join((text or "").split())):
        add += [y] if (y := _name(m["y"])) else []
    if back := took_back(text):
        add.append(back)
    out = [w for w in [*(c.get("out") or []), *add] if w not in free]
    c["out"] = list(dict.fromkeys(out))[-12:]
    if free and c.get("avoid"):
        c["avoid"] = [w for w in c["avoid"] if w not in free]
    if g := grams(text):
        c["out_g"] = g
    c.pop("_seek", None)
    if again := seek(text, c["out"], (conds or {}).get("_seek")):
        c["_seek"] = again
    return {k: v for k, v in c.items() if k not in ("out", "avoid") or v}


def begin(text: str, conds: dict) -> None:
    """이 차례에 거를 것을 정한다 — 적어 둔 것 + (알레르기면 이번 말에서만)."""
    was = (NOW.get() or {}).get("once") or []  # 한 차례 안에서 말을 바꿔 다시 찾을 때도 이어진다
    wheat = wheat_free.asked(text)
    once = list(dict.fromkeys([*was, *(words(text) if allergy(text) else []), *([wheat] if wheat and wheat not in freed(text) else [])]))
    out = list(dict.fromkeys([*(conds.get("out") or []), *once]))
    # '통조림 말고 옥수수' — 이 차례에만 거른다 (한 차례 안에서 말을 바꿔 다시 찾을 때도 이어진다)
    made = made_out.rx(text) or (NOW.get() or {}).get("made")
    forms = made_out.names(text) or (NOW.get() or {}).get("forms") or []
    now = {"out": out, "g": conds.get("out_g"), "hit": [], "once": once, "seek": seek(text, out, conds.get("_seek")), "made": made, "forms": forms}
    NOW.set(now if out or conds.get("out_g") or made else None)


def also(word: str) -> None:
    """이 차례에 함께 거를 말을 더한다 — '너무 맵지 않게'를 새로 찾을 때도 지킨다 (2026-12-24)."""
    now = NOW.get() or {"out": [], "g": None, "hit": [], "once": [], "seek": []}
    if word not in now["out"]:
        NOW.set(dict(now, out=[*now["out"], word]))


def seek(text: str, out: list[str], was: list[str] | None) -> list[str]:
    """빼 달라고 했지만 손님이 직접 다시 찾은 식품 ('게는 빼줘' 뒤의 '꽃게탕 찾아줘'). 다른 식품을 찾으면 다시 뺀다.

    2026-12-24: '새우랑 게는 빼줘' 뒤의 '해산물 밀키트'에 우리가 고른 종류 '꽃게탕'까지 '찾는 식품'으로 보아 꽃게 상품 6개가 나왔다.
    """
    from app.services.privacy import allergy as told

    left, asked_out = rest(told.scrub(text)), words(text)
    # 글루텐을 뺀 뒤의 '쿠키 추천해줘'는 글루텐프리 쿠키를 찾는 말이다 — 밀가루를 직접 찾을 때만 푼다
    if named := [
        w for w in out if w not in asked_out and (_FLOUR if w in wheat_free.WORDS else _rx(w)).search(left)
    ]:
        return named
    return [] if target(text) else [w for w in was or [] if w in out and w not in asked_out]


def ask_as(q: str) -> str:
    """판매처에 물을 말 — 글루텐을 뺀 대화의 '쿠키'는 '글루텐프리 쿠키'."""
    now = NOW.get() or {}
    return wheat_free.query(q) if _wheat(now) else q


def _wheat(now: dict) -> str | None:
    return next((w for w in now.get("out") or [] if w in wheat_free.WORDS and w not in (now.get("seek") or [])), None)


def barred(name: str | None) -> bool:
    """우리가 고른 종류 이름이 빼 달라고 한 식품인가 ('게'를 뺐는데 '꽃게탕')."""
    now = NOW.get() or {}
    return any(_rx(w).search(name or "") for w in now.get("out") or [] if w not in (now.get("seek") or []))


def keep(q: str, result):
    """판매처 결과에서 뺄 상품을 거른다. 찾는 식품 자신은 빼지 않는다."""
    now = NOW.get()
    if isinstance(result, dict) and result.get("items"):
        from app.services.chat import core_say

        result = dict(result, items=core_say.eaten_only(q, result["items"]))  # '유과'에 유과 틀·재료가 섞이지 않게 (2026-12-23)
    if not now or not isinstance(result, dict) or not result.get("items"):
        return result
    from app.services.chat import explain

    rxs = [r for w in now["out"] if not (r := _rx(w)).search(q or "") or w not in now["seek"]]
    wheat = _wheat(now)
    left = []
    for it in result["items"]:
        title = re.sub(r"<[^>]+>", "", str(it.get("product_name") or it.get("title") or it.get("name") or ""))
        heavy = now["g"] and ((explain.parse_weight(title) or {}).get("weight") or 0) >= now["g"]
        if heavy or any(r.search(title) for r in rxs) or wheat and wheat_free.bad(title) or now.get("made") and now["made"].search(title):
            if title not in now["hit"]:
                now["hit"].append(title)
        else:
            left.append(it)
    return dict(result, items=left)


def label(now: dict) -> str:
    g = now.get("g")
    kg = None if not g else f"{int(g) - 1:,}g 넘는" if g % 10 == 1 else f"{g / 1000:g}kg 이상"
    return "·".join([*dict.fromkeys([*now["out"], *(now.get("forms") or [])]), *([kg] if kg else [])])


def will_skip(named: list[str]) -> str:
    """알레르기를 말하며 빼 달라고 했을 때 — 무엇을 어디까지 빼는지 (2026-12-24)."""
    if wheat := next((w for w in named if w in wheat_free.WORDS), None):
        other = [w for w in named if w not in wheat_free.WORDS]
        return (f"상품명에 **{'·'.join(other)}** 표기가 있는 상품도 뺄게요. " if other else "") + wheat_free.will_skip(wheat)
    return (
        f"이 대화에서는 상품명에 **{'·'.join(named)}** 표기가 있는 상품을 빼고 찾을게요. "
        f"상품명에 없이 재료로 들어간 것은 가려내지 못해요. 다시 보고 싶으시면 '{named[0]} 다시 넣어 줘'라고 말씀해 주세요."
    )


def wheat_note(shown: bool) -> str | None:
    """글루텐을 뺀 차례의 안내 — 뺀 것이 없어도 '확인된 것은 아니다'를 늘 알린다. 상품이 없으면 뺀 것이 있을 때만."""
    now = NOW.get() or {}
    hit = len([t for t in now.get("hit") or [] if wheat_free.bad(t)])
    word = _wheat(now)
    return wheat_free.note(word, hit, shown) if word and (shown or hit) else None


_MEATY = re.compile(r"만두|교자|소시지|소세지|햄|떡갈비|동그랑땡|완자|미트볼|돈까스|볶음밥|순대")


def meat_note(text: str, food: str | None) -> tuple[str, str] | None:
    """'고기 안 들어간 만두' — 이름에 고기가 없다고 고기가 없는 것은 아니다 (왕만두에도 고기가 든다). (안내, 누를 말)."""
    got = not_in(text)
    if not got or not _MEATY.search(food or "") or not re.fullmatch(r"고기|육류|돼지고기|소고기|닭고기", got[0]):
        return None
    x, kind = got[0], _MEATY.search(food)[0]
    find = f"비건 {kind} 찾아줘" if x in ("고기", "육류") else f"닭고기 {kind} 찾아줘" if x != "닭고기" else f"돼지고기 {kind} 찾아줘"
    return (
        f"상품명만 보고 골라서, **{x}가 안 들어갔다고 확인한 것은 아니에요.** {kind}에는 이름에 적혀 있지 않아도 {x}가 든 경우가 많아요. "
        f"판매처의 원재료명을 꼭 확인해 주세요. '{find.removesuffix(' 찾아줘')}'로 찾으면 더 가까워요."
    ), find


def note() -> str | None:
    now = NOW.get()
    if not now or not now["hit"]:
        return None
    tail = (
        ""
        if set(now["out"]) <= {"업소용", "대용량", "벌크", "캡슐", "피부용", "마사지용", "세트", "선물세트"}
        else " 남은 상품의 원재료에 들었는지는 판매처에서 확인해 주세요."
    )
    return f"빼 달라고 하신 **{label(now)}** 상품 {len(now['hit'])}개는 상품명 기준으로 뺐어요.{tail}"


_VAGUE = re.compile(r"다이어트|아침|점심|저녁|간식|디저트|선물|후보|식품|음식|먹을|입문|식단\S*|배송\S*|예산")
_SIZED = re.compile(r"([가-힣]{2,8})\s*\d+\s*(?:인분|g|kg|ml|개|병|팩)[^.!?]*?(?:추천|찾아|골라|보여)")
_ATTR = re.compile(r"무가당|플레인|국내산|국산|냉압착|저온압착|선물\s?세트|개별\s?포장|유기농|무항생제")


_ASK = re.compile(r"추천|찾아|골라|보여|추려|사면|살래")


def rest(text: str | None) -> str:
    """빼 달라는 절을 뗀 나머지."""
    t = " ".join((text or "").split())
    for a, b, _w in reversed(_spans(t)):
        t = t[:a] + " " + t[b:]
    return re.sub(r"\s+", " ", _OVER_G.sub(" ", _KG.sub(" ", t))).strip()


def target(text: str) -> str | None:
    """빼 달라는 절을 뗀 나머지에서 찾는 식품 — '무가당 그릭요거트'·'양갱 선물세트'. 없으면 None."""
    from app.services.chat import search_gate

    left, out = rest(text), words(text)
    left = re.sub(r"[가-힣]*\s*(?:알레르기|알러지|알레지)[가-힣]*", " ", left)
    names = []
    for s in re.split(r"[.!?]\s*", left):
        if not _ASK.search(s):
            continue
        for w in re.findall(r"[가-힣]+", s):
            w = _name(w) or ""
            if (
                len(w) >= 2
                and w not in out
                and w not in _NOT_FOOD
                and not _ATTR.fullmatch(w)
                and not _VAGUE.fullmatch(w)
                and search_gate.known_food(w)
                and not search_gate._meta_word(w)
            ):
                names.append(w)
    if not names and (m := _SIZED.search(left)) and not _VAGUE.fullmatch(m[1]):  # '채끝살 2인분만 찾아줘'
        names.append(m[1])
    if not names:
        return None
    attrs = [a.replace(" ", "") for a in dict.fromkeys(_ATTR.findall(left))]
    gift = [a for a in attrs if a in ("선물세트", "개별포장")]
    return " ".join([names[0], *[a for a in attrs if a not in gift and a not in names[0]], *gift])


# 빼 달라는 말·값·'다시'만 남은 차례인가 — 다른 부탁이 섞이면 평소 길이 받는다
_LEFT = re.compile(
    r"다시|추려|골라|추천|찾아|보여|줘|주세요|이하로?|배송비?|포함|까지|예산\S*|\d[\d,.]*\s*(?:만|천)?|[만천백]+|원\S*|조건\S*|그대로|유지\S*|두고"
    r"|후보\S*|간식\S*|아까|것|거|건|만|다|좀|잠깐|아|그건|고쳐|있어서|일단|이제|나머지|토핑|허용한|취소해?|괜찮아\S*|같이|들어\S*|도|하고|하자|잡고|로(?![가-힣])|은|는"
)


def only(text: str) -> bool:
    if took_back(text) or _NOT_IT.search(text or ""):
        return True
    t = re.sub(r"[가-힣]*\s*(?:알레르기|알러지|알레지)[가-힣]*", " ", rest(text))
    for w in freed(text):
        t = t.replace(w, " ")
    return len(re.sub(r"[\s,.!?~·]+", "", _LEFT.sub(" ", t))) <= 4


BAG = "쇼핑백이 함께 오는지는 상품명과 가격만으로 확인되지 않아요. 판매처 상세에서 확인해 주세요."
KEEP_REST = (
    "네, **나머지 후보의 맛 조건은 바꾸지 않을게요.** 어느 후보가 걸리세요? '②번 빼 줘'처럼 번호로 말씀해 주시면 그것만 빼고 볼게요. "
    "실제 맛은 상품명만으로 확인되지 않아요."
)
_KEEP_REST = re.compile(r"나머지\S*\s.{0,20}(?:걸로|쪽으로|으로)\s*바꾸지\S*\s*(?:마|말)")


def keep_rest(text: str | None) -> bool:
    return bool(_KEEP_REST.search(" ".join((text or "").split())))


def lead(back: str | None, free: list[str], conds: dict, had: list[str], said: list[str]) -> str:
    keep = (
        f" 예산 {conds['budget']}는 그대로예요."
        if str(conds.get("budget") or "").endswith("이하")
        else " 나머지 조건은 그대로예요."
    )
    if back:
        return f"**{back}**이 든 것도 괜찮다는 말씀만 취소하고 다시 빼 두었어요.{keep}"
    was = [w for w in free if w in had]
    new = [w for w in conds.get("out") or [] if w not in had and w not in free] or ([] if free else said)
    out = []
    if was:
        out.append(f"**{'·'.join(was)}** 빼기는 풀었어요.")
    elif free:
        out.append(f"**{'·'.join(free)}** 든 것도 함께 볼게요.")
    if wheat := next((w for w in new if w in wheat_free.WORDS), None):
        out.append(wheat_free.will_skip(wheat))
        new = [w for w in new if w not in wheat_free.WORDS]
    if new:
        out.append(f"{'대신 ' if was else ''}상품명에 **{'·'.join(new)}** 표기가 있으면 뺄게요.")
    return " ".join(out) + keep


_ILL = re.compile(
    r"관절염|관절|당뇨|혈당|고혈압|혈압|고지혈증|콜레스테롤|암(?=에|\s|을)|치매|불면증|변비|위염|비염|아토피|탈모|골다공증|갱년기|간\s*(?=건강|수치)|염증"
)
_WORKS = re.compile(r"특효|직빵|효과\s*(?:가\s*)?(?:확실|좋|있|본|보)|낫는다|낫게|치료|잘\s*듣")


def cure(text: str | None) -> str | None:
    """'관절염에 특효라던데 효과 확실한 걸로 추천해 줘' → '관절염'. 상품을 골라 달라는 말일 때만."""
    t = " ".join((text or "").split())
    m = _ILL.search(t)
    return m[0].strip() if m and _WORKS.search(t) and re.search(r"추천|찾아|골라|사\s*드리|살래|보여", t) else None


def cure_md() -> str:
    return (
        "**말씀하신 증상에 효과가 있는지는 확인해 드릴 수 없어요.** 식품은 약이 아니라서 '효과가 확실한 것'을 골라 드리지도 않을게요. "
        "그 증상 때문에 찾으시는 거라면 먼저 의사나 약사에게 물어봐 주세요. 드시는 약이 있으면 함께 말씀하시는 게 좋아요.\n\n"
        "평소 음식에 쓰실 용도라면 예산과 용량을 말씀해 주세요. 그 기준으로 찾아 드릴게요."
    )
