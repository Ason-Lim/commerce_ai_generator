"""끼니 짜는 대화 — 집에 있는 재료 · 쓸 수 있는 조리 도구 · 인원 · 시간을 기억해 메뉴를 정한다 (2026-12-21 저녁 시작).

무엇이 잘못됐나 (2026-12-21 네 세트 측정 '크게 빈 곳' 1번 · 식사 장면 73차례 중 3차례만 통과):
'오늘 저녁 뭐 해 먹지? 냉장고에 계란이랑 두부 있어'는 '식품 이름을 알려 주세요'로, '퇴근하고 20분 안에'는 '퇴근'을 상품으로 찾았다.
'세 명이 먹을 거야'는 '명이'(명이나물)를 찾았고, '전자레인지는 점검 중이라 못 써'는 상품 조건으로만 남았다.

설계 (상세: docs/claude/meal_talk_design_2026-12-21.md)
1. start(): 끼니를 정하자는 말 — '저녁 뭐 해 먹지', '도시락 뭐 싸지', '메뉴 짜 줘'. 레시피·상품을 콕 집은 말은 받지 않는다.
2. facts(): 한 말에서 사실만 읽는다 — 있는 재료 / 없는 재료 / 쓸 수 있는·없는 도구 / 인원(몇 명 · 한 명 더) /
   빨리(퇴근·N분 안) / 설거지 적게 / 미리 만들어 두기 / 불 없이. 절마다 '있다·없다'를 따로 본다.
3. 대화 동안 state['meal']에 쌓는다. 끼니 이야기 바로 뒤의 사실 말('손님 한 명 더 온대')은 메뉴를 다시 맞춘다.
4. menu(): 아래 표(사람이 정리한 흔한 가정식 · 필요한 재료와 도구)에서 있는 재료가 많이 겹치고, 못 쓰는 도구가 필요 없는 것을 3개.
   조리 시간·칼로리·영양 같은 숫자는 말하지 않는다 (근거 없음). '빨리'는 조리 단계가 적은 요리를 앞에 둘 뿐이다.
5. 고르면('1번으로 할게', '김치찌개로') 그 요리 레시피로 인원과 함께 넘긴다 — 기존 레시피 흐름이 분량을 맞춘다.
AI 호출 없음. 상품은 찾지 않는다 (사 달라는 말이 아니다).
"""

from __future__ import annotations

import re

# ── 표: 요리 · 꼭 있어야 할 재료 · 도구(하나만 있으면 됨, 빈 목록이면 불·도구 없이) · 성격 ───────────────────────────────
# 성격: quick(단계가 적은 편) · one_pot(그릇·도구 하나로 끝나는 편) · ahead(미리 만들어 두기 좋은 편) · no_fire(불 없이)
DISHES: list[dict] = [
    {"dish": "계란볶음밥", "need": ["계란", "밥"], "tools": ["팬"], "tags": {"quick", "one_pot"}},
    {"dish": "김치볶음밥", "need": ["김치", "밥"], "tools": ["팬"], "tags": {"quick", "one_pot"}},
    {"dish": "김치찌개", "need": ["김치"], "tools": ["냄비"], "tags": {"one_pot"}},
    {"dish": "된장찌개", "need": ["된장"], "tools": ["냄비"], "tags": {"one_pot"}},
    {"dish": "두부부침", "need": ["두부"], "tools": ["팬"], "tags": {"quick"}},
    {"dish": "두부조림", "need": ["두부"], "tools": ["팬", "냄비"], "tags": {"ahead"}},
    {"dish": "두부김치", "need": ["두부", "김치"], "tools": ["팬"], "tags": set()},
    {"dish": "계란말이", "need": ["계란"], "tools": ["팬"], "tags": {"quick", "ahead"}},
    {"dish": "계란찜", "need": ["계란"], "tools": ["전자레인지", "냄비"], "tags": {"quick", "one_pot"}},
    {"dish": "참치마요덮밥", "need": ["참치", "밥"], "tools": [], "tags": {"quick", "one_pot", "no_fire"}},
    {"dish": "주먹밥", "need": ["밥"], "tools": [], "tags": {"quick", "ahead", "no_fire"}},
    {"dish": "샌드위치", "need": ["식빵"], "tools": [], "tags": {"quick", "ahead", "no_fire"}},
    {"dish": "프렌치토스트", "need": ["식빵", "계란"], "tools": ["팬"], "tags": {"quick"}},
    {"dish": "라면", "need": ["라면"], "tools": ["냄비"], "tags": {"quick", "one_pot"}},
    {"dish": "떡볶이", "need": ["떡"], "tools": ["팬", "냄비"], "tags": {"one_pot"}},
    {"dish": "어묵볶음", "need": ["어묵"], "tools": ["팬"], "tags": {"quick", "ahead"}},
    {"dish": "소시지야채볶음", "need": ["소시지"], "tools": ["팬"], "tags": {"quick"}},
    {"dish": "감자조림", "need": ["감자"], "tools": ["냄비", "팬"], "tags": {"ahead"}},
    {"dish": "감자채볶음", "need": ["감자"], "tools": ["팬"], "tags": {"ahead"}},
    {"dish": "제육볶음", "need": ["돼지고기"], "tools": ["팬"], "tags": set()},
    {"dish": "닭볶음탕", "need": ["닭"], "tools": ["냄비"], "tags": {"one_pot"}},
    {"dish": "닭가슴살샐러드", "need": ["닭가슴살"], "tools": [], "tags": {"quick", "no_fire"}},
    {"dish": "만두", "need": ["만두"], "tools": ["에어프라이어", "팬", "냄비", "전자레인지"], "tags": {"quick", "one_pot"}},
    {"dish": "애호박전", "need": ["애호박"], "tools": ["팬"], "tags": set()},
    {"dish": "버섯볶음", "need": ["버섯"], "tools": ["팬"], "tags": {"quick", "ahead"}},
    {"dish": "스팸구이", "need": ["스팸"], "tools": ["팬", "에어프라이어"], "tags": {"quick"}},
]
# 재료 이름 — 표의 재료 + 흔한 냉장고 재료 (같은 말: '달걀'→계란, '햄'→스팸 …)
SAME = {"달걀": "계란", "계란": "계란", "햄": "스팸", "참치캔": "참치", "밥": "밥", "햇반": "밥", "즉석밥": "밥", "빵": "식빵",
        "식빵": "식빵", "떡볶이떡": "떡", "떡": "떡", "닭고기": "닭", "닭": "닭", "삼겹살": "돼지고기", "목살": "돼지고기",
        "앞다리살": "돼지고기", "돼지고기": "돼지고기", "어묵": "어묵", "오뎅": "어묵", "비엔나": "소시지", "소시지": "소시지",
        "소세지": "소시지"}
INGR = sorted({*SAME, *(n for d in DISHES for n in d["need"]),
               "양파", "대파", "파", "당근", "애호박", "버섯", "두부", "김치", "된장", "감자", "참치", "라면", "만두", "스팸",
               "김", "치즈", "우유", "고구마", "양배추", "콩나물", "시금치", "닭가슴살", "베이컨", "새우", "고등어"},
              key=lambda w: (-len(w), w))
TOOLS = {"전자레인지": "전자레인지", "레인지": "전자레인지", "에어프라이어": "에어프라이어", "에프": "에어프라이어",
         "오븐": "오븐", "프라이팬": "팬", "후라이팬": "팬", "팬": "팬", "냄비": "냄비", "밥솥": "밥솥",
         "가스레인지": "불", "가스": "불", "인덕션": "불", "화구": "불", "불": "불"}
FIRE = {"팬", "냄비"}       # 불(가스·인덕션)이 있어야 쓰는 도구

_START = re.compile(
    r"(?:아침|점심|저녁|야식|도시락|끼니|한\s*끼|반찬|밥)\S{0,4}\s*(?:은|는)?\s*"
    r"(?:뭐|뭘|무엇|메뉴|어떻게|차려|차릴|해\s*먹|만들어\s*먹|싸|쌀|준비|짜|정해|정하)"
    r"|(?:뭐|뭘)\s*(?:해\s*먹|만들어\s*먹|해\s*줄|차려)|메뉴\s*(?:좀\s*)?(?:짜|정해|정하|골라|같이)|식단\s*(?:좀\s*)?짜|끼니\s*(?:좀\s*)?(?:짜|정)"
)
_NOT_START = re.compile(r"레시피|만드는\s*(?:법|방법)|사고\s*싶|살래|사야|살\s*(?:것|거)|장\s*보|주문|구매|최저가|얼마|가격|상품|배송")
_CLAUSE = re.compile(r"[,.!?~·]|(?<=[가-힣])(?:고|는데|은데|지만|니까|라서|어서|이고)\s+")
_NEG = re.compile(r"없|떨어졌|다\s*썼|다\s*먹었|못\s*(?:써|쓰|씀|쓴)|안\s*(?:돼|되|써|쓰)|고장|점검|수리|빼고|말고|싫")
_POS = re.compile(r"있|남았|남아|생겼|쓸\s*수|써도|쓸게|사\s*왔|사\s*뒀")
_ONLY = re.compile(r"만\s*(?:있|써|쓸)")
_NUM = {"한": 1, "혼자": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
_PEOPLE = re.compile(r"(?:(?P<d>\d{1,2})|(?P<k>한|두|세|네|다섯|여섯|일곱|여덟))\s*(?:명|사람|식구)|(?P<solo>혼자|둘이서?|셋이서?)")
_MORE = re.compile(r"(?:(?P<d>\d{1,2})|(?P<k>한|두|세|네))\s*(?:명|사람)\S{0,2}\s*(?:더|추가)")
_LESS = re.compile(r"(?:(?P<d>\d{1,2})|(?P<k>한|두|세|네))\s*(?:명|사람)\S{0,2}\s*(?:빠|못\s*(?:와|온|오)|안\s*(?:와|온|오)|줄)")
_QUICK = re.compile(r"(?P<m>\d{1,3})\s*분\s*(?:안|이내|만에|컷|정도)|빨리|후다닥|간단|금방|퇴근|바빠|바쁘|시간\s*(?:없|이\s*없)")
_FEW = re.compile(r"설거지\S{0,3}\s*(?:적|줄|귀찮|싫|하기\s*싫|최소)|그릇\S{0,3}\s*(?:적|하나)|냄비\s*하나")
_AHEAD = re.compile(r"전날|미리|밤에\s*(?:준비|만들|해\s*두)|만들어\s*(?:두|놓)|해\s*(?:두|놓)고")
_NO_FIRE = re.compile(r"불\s*(?:없이|안\s*쓰|못\s*(?:써|쓰)|쓰기\s*싫|쓰지\s*않)")
MEALS = ("아침", "점심", "저녁", "야식", "도시락")


def _t(text: str) -> str:
    return " ".join((text or "").split())


def start(text: str) -> bool:
    """끼니를 정하자는 말. 제철 재료 한 끼 장보기(menu_plan: 생새우·굴 …)는 그쪽이 맡는다."""
    from app.services.recipe_chat import menu_plan

    t = _t(text)
    if not t or len(t) > 120 or not _START.search(t) or _NOT_START.search(t):
        return False
    if any(k in t for k in menu_plan.FALLBACK):
        return False
    # '참나물로 저녁 메뉴 뭐 해 먹지?' — 재료 하나를 주재료로 콕 집은 말(…로/으로)은 그 재료 한 끼 메뉴·장보기(menu_plan)가 맡는다
    for m in _MAIN.finditer(t):
        if m["w"] not in MEALS and m["w"] not in ("오늘", "내일", "간단히", "빨리", "같이", "뭐"):
            return False
    return True


_MAIN = re.compile(r"(?<![가-힣])(?P<w>[가-힣]{1,8}?)(?:으로|로)\s+(?:\S+\s+){0,2}(?:메뉴|뭐|뭘|식단|한\s*끼)")
_ASK_OTHER = re.compile(r"추천|찾아|골라|보여|레시피|만드는|사고|살래|주문|얼마|가격|차이|왜|뜨는")


def follow_facts(text: str, m: dict) -> dict | None:
    """끼니 이야기 바로 뒤의 사실 말 ('전자레인지는 점검 중이라 못 써', '손님 한 명 더 온대'). 다른 부탁이면 None."""
    t = _t(text)
    if not t or len(t) > 100 or _ASK_OTHER.search(t):
        return None
    got = facts(t, m)
    return got or None


def _people(t: str, now: int | None) -> tuple[int | None, str | None]:
    """(인원, 바뀐 방식). '한 명 더' — 처음 인원을 모르면 바꾸지 않는다."""
    for rx, sign in ((_MORE, 1), (_LESS, -1)):
        if m := rx.search(t):
            n = int(m["d"]) if m["d"] else _NUM[m["k"]]
            if now is None:
                return None, "unknown_base"
            return max(1, now + sign * n), "more" if sign > 0 else "less"
    if m := _PEOPLE.search(t):
        if m["solo"]:
            return {"혼": 1, "둘": 2, "셋": 3}[m["solo"][0]], "set"
        return (int(m["d"]) if m["d"] else _NUM[m["k"]]), "set"
    return None, None


def facts(text: str, now: dict | None = None) -> dict:
    """한 말에서 읽은 사실 — 빈 dict 이면 읽은 것이 없다."""
    t = _t(text)
    now = now or {}
    out: dict = {}
    for cl in [c for c in _CLAUSE.split(t) if c and c.strip()]:
        neg = bool(_NEG.search(cl))
        pos = bool(_POS.search(cl)) and not neg
        found = []
        rest = cl
        for w in INGR:      # 긴 이름부터 — '닭가슴살'을 '닭'으로 읽지 않게. 순서는 말한 순서대로
            if (i := rest.find(w)) >= 0:
                found.append((i, SAME.get(w, w)))
                rest = rest.replace(w, " " * len(w))
        names = list(dict.fromkeys(n for _i, n in sorted(found)))
        tools = []
        for w in sorted(TOOLS, key=lambda w: (-len(w), w)):
            if re.search(rf"(?<![가-힣]){w}", rest):
                tools.append(TOOLS[w])
                rest = rest.replace(w, " ")
        if names and (pos or neg or re.search(r"랑|이랑|하고|와|과", cl)):
            key = "lack" if neg else "have"
            out[key] = list(dict.fromkeys([*out.get(key, []), *names]))
        if tools:
            key = "no_tools" if neg else "tools"
            out[key] = list(dict.fromkeys([*out.get(key, []), *tools]))
            if _ONLY.search(cl) and not neg:
                out["only_tools"] = True
    n, how = _people(t, now.get("people"))
    if how:
        out["people_how"] = how
        if n:
            out["people"] = n
    if _QUICK.search(t):
        out["quick"] = True
        if mins := [int(x["m"]) for x in _QUICK.finditer(t) if x["m"]]:
            out["minutes"] = mins[0]
    if _FEW.search(t):
        out["few"] = True
    if _AHEAD.search(t):
        out["ahead"] = True
    if _NO_FIRE.search(t):
        out["no_tools"] = list(dict.fromkeys([*out.get("no_tools", []), "불"]))
    for meal in MEALS:
        if meal in t:
            out["meal"] = meal
            break
    return out


def merge(now: dict | None, got: dict) -> dict:
    """앞서 기억한 것에 이번 말을 더한다 — 있다고 했다가 없다고 하면 뒤의 말이 이긴다."""
    m = dict(now or {})
    for key, other in (("have", "lack"), ("lack", "have"), ("tools", "no_tools"), ("no_tools", "tools")):
        if got.get(key):
            m[key] = list(dict.fromkeys([*m.get(key, []), *got[key]]))
            m[other] = [x for x in m.get(other, []) if x not in got[key]]
    for key in ("people", "quick", "minutes", "few", "ahead", "meal", "only_tools"):
        if key in got:
            m[key] = got[key]
    return m


def _usable(d: dict, m: dict) -> bool:
    no = set(m.get("no_tools") or [])
    if "불" in no:
        no |= FIRE
    if m.get("only_tools"):     # '에어프라이어만 있어' — 말한 도구만
        allowed = set(m.get("tools") or [])
        return not d["tools"] or any(x in allowed for x in d["tools"])
    return not d["tools"] or any(x not in no for x in d["tools"])


def menu(m: dict, n: int = 3) -> list[dict]:
    """[{'dish','got','miss','tools','tags'}] — 있는 재료가 많이 겹치고 못 쓰는 도구가 필요 없는 것."""
    have, lack = set(m.get("have") or []), set(m.get("lack") or [])
    rows = []
    for i, d in enumerate(DISHES):
        if not _usable(d, m) or lack & set(d["need"]):
            continue
        got = [x for x in d["need"] if x in have]
        if have and not got:
            continue
        miss = [x for x in d["need"] if x not in have]
        score = len(got) * 10 - len(miss) * 4
        score += 3 * (bool(m.get("quick")) and "quick" in d["tags"])
        score += 3 * (bool(m.get("few")) and "one_pot" in d["tags"])
        score += 3 * (bool(m.get("ahead")) and "ahead" in d["tags"])
        if m.get("meal") == "도시락" and "ahead" in d["tags"]:
            score += 2
        rows.append((-score, i, {"dish": d["dish"], "got": got, "miss": miss, "tools": _tools_for(d, m), "tags": d["tags"]}))
    rows.sort(key=lambda r: r[:2])
    out, seen = [], set()
    for _s, _i, r in rows:      # 같은 재료만 쓰는 요리가 셋 다 되지 않게 — 겹치면 뒤로
        key = tuple(sorted(r["got"])) if r["got"] else r["dish"]
        if key in seen and len(rows) > n:
            continue
        seen.add(key)
        out.append(r)
        if len(out) == n:
            break
    return out


def _tools_for(d: dict, m: dict) -> list[str]:
    no = set(m.get("no_tools") or []) | (FIRE if "불" in (m.get("no_tools") or []) else set())
    return [x for x in d["tools"] if x not in no][:1]


def lines(m: dict) -> list[str]:
    """기억한 조건 — 말하지 않은 것은 적지 않는다."""
    out = []
    if m.get("meal"):
        out.append(m["meal"])
    if m.get("people"):
        out.append(f"{m['people']}명")
    if m.get("have"):
        out.append("있는 재료: " + "·".join(m["have"]))
    if m.get("lack"):
        out.append("없는 재료: " + "·".join(m["lack"]))
    if m.get("tools"):
        out.append(("쓸 도구: " if not m.get("only_tools") else "있는 도구는 ") + "·".join(m["tools"]) + ("만" if m.get("only_tools") else ""))
    if m.get("no_tools"):
        out.append("못 쓰는 것: " + "·".join("불(가스·인덕션)" if x == "불" else x for x in m["no_tools"]))
    if m.get("quick"):
        out.append(f"{m['minutes']}분 안쪽" if m.get("minutes") else "빨리")
    if m.get("few"):
        out.append("설거지 적게")
    if m.get("ahead"):
        out.append("미리 만들어 두기")
    return out


def _why(r: dict, m: dict) -> str:
    bits = []
    if r["got"]:
        bits.append("·".join(r["got"]) + " 있음")
    if r["miss"]:
        bits.append("·".join(r["miss"]) + "만 있으면 돼요" if m.get("have") else "·".join(r["miss"]) + " 필요")
    bits.append(f"{r['tools'][0]} 하나" if r["tools"] else "불·도구 없이")
    if m.get("few") and "one_pot" in r["tags"]:
        bits.append("설거지 적은 편")
    elif m.get("ahead") and "ahead" in r["tags"]:
        bits.append("미리 해 두기 좋은 편")
    elif m.get("quick") and "quick" in r["tags"]:
        bits.append("단계가 적은 편")
    return " · ".join(bits)


def ask_next(m: dict) -> str | None:
    """빠진 것 하나만 묻는다 — 재료 > 인원 > 도구 순."""
    if not m.get("have"):
        return "집에 있는 재료를 몇 가지 알려 주시면 그걸로 맞춰 볼게요 (예: 계란이랑 두부, 김치 있어)."
    if not m.get("people"):
        return "몇 명이 드시는지 알려 주시면 고른 요리 분량을 맞춰 드릴게요."
    if not (m.get("tools") or m.get("no_tools")):
        return "못 쓰는 조리 도구가 있으면 말씀해 주세요 (예: 전자레인지 고장, 불 없이)."
    return None


def answer(m: dict, changed: str | None = None) -> tuple[str, list[str], list[dict]]:
    rows = menu(m)
    meal = m.get("meal") or "끼니"
    head = {"more": f"네, **{m.get('people')}명**으로 바꿨어요. ", "less": f"네, **{m.get('people')}명**으로 줄였어요. ",
            "set": f"네, **{m.get('people')}명**으로 기억할게요. ", "facts": "네, 기억해 둘게요. ",
            "unknown_base": "처음 몇 명이었는지 몰라서 인원은 아직 바꾸지 않았어요. 모두 몇 명인지 알려 주세요. "}.get(changed or "", "")
    cond = lines(m)
    md = head + (f"**{meal}** 메뉴를 같이 정해 볼게요." if not changed else "") \
        + (f"\n지금 기억한 조건: {' · '.join(cond)}" if cond else "")
    if rows:
        md += "\n\n" + "\n".join(f"{i}. **{r['dish']}** — {_why(r, m)}" for i, r in enumerate(rows, 1))
        md += "\n\n하나 고르시면 " + (f"{m['people']}명 분량으로 " if m.get("people") else "") + "레시피를 이어 드릴게요."
        if m.get("minutes"):
            md += f" 조리 시간은 제가 확인한 숫자가 없어서, {m['minutes']}분 안에 되는지는 레시피 단계를 보고 판단해 주세요."
    else:
        md += "\n\n말씀하신 조건에 맞는 요리를 제 목록에서 찾지 못했어요. 다른 재료나 쓸 수 있는 도구를 알려 주시면 다시 맞춰 볼게요."
    if q := ask_next(m):
        md += "\n\n" + q
    chips = [f"{r['dish']}로 할게" for r in rows[:3]]
    return md, chips, rows


_PICK = re.compile(r"^(?:그럼\s*|음\s*|좋아\s*|오케이\s*)?(?:(?P<o>첫|두|세)\s*번째|(?P<n>[123])\s*번(?:째)?|(?P<w>[가-힣]{2,10}?))\s*"
                   r"(?:거|것|걸|게|메뉴)?\s*(?:로|으로|가|이|를|을)?\s*"
                   r"(?:할게|할게요|할래|할래요|하자|해\s*줘|해\s*주세요|먹을게|먹자|좋아|좋겠어|갈게|정했어|만들래)\s*[.!~]*$")


def pick(text: str, shown: list[str] | None) -> str | None:
    """보여 준 메뉴 중 고른 요리 — 번호나 이름."""
    if not shown:
        return None
    m = _PICK.match(_t(text))
    if not m:
        return None
    if m["o"] or m["n"]:
        i = {"첫": 0, "두": 1, "세": 2}.get(m["o"] or "", int(m["n"] or 0) - 1)
        return shown[i] if 0 <= i < len(shown) else None
    w = m["w"]
    return next((d for d in shown if w == d or (len(w) >= 2 and (w in d or d in w))), None)
