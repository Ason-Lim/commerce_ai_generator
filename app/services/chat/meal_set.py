"""상차림(메인 + 곁들임)과 여러 끼 식단 — 끼니 짜는 대화(meal_talk.py)의 한 갈래 (2026-12-22).

무엇이 잘못됐나 (2026-12-21 밤 처음 보는 세 묶음 측정)
- '메인은 고기, 곁들임은 가벼운 거'에 메인·곁들임 구분 없이 김치찌개·된장찌개·두부부침을 보였다.
- '메인은 이미 제육볶음으로 정했어. 곁들임만 두 가지'에 제육볶음 상품을 찾았다.
- '둘이 먹을 3끼 식단 짜줘. 재료가 겹치는 걸로'·'월화수 저녁을 둘이'는 끼니 이야기로 받지 못했다.

원칙: 표(사람이 정리한 흔한 가정식)에서만 고른다. 시간·열량·보관 기한은 말하지 않는다. 정한 메인은 바꾸지 않는다. AI 호출·상품 검색 없음.
"""

from __future__ import annotations

import re

# 곁들임 — texture: 아삭 · 부드러움 · 쫄깃 (서로 다른 식감으로 고르려고)
SIDES: list[dict] = [
    {"dish": "오이무침", "need": ["오이"], "tools": [], "tags": {"light", "veg", "hot", "cold"}, "texture": "아삭"},
    {"dish": "양배추샐러드", "need": ["양배추"], "tools": [], "tags": {"light", "veg", "cold"}, "texture": "아삭"},
    {"dish": "토마토샐러드", "need": ["토마토"], "tools": [], "tags": {"light", "veg", "cold"}, "texture": "촉촉"},
    {
        "dish": "상추겉절이",
        "need": ["상추"],
        "tools": [],
        "tags": {"light", "veg", "hot", "cold"},
        "texture": "아삭",
        "may": ["젓갈"],
    },
    {"dish": "콩나물무침", "need": ["콩나물"], "tools": ["냄비"], "tags": {"light", "veg", "cold"}, "texture": "아삭"},
    {
        "dish": "시금치나물",
        "need": ["시금치"],
        "tools": ["냄비"],
        "tags": {"light", "veg", "cold"},
        "texture": "부드러움",
    },
    {"dish": "애호박볶음", "need": ["애호박"], "tools": ["팬"], "tags": {"light", "veg"}, "texture": "부드러움"},
    {"dish": "양배추볶음", "need": ["양배추"], "tools": ["팬"], "tags": {"light", "veg"}, "texture": "부드러움"},
    {"dish": "버섯볶음", "need": ["버섯"], "tools": ["팬"], "tags": {"light", "veg"}, "texture": "쫄깃"},
    {"dish": "감자채볶음", "need": ["감자"], "tools": ["팬"], "tags": {"veg"}, "texture": "부드러움"},
    {"dish": "계란찜", "need": ["계란"], "tools": ["전자레인지", "냄비"], "tags": {"light"}, "texture": "부드러움"},
    {"dish": "두부부침", "need": ["두부"], "tools": ["팬"], "tags": {"greasy"}, "texture": "부드러움"},
    {"dish": "어묵볶음", "need": ["어묵"], "tools": ["팬"], "tags": set(), "texture": "쫄깃"},
]
KINDS = {
    "고기": {"돼지고기", "소고기", "닭", "닭가슴살"},
    "생선": {"고등어", "참치"},
    "해산물": {"새우", "오징어", "고등어"},
    "두부": {"두부"},
    "면": {"국수", "라면"},
    "빵": {"식빵"},
}
_NOT_MAIN = {
    "계란말이", "계란찜", "계란국", "콩나물국", "미역국", "어묵볶음", "감자조림", "감자채볶음", "버섯볶음", "애호박볶음", "시금치나물", "두부부침",
    "두부조림", "주먹밥", "샌드위치", "프렌치토스트", "토스트", "치즈토스트", "계란샌드위치", "고구마구이", "라면", "만두", "닭가슴살샐러드", "애호박전",
    "양배추전", "스팸구이", "간장계란밥", "소시지야채볶음",
}  # fmt: skip
GREASY = {
    "참치마요덮밥",
    "스팸구이",
    "소시지야채볶음",
    "두부부침",
    "애호박전",
    "양배추전",
    "계란볶음밥",
    "김치볶음밥",
    "새우볶음밥",
    "프렌치토스트",
    "감자채볶음",
}
_N = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5}
_NUM = r"(?P<n>\d|한|하나|두|둘|세|셋|네|넷|다섯)"

SET = re.compile(
    r"메인\S{0,3}\s*(?:\S+\s*){0,5}?(?:곁들|반찬|사이드)|(?:곁들임|곁들이|사이드)\S{0,3}\s*(?:\S+\s*){0,4}?메인"
)
SIDE_ONLY = re.compile(
    r"(?:곁들임|곁들일|사이드)\S{0,3}\s*(?:반찬\S{0,2}\s*)?(?:만|" + _NUM.replace("?P<n>", "?:") + r")"
)
_SIDES_N = re.compile(
    r"(?:곁들임|곁들일\s*(?:거|것|반찬)|반찬|사이드)\S{0,3}?\s*(?:만\s*)?" + _NUM + r"\s*(?:가지|개|종류)?(?![가-힣])"
)
_MAIN_SET = re.compile(
    r"메인\S{0,2}\s*(?:요리\S{0,2}\s*)?(?:이미\s*|벌써\s*)?(?P<d>[가-힣]{2,9}?)(?:으로|로)\s*(?:이미\s*)?(?:정했|정해|할게|할래|하기로|하려|먹기로|만들)"
    r"|메인(?:요리)?(?:으로|은|는)\s*(?P<d2>[가-힣]{2,7}?)(?:을|를)?\s*(?:삶|굽|끓이|볶|만들|하)(?:으려|려|을\s*거|고\s*있)"
)
_MAIN_KIND = re.compile(r"메인\S{0,3}\s*(?:요리\S{0,2}\s*)?(?P<k>고기|육류|생선|해산물|두부)")
_SIDE_LIGHT = re.compile(
    r"(?:곁들임|곁들일|반찬|사이드)\S{0,3}\s*.{0,8}(?:가벼|채소|야채|산뜻|상큼|깔끔)|느끼함\S{0,2}\s*잡"
)
_GREASY = re.compile(
    r"(?:느끼(?:한|하|함)|기름진|기름기)\S{0,3}\s*(?:(?:거|건|것|음식|메뉴|맛)\S{0,2}\s*)?(?:은|는|을|를)?\s*.{0,12}?(?:싫|빼|제외|말고|별로|안\s*좋)|느끼하지\s*않|안\s*느끼"
)
FIRE_SPLIT = re.compile(r"(?:하나|한\s*가지)는\s*불\s*(?:안|없이|못).{0,20}?(?:하나|나머지)는\s*(?:팬|프라이팬|불)")
_TEXTURE = re.compile(r"식감\S{0,2}\s*.{0,4}(?:다른|다르|다양)")
_MEALS = re.compile(r"(?P<n>[2-7]|두|세|네|다섯|여섯)\s*끼(?!리)(?!\s*(?:먹을\s*양|분))")
_DAY_RUN = re.compile(
    r"(?<![가-힣])(?P<d>[월화수목금토일]{2,7})(?:요일)?(?=\s*(?:저녁|점심|아침|끼니|식단|을|를|은|는|에|$))"
)
_DAY = re.compile(r"(?P<d>[월화수목금토일])요일")
_DAYS = "월화수목금토일"
_SLOT = re.compile(
    r"(?:(?P<o>첫|두|세|네|다섯|\d)\s*번\s*째|(?P<l>마지막))\s*(?:끼니|끼|식사|날|메뉴)|(?P<d>[월화수목금토일])요일"
)
_NTH_DAY = re.compile(
    r"(?P<o>첫|둘|셋|넷|다섯|여섯|일곱)\s*째\s*날|(?P<o2>첫|마지막)\s*날|(?<!\d)(?P<n>\d)\s*일\s*(?:차|째)"
)
_ONE_DAY = re.compile(
    r"(?P<d>[월화수목금토일])요일(?:만|은|에는|엔)?\s*(?P<n>\d|혼자|둘|셋|넷|다섯|두|세|네)\s*(?:명|사람|이서|이)?(?=\s*(?:이?야|이?고|먹|$|[.,!]))"
)


# 2026-12-30 대화 점검: '5일치 식단 짜줘'에 메뉴 후보 셋만 보였다 — 하루에 하나씩 날짜 수만큼 고른다
_KO_DAYS = {"이틀": 2, "사흘": 3, "나흘": 4, "닷새": 5, "엿새": 6, "일주일": 7, "한주": 7}
_ORD = ("첫", "둘", "셋", "넷", "다섯", "여섯", "일곱")
_RUN = re.compile(
    r"(?<![\d~])(?P<n>[2-7])\s*일\s*(?:(?:치|분|간|동안)(?=[\s,.!?]|$|저녁|점심|아침|식단|메뉴)|(?=식단))"
    r"|(?P<w>이틀|사흘|나흘|닷새|엿새|일주일|한\s*주)\s*(?:치|분|간|동안)?(?=[\s,.!?]|$|저녁|점심|아침|식단|메뉴)"
    r"|(?P<five>(?:이번\s*주\s*|다음\s*주\s*)?(?:평일|주중))|(?P<week>(?:이번|다음)\s*주)(?!\s*(?:말|[월화수목금토일]요일))"
)
_PLAN = re.compile(
    r"식단|(?:아침|점심|저녁|끼니)\S{0,2}\s*(?:메뉴|거리)?\S{0,2}\s*(?:좀\s*)?(?:짜|정해|추천|구성|계획|골라)|메뉴\S{0,2}\s*(?:좀\s*)?(?:짜|정해|구성|계획)"
    r"|(?:뭐|뭘|무엇을?)\s*(?:해\s*)?(?:먹|만들|차릴|할|줄)\S*\s*(?:좀\s*)?(?:짜|정해|추천|골라|구성|계획)"
    r"|(?:먹을|만들|차릴)\s*(?:거|것|걸)\S{0,2}\s*(?:좀\s*)?(?:짜|구성|계획)"
)
# 돈·몸 상태·아기·완제품으로 짜는 식단은 집밥 표에서 고르면 안 된다 — 각자 답하는 곳이 있다
_NOT_PLAN = re.compile(
    r"\d\s*[만천]?\s*원|만\s*원|천\s*원|생활비|다이어트|체중|살\s*빼|당뇨|혈당|혈압|콜레스테롤|통풍|신장|저염|키토|저탄고지|칼로리|단백질|운동|환자|수술|임신|임산부|이유식|아기|"
    r"\d\s*개월|비건|채식|밀키트|간편식|도시락\s*(?:주문|배달)|상품|배송|주문|레시피|얼마|왜|어때|보관|상하|알\s*레르기|알러지|급식"
)
_FAMILY_N = re.compile(r"(?<!\d)(?P<n>\d{1,2})\s*인\s*(?:가족|가구|분|기준|식단|용)?(?![가-힣])")
_TO_KIND = re.compile(r"(?P<k>고기|육류|생선|해산물|해물|두부|(?<![가-힣])(?:면|국수|빵))\s*(?:요리|반찬|메뉴|쪽|종류)?\S{0,2}\s*(?:으로|로|쪽)")


def days_of(t: str) -> tuple[int, list[str] | None] | None:
    """'5일치'·'일주일'·'평일' — (며칠, 요일 이름)."""
    if not (x := _RUN.search(t)):
        return None
    if x["five"]:
        return 5, [f"{d}요일" for d in _DAYS[:5]]
    n = 7 if x["week"] else int(x["n"]) if x["n"] else _KO_DAYS[re.sub(r"\s", "", x["w"])]
    return n, None


def asks_days(text: str) -> bool:
    """'4인 가족 5일치 식단 짜줘' — 며칠치 식단을 짜 달라는 말."""
    t = " ".join((text or "").split())
    return bool(len(t) <= 80 and _PLAN.search(t) and not _NOT_PLAN.search(t) and (days_of(t) or _DAY_RUN.search(t)))


def facts(t: str, m: dict) -> dict:
    """상차림·여러 끼에 관한 사실 — 없으면 빈 dict."""
    out: dict = {}
    if SET.search(t) or (SIDE_ONLY.search(t) and ("메인" in t or m.get("set"))):
        out["set"] = True
    if x := _MAIN_SET.search(t):
        d = x["d"] or x["d2"]
        if d not in ("고기", "생선", "가벼운", "간단히", "이걸", "그걸", "그거", "이거", "고기쪽"):
            out["main"], out["set"] = d, True
    if x := _MAIN_KIND.search(t):
        out["main_kind"], out["set"] = {"육류": "고기"}.get(x["k"], x["k"]), True
    if out.get("set") or m.get("set"):
        if x := _SIDES_N.search(t):
            out["sides"] = min(3, _N.get(x["n"]) or int(x["n"]))
        if _SIDE_LIGHT.search(t):
            out["side_light"] = True
        if FIRE_SPLIT.search(t):
            out["fire_split"] = True
        if _TEXTURE.search(t):
            out["texture"] = True
    if _GREASY.search(t):
        out["no_greasy"] = True
    if x := _DAY_RUN.search(t):
        if len(set(x["d"])) == len(x["d"]) and x["d"] in _DAYS:
            out["days"] = [f"{d}요일" for d in x["d"]]
            out["meals"] = len(out["days"])
    elif x := _MEALS.search(t):
        out["meals"] = _N.get(x["n"]) or (6 if x["n"] == "여섯" else int(x["n"]))
    elif asks_days(t) and (run := days_of(t)):
        out["meals"], out["by_day"] = run[0], True
        if run[1]:
            out["days"] = run[1]
        if x := _FAMILY_N.search(t):
            out["people"] = max(1, min(30, int(x["n"])))
    if out.get("by_day") and re.search(r"(?<![가-힣])(?:애|아이|아기)들", t):
        out["mild"] = True  # 아이들이 먹을 식단은 맵지 않은 것으로
    if (out.get("meals") or m.get("by_day")) and re.search(
        r"겹치|남지\s*않|남는\s*(?:거|것|게|재료)\S{0,2}\s*없|안\s*남|돌려\s*쓰|이어\s*쓰", t
    ):
        out["share"] = True
    if m.get("meals") and re.search(r"같은\s*(?:요리|메뉴|거|음식|반찬)\S{0,2}\s*.{0,8}(?:연속|연달|이어)", t):
        out["no_repeat"] = True
    if m.get("days") and (x := _ONE_DAY.search(t)) and f"{x['d']}요일" in m["days"]:
        n = 1 if x["n"] == "혼자" else _N.get(x["n"]) or int(x["n"])
        out["day_people"] = {f"{x['d']}요일": n}
    return out


def _usable(d: dict, m: dict) -> bool:
    from app.services.chat import meal_talk

    off = {*(m.get("lack") or []), *(m.get("skip") or []), *(m.get("hold") or [])}
    if not meal_talk._usable(d, m) or off & {*d["need"], *d.get("may", [])} or m.get("mild") and "hot" in d["tags"]:
        return False
    return not (m.get("no_greasy") and (d["dish"] in GREASY or "greasy" in d["tags"]))


def _row(d: dict, m: dict) -> dict:
    from app.services.chat import meal_talk

    have = {*(m.get("have") or []), *(m.get("use") or [])}
    return {
        "dish": d["dish"], "got": [x for x in d["need"] if x in have], "miss": [x for x in d["need"] if x not in have],
        "tools": meal_talk._tools_for(d, m), "tags": d["tags"], "texture": d.get("texture"),
    }  # fmt: skip


def mains(m: dict, n: int = 3, seen: list[str] | None = None) -> list[dict]:
    from app.services.chat import meal_talk

    kind = KINDS.get(m.get("main_kind") or "")
    rows = [
        d for d in meal_talk.DISHES
        if d["dish"] not in _NOT_MAIN and "밥" not in d["need"] and d["dish"] not in (seen or []) and _usable(d, m) and (not kind or kind & set(d["need"]))
        and (m.get("soup") is None or m["soup"] == ("soup" in d["tags"]))
    ]  # fmt: skip
    have = {*(m.get("have") or []), *(m.get("use") or [])}
    rows.sort(key=lambda d: (-len(have & set(d["need"])), not (KINDS["고기"] | KINDS["생선"]) & set(d["need"])))
    out: list[dict] = []
    for d in rows:  # 같은 재료의 메인만 셋이 되지 않게
        if not any(set(d["need"]) & set(o["need"]) for o in out):
            out.append(d)
    out += [d for d in rows if d not in out]
    return [_row(d, m) for d in out[:n]]


def sides(m: dict, n: int, main_need: set[str], seen: list[str] | None = None) -> list[dict]:
    have = {*(m.get("have") or []), *(m.get("use") or [])}
    rows = [
        d
        for d in SIDES
        if _usable(d, m)
        and d["dish"] not in (seen or [])
        and not main_need & set(d["need"])
        and d["dish"] != m.get("main")
    ]
    rows.sort(key=lambda d: (-len(have & set(d["need"])), "light" not in d["tags"]))
    out: list[dict] = []
    if m.get("fire_split"):  # '하나는 불 안 쓰고, 하나는 팬으로'
        for want in (lambda d: not d["tools"], lambda d: "팬" in d["tools"]):
            if hit := next(
                (d for d in rows if want(d) and d not in out and d["texture"] not in [o["texture"] for o in out]), None
            ):
                out.append(hit)
    for d in rows:
        if (
            len(out) < n
            and d not in out
            and not any(d["texture"] == o["texture"] or set(d["need"]) & set(o["need"]) for o in out)
        ):
            out.append(d)
    for d in rows:
        if len(out) < n and d not in out and not any(set(d["need"]) & set(o["need"]) for o in out):
            out.append(d)
    return [_row(d, m) for d in out[:n]]


def _main_need(m: dict, rows: list[dict]) -> set[str]:
    from app.services.chat import meal_talk

    if name := m.get("main"):
        hit = next((d for d in meal_talk.DISHES if d["dish"] == name), None)
        return set(hit["need"]) if hit else set()
    return {x for r in rows for x in r["got"] + r["miss"]}


def _bat(w: str) -> bool:
    return bool(w) and "가" <= w[-1] <= "힣" and bool((ord(w[-1]) - 0xAC00) % 28)


def set_answer(m: dict, head: str, seen: list[str] | None = None) -> tuple[str, list[str], list[dict]]:
    """메인 후보(정했으면 그대로)와 곁들임을 나눠 보인다."""
    from app.services.chat import meal_talk

    n = m.get("sides") or (2 if m.get("main") else 1)
    top = [] if m.get("main") else mains(m, seen=seen)
    side = sides(m, n if m.get("main") else max(n, 2), _main_need(m, top), seen)
    cond = " · ".join(meal_talk.lines(m))
    md = head + (f"메인은 **{m['main']}**{'으로' if _bat(m['main']) and m['main'][-1] != '일' else '로'} 정하신 대로 두고 곁들임만 골랐어요."
                 if m.get("main") else "**메인**과 **곁들임**을 나눠서 골라 봤어요.")  # fmt: skip
    md += f"\n지금 기억한 조건: {cond}" if cond else ""
    i = 1
    for title, rows in (
        ("메인 (하나 고르기)", top),
        (f"곁들임 ({n}가지)" if m.get("main") else f"곁들임 (이 중 {n}가지)", side),
    ):
        if rows:
            md += f"\n\n**{title}**"
            for r in rows:
                md += f"\n{i}. **{r['dish']}** — {meal_talk._why(r, m)}" + (
                    f" · {r['texture']}" if r.get("texture") else ""
                )
                i += 1
    if not side or (not top and not m.get("main")):
        md += (
            "\n\n조건에 모두 맞는 "
            + ("곁들임" if not side else "메인")
            + "은 제 목록에서 찾지 못했어요. 조건 하나를 풀어 주시면 다시 볼게요."
        )
    if m.get("no_greasy"):
        md += "\n\n느끼한 것은 싫다고 하셔서 부침·볶음밥·햄 종류는 뺐어요."
    md += "\n\n하나 고르시면 " + (f"{m['people']}명 분량으로 " if m.get("people") else "") + "레시피를 이어 드릴게요."
    md += meal_talk.money(m)
    if not m.get("people"):
        md += " 몇 명이 드시는지도 알려 주시면 분량을 맞출게요."
    rows = [*top, *side]
    return md, [f"{r['dish']}{meal_talk.ro(r['dish'])} 할게" for r in [*top[:2], *side[:2]]], rows


def _style(d: dict) -> str:
    """한 그릇 밥 · 국물 · 생선 · 고기 · 그 밖 — 며칠치를 짤 때 비슷한 것이 이어지지 않게."""
    need = set(d["need"])
    if "밥" in need or d["dish"].endswith("라이스"):
        return "밥"
    if "soup" in d["tags"]:
        return "국물"
    if need & (KINDS["생선"] | KINDS["해산물"] | {"연어"}):
        return "생선"
    return "고기" if need & KINDS["고기"] else "그 밖"


def slots(m: dict) -> list[dict]:
    """여러 끼 — 끼니마다 하나씩. 앞에서 고른 것(m['slots'])은 두고, 비었거나 조건에 어긋난 자리만 새로 고른다."""
    from app.services.chat import meal_talk

    table = {d["dish"]: d for d in meal_talk.DISHES}
    fits = [d for d in meal_talk.DISHES if meal_talk._fits(d, m) and _usable(d, m)]
    have = {*(m.get("have") or []), *(m.get("use") or [])}
    off = {*(m.get("lack") or []), *(m.get("skip") or []), *(m.get("hold") or [])}
    fixed = [
        d
        for d in (m.get("fixed") or [])
        if d in table
        and meal_talk._usable(table[d], m)
        and not off & set(table[d]["need"])
        and not (m.get("by_day") and m.get("mild") and "hot" in table[d]["tags"])
    ]
    kept = [d if d in table and (table[d] in fits or d in fixed) else None for d in (m.get("slots") or [])]
    kept = (kept + [None] * m["meals"])[: m["meals"]]
    out: list[dict | None] = [table[d] if d else None for d in kept]
    base: dict[str, int] = {}
    for i, d in enumerate(out):
        if d:
            continue
        used = [o for o in out if o]
        near = {o["dish"] for o in out[max(0, i - 1) : i + 2] if o}
        for o in used:
            for x in o["need"]:
                base[x] = base.get(x, 0) + 1

        def score(c, used=used, near=near):
            shared = len(set(c["need"]) & {x for o in used for x in o["need"]})
            last = used[-1]["tags"] if used else set()
            alike = any(c["dish"][-2:] == o["dish"][-2:] for o in used)  # 볶음밥 뒤에 또 볶음밥
            count = [x for o in used for x in o["need"]]
            tired = any(count.count(x) >= 2 for x in c["need"] if x != "밥")  # 같은 재료로 세 끼를 채우지 않는다
            side = c["dish"] in _NOT_MAIN and m.get("meal") not in (
                "아침",
                "브런치",
                "도시락",
            )  # 계란찜 하나로 저녁이 되지는 않는다
            if m.get("by_day") and not m.get("share"):  # 며칠치면 골고루 — 재료를 겹쳐 달라고 하지 않았다
                styles = [_style(o) for o in used]
                main = [x for x in c["need"] if x != "밥"]
                return (c["dish"] in near, -(3 * len(have & set(c["need"])) + ("quick" in c["tags"] if m.get("quick") else 0)
                        - 3 * styles.count(_style(c)) - 3 * (styles[-1:] == [_style(c)]) - 4 * sum(count.count(x) for x in main) - 5 * alike
                        - 8 * (side or c["dish"] == "떡볶이") - 2 * (_style(c) == "그 밖")))  # fmt: skip
            return (c["dish"] in {o["dish"] for o in used} or c["dish"] in near, -(3 * len(have & set(c["need"])) + 2 * min(shared, 1)
                    + ("quick" in c["tags"] if m.get("quick") else 0) - ("soup" in c["tags"] and "soup" in last) - 2 * alike - 4 * tired - 4 * side))  # fmt: skip

        pool = [c for c in fits if c["dish"] not in {o["dish"] for o in used}] or fits
        if not pool:
            continue
        pool = [c for c in pool if c["dish"] not in ("라면", "프렌치토스트")] or pool
        if not used and not have and not m.get("by_day"):  # 첫 끼는 다른 끼와 재료가 겹치기 쉬운 것부터
            pool.sort(key=lambda c: -sum(bool(set(c["need"]) & set(o["need"])) for o in fits))
        out[i] = min(pool, key=score)
    return [_row(d, m) for d in out if d]


def slot_names(m: dict) -> list[str]:
    if m.get("by_day") and not m.get("days"):
        return ["첫째 날" if x == "첫" else f"{x}째 날" for x in _ORD][: m["meals"]]
    return m.get("days") or [f"{x} 번째 끼니" for x in ("첫", "두", "세", "네", "다섯", "여섯", "일곱")][: m["meals"]]


def slot_of(text: str, m: dict) -> int | None:
    """'두 번째 끼니는 …'·'수요일은 …' — 몇 번째 자리를 말하나."""
    if not m.get("meals"):
        return None
    if x := _NTH_DAY.search(text):
        name = f"{x['o'] or x['o2'] or _ORD[int(x['n']) - 1]}째 날" if (x["o2"] or "") != "마지막" and x["n"] != "0" else None
        if name and "째 날" in (m.get("days") or [""])[0]:  # 하루를 뺀 뒤에는 남은 날의 이름으로 찾는다
            return m["days"].index(name) if name in m["days"] else None
        i = {"첫": 0, "마지막": m["meals"] - 1}.get(x["o"] or x["o2"])
        i = i if i is not None else _ORD.index(x["o"]) if x["o"] else int(x["n"]) - 1
        return i if 0 <= i < m["meals"] else None
    if not (x := _SLOT.search(text)):
        return None
    if x["d"]:
        day = f"{x['d']}요일"
        return m["days"].index(day) if day in (m.get("days") or []) else None
    i = (
        m["meals"] - 1
        if x["l"]
        else {"첫": 0, "두": 1, "세": 2, "네": 3, "다섯": 4}.get(x["o"], int(x["o"]) - 1 if x["o"].isdigit() else 0)
    )
    return i if 0 <= i < m["meals"] else None


_OFF_DAY = re.compile(
    r"(?:약속|회식|외식|모임|출장|소풍|여행|급식|나가)\S*\s*(?:있|이|빼|잡|가|할|하|돼|라|어|$)|^\s*(?:저녁\S*\s*)?(?:빼|쉬|건너|제외|없애|안\s*(?:먹|해)|필요\s*없)"
)


def drop_day(text: str, m: dict) -> dict | None:
    """'수요일엔 약속 있어서 빼줘' — 그날만 뺀다. '수요일은 고기 빼고'는 재료 이야기라 받지 않는다."""
    i = slot_of(text, m) if m.get("by_day") and m.get("meals", 0) > 1 else None
    if i is None:
        return None
    x = _NTH_DAY.search(text) or _SLOT.search(text)
    rest = re.sub(r"^(?:에는|에|은|는|엔|만|을|를|날은?)\s*", " ", text[x.end() :])
    if not _OFF_DAY.search(rest) or "?" in text:
        return None
    names, now = slot_names(m), [r["dish"] for r in slots(m)]
    gone = names[i]
    out = dict(m, meals=m["meals"] - 1, days=[d for d in names if d != gone], slots=[d for j, d in enumerate(now) if j != i])
    out["fixed"] = list(out["slots"])
    for k in ("slot_note", "day_people"):
        if out.get(k):
            out[k] = {d: v for d, v in out[k].items() if d != gone}
    return out


def swap(text: str, m: dict) -> dict | None:
    """그 끼니만 바꾼다 — 나머지 끼니와 전체 조건은 그대로."""
    from app.services.chat import meal_talk

    i = slot_of(text, m)
    if i is None or not re.search(r"바꿔|바꾸|말고|다른|으로\s*해|걸로|(?:으로|로)\s*(?:요|좀)?\s*[.!~]*$", text):
        return None
    got = meal_talk.facts(text, m)
    local = {
        k: v
        for k, v in got.items()
        if k in ("mild", "soup", "skip", "no_greasy", "quick", "minutes", "cold", "flavor", "want_hot")
    }
    now = [r["dish"] for r in slots(m)]
    tmp = meal_talk.merge(dict(m, slots=[]), local)
    tmp.pop("slots", None)
    ok = [d for d in meal_talk.DISHES if meal_talk._fits(d, tmp) and _usable(d, tmp) and d["dish"] not in now]
    if m.get("by_day"):  # 콕 집어 말한 것이면 '특별한 날' 요리(연어구이 …)도 된다
        more = [
            d
            for d in meal_talk.DISHES
            if meal_talk._fits(d, dict(tmp, nice=True)) and _usable(d, tmp) and d["dish"] not in now
        ]
    else:
        more = ok
    flat = "".join(text.split())
    if named := [
        d for d in more if d["dish"] in flat or re.search(rf"{d['dish'][:2]}(?:으로|로)", flat) and len(d["dish"]) > 3
    ]:
        ok = named[:1]  # '셋째 날은 카레로' — 말한 요리 그대로
    elif x := _TO_KIND.search(text):
        kind = KINDS[{"육류": "고기", "해물": "해산물", "국수": "면"}.get(x["k"], x["k"])] | (
            {"연어"} if x["k"] in ("생선", "해산물", "해물") else set()
        )
        ok = [d for d in more if kind & set(d["need"]) and "밥" not in d["need"]] or [
            d for d in more if kind & set(d["need"])
        ]
    others = {x for j, r in enumerate(now) if j != i for d in meal_talk.DISHES if d["dish"] == r for x in d["need"]}
    ok.sort(key=lambda d: -len(set(d["need"]) & others))
    if not ok:
        return None
    now[i] = ok[0]["dish"]
    note = [x for x in meal_talk.lines(local) if x]
    return dict(
        m, slots=now, fixed=list(now), slot_note={**(m.get("slot_note") or {}), slot_names(m)[i]: " · ".join(note)}
    )


def need_of(rows: list[dict]) -> tuple[list[str], list[str]]:
    """(두 끼 넘게 쓰는 재료, 더 준비할 재료)."""
    count: dict[str, int] = {}
    for r in rows:
        for x in r["got"] + r["miss"]:
            count[x] = count.get(x, 0) + 1
    return [x for x, n in count.items() if n > 1], list(dict.fromkeys(x for r in rows for x in r["miss"]))


def plan_answer(m: dict, head: str) -> tuple[str, list[str], list[dict]]:
    from app.services.chat import meal_talk

    rows = slots(m)
    cond = " · ".join(meal_talk.lines(m))
    md = (
        head
        + f"**{m['meals']}{'일치' if m.get('by_day') else '끼'}** 식단을 짜 봤어요."
        + (f"\n지금 기억한 조건: {cond}" if cond else "")
        + "\n"
    )
    for i, (name, r) in enumerate(zip(slot_names(m), rows, strict=False), 1):
        extra = [f"{(m.get('day_people') or {})[name]}명"] if (m.get("day_people") or {}).get(name) else []
        extra += [m["slot_note"][name]] if (m.get("slot_note") or {}).get(name) else []
        md += f"\n{i}. **{name}** {r['dish']} — {meal_talk._why(r, m)}" + (f" ({' · '.join(extra)})" if extra else "")
    shared, buy = need_of(rows)
    if shared:
        md += f"\n\n**겹쳐 쓰는 재료**: {'·'.join(shared)}"
    elif m.get("share"):
        md += "\n\n말씀하신 조건으로는 겹쳐 쓰는 재료가 없는 식단이에요."
    if buy:
        md += f"\n**더 준비할 주재료**: {'·'.join(buy)} (양념은 뺐어요)"
    if m.get("by_day"):
        md += f"\n\n하루에 한 끼씩 골랐어요. 바꾸고 싶은 날만 '{slot_names(m)[min(1, len(rows) - 1)]}은 생선으로 바꿔줘'처럼 말씀해 주세요."
    else:
        md += "\n\n바꾸고 싶은 끼니만 '두 번째 끼니는 순한 걸로'처럼 말씀해 주세요. 상품은 아직 찾지 않았어요."
    md += meal_talk.money(m)
    if m.get("minutes"):
        md += (
            f" 조리 시간은 제가 확인한 숫자가 없어서, {m['minutes']}분 안에 되는지는 레시피 단계를 보고 판단해 주세요."
        )
    if not m.get("people"):
        md += " 몇 명이 드시는지도 알려 주세요."
    first = [PLAN_LIST] if m.get("by_day") else []
    return md, first + [f"{r['dish']}{meal_talk.ro(r['dish'])} 할게" for r in rows[: 3 - len(first)]], rows


PLAN_LIST = "이 식단으로 장보기 목록 만들어줘"
_TO_LIST = re.compile(r"장\s*보기|장\s*볼|살\s*(?:것|거)|재료\s*(?:목록|리스트)")


def to_list(text: str, state: dict) -> dict | None:
    """며칠치 식단을 보여 준 바로 뒤 '이걸로 장보기 목록 만들어줘' — 그 식단의 요리와 인원."""
    m, turns = state.get("meal") or {}, state.get("turns") or [{}]
    if not (m.get("by_day") and m.get("shown") and str((turns[-1] or {}).get("stage") or "").startswith("meal_")):
        return None
    t = " ".join((text or "").split())
    if len(t) > 40 or not _TO_LIST.search(t) or not re.search(r"목록|리스트|정리|만들|뽑|적어|묶", t):
        return None
    return {"dishes": list(m["shown"]), "people": m.get("people")}


def base_items(dish: str) -> list[dict]:
    """재료표도 AI 도 모르는 요리의 주재료 — 양은 모르니 비워 둔다."""
    from app.services.chat import meal_talk

    hit = next((d for d in meal_talk.DISHES if d["dish"] == dish), None)
    return [{"name": x, "amount": ""} for x in hit["need"]] if hit else []


def drop_one(m: dict) -> str | None:
    """'그중 하나를 빼야 한다면 어느 쪽?' — 정한 메인은 두고, 재료를 더 사야 하거나 불을 쓰는 곁들임부터."""
    rows = [_row(d, m) for d in SIDES if d["dish"] in (m.get("shown") or [])]
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: (len(r["miss"]), bool(r["tools"])))
    out, keep = rows[-1], rows[0]
    why = (f"{'·'.join(out['miss'])}{'을' if _bat(out['miss'][-1]) else '를'} 더 준비해야 하고" if len(out["miss"]) > len(keep["miss"])
           else f"{out['tools'][0]}을 써야 하고" if out["tools"] and not keep["tools"] else "나머지와 견줘 큰 차이는 없지만")  # fmt: skip
    keep_why = (
        f"**{keep['dish']}**{'은' if _bat(keep['dish']) else '는'} "
        + ("집에 있는 재료로 되고 " if not keep["miss"] else "")
        + ("불 없이 돼요" if not keep["tools"] else f"{keep['tools'][0]} 하나로 돼요")
    )
    head = f"**{m['main']}**{'은' if _bat(m['main']) else '는'} 그대로 두고, " if m.get("main") else ""
    return f"{head}하나를 뺀다면 **{out['dish']}** 쪽이에요. {why}, {keep_why}."


_ALLERGY = re.compile(r"알\s*(?:레르기|러지|레르지|러기)(?!\S{0,2}\s*(?:는\s*)?(?:없|아니))")


def allergy(text: str) -> str:
    """알레르기를 말하면 — 안전하다고 하지 않고 원재료명을 보라고 한다 (내용은 저장하지 않는다)."""
    if not _ALLERGY.search(text or ""):
        return ""
    return ("\n\n**알레르기**: 제가 고른 메뉴가 안전하다고 확인한 것은 아니에요. 젓갈·액젓·양념장에도 새우나 게가 들어갈 수 있으니, "
            "쓰실 재료와 양념의 **원재료명**을 꼭 확인해 주세요.")  # fmt: skip


def shop(m: dict) -> tuple[str, list[str]]:
    """'이 식단대로 장볼 건데 메인 재료만' — 무엇을 살지부터 정하고, 상품은 하나씩 찾는다."""
    from app.services.chat import meal_talk

    dishes = [d for d in [*meal_talk.DISHES, *SIDES] if d["dish"] in (m.get("shown") or [])]
    have = {*(m.get("have") or [])}
    buy = list(dict.fromkeys(x for d in dishes for x in d["need"] if x not in have))
    if not buy:
        return "이 메뉴의 주재료는 집에 있다고 하신 것으로 모두 돼요. 더 살 재료가 있으면 말씀해 주세요.", []
    md = f"이 메뉴대로면 살 **주재료**는 **{'·'.join(buy)}**이에요. 양념은 뺐어요."
    md += "\n\n아래에서 하나씩 누르시면 그 재료 상품을 찾아 드려요. 합계와 배송비가 예산 안인지는 상품을 골라 더해 봐야 알 수 있어서, 아직 맞는다고 말씀드리지 않을게요."
    return md, [f"{x} 찾아줘" for x in buy[:4]]


NO_CLAIM = (
    "네, 며칠까지 괜찮다고 단정하지 않을게요. 보관할 수 있는 기간은 재료 상태와 조리·식힘·냉장 상태에 따라 달라서 제가 확인할 수 없어요. "
    "재료 포장의 보관 방법과 기한을 따르시고, 냄새나 상태가 이상하면 드시지 마세요."
)


def split_day(m: dict) -> str:
    """'기본 조건과 내일만 예외인 것을 나눠 줘'."""
    from app.services.chat import meal_talk

    base = meal_talk.lines({k: v for k, v in m.items() if k != "except_day"})
    return ("**계속 적용할 조건**\n- " + ("\n- ".join(base) if base else "아직 없어요")
            + f"\n\n**{m['except_day']}만 예외**\n- 전날 미리 준비하지 않기")  # fmt: skip
