"""쇼핑 말을 검색어로 자르기 전에 읽기 (2026-12-16 질문 카드 12개를 실제 서버에 물어본 결과 — 맞음 0 · 일부 4 · 실패 8).

문장에서 낱말 하나만 검색어로 남겨 틀리던 말을 먼저 가른다. 답은 ChatService 가 만든다.
  - 넓은 말('소포장 제철 과일'·'지역 특산물 선물'·'제철 식재료로 가족 반찬') → 품목을 먼저 2~3개 제안하고 그 품목으로 찾기
  - 두 품목 비교('조생귤 vs 한라봉'·'한우·과일 세트 비교')                   → 둘 다 찾기
  - 먹을 사람만 말함('40대 주부인데 가족이랑 먹을 거야')                        → 검색하지 않고 앞 품목을 잇기
  - '2~3개 비교해 줘'                                                         → 방금 보여 준 상품끼리
품목 목록은 data/broad_picks.csv (출처 칸 포함). 나이·가구 유형은 추천에 쓰지 않는다 — 포장량·용도 같은 조건만 쓴다.
**아는 말로만 된 문장일 때만** 받는다: 모르는 낱말이 하나라도 남으면 None → 평소 경로.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from functools import lru_cache
from pathlib import Path

from app.services.commerce.asked_for import note_words, split as split_origin, wants_domestic

PATH = Path(__file__).resolve().parents[3] / "data" / "broad_picks.csv"
SHOW = 3  # 상품을 찾을 품목 수 (쿠팡 호출 3번)
SMALL_G = 2000  # '소포장' — 상품명 중량이 이 이하로 확인된 것만

ATTR = re.compile(r"무농약|유기농|무항생제|친환경")
_SMALL = re.compile(r"소포장|소량|적은\s*양|남김없이|남기지\s*않|한\s*번에\s*먹")
_SOFT = re.compile(r"부드러운|부드럽|말랑")
_SWEET = re.compile(r"당도|달콤|단맛|달달|(?<![가-힣])단(?=\s)|달고")
_GIFT = re.compile(r"선물")
_PREPPED = re.compile(r"손질")
_AIR = re.compile(r"에어\s*프라이어|에프")
_HOT = re.compile(r"핫한|유행|뜨는|인기")
_HEALTH = re.compile(r"기력|보양|원기|건강|몸보신|면역")
_MINUTES = re.compile(r"(\d{1,2})\s*분")
_DOMESTIC = re.compile(r"국내산|국산")
_LOCAL = re.compile(r"지역|산지|특산|별미")
_SEASON = re.compile(r"제철|겨울|연말")

# 넓은 말 → 묶음. 앞에 있는 것이 먼저 (밀키트 > 특산물 > …)
_GROUPS: tuple[tuple[str, re.Pattern], ...] = (
    ("밀키트", re.compile(r"(?:해산물|해물|수산물)\s*밀키트")),
    ("특산물", re.compile(r"(?:지역|향토|각\s*지역)?\s*(?:특산물|특산품)")),
    ("국거리", re.compile(r"국거리|국물\s*거리")),
    ("수산물", re.compile(r"수산물|해산물")),
    ("반찬", re.compile(r"반찬")),
    ("에어간식", re.compile(r"간식")),
    ("간식", re.compile(r"간식")),
    ("넓은간식", re.compile(r"간식")),
    ("과일", re.compile(r"과일")),
)
# 조건·상황·요청 말 — 이 말들을 모두 지우고 남는 낱말이 없어야 '넓은 말'로 본다
_KNOWN = re.compile(
    r"무농약|유기농|무항생제|친환경|소포장|소량|남김없이|당도|단맛|식감|달콤한|달달한|달고|단(?=\s)|부드러운|부드럽고|부드럽게|말랑한|"
    r"선물세트|선물용|선물|세트|손질된|손질|끝|에어\s*프라이어|에프|핫한|유행하는|유행|뜨는|인기\s*있는|인기|기력|보충|보양식|보양|원기|회복|"
    r"\d{1,2}\s*분\s*(?:만에|컷|안에|이내)?|국내산|국산|지역|산지\s*직송|산지|별미|제철|겨울철|겨울|연말|연초|새해|설날|설|명절|크리스마스|"
    r"이번\s*주말|이번\s*주|이번\s*달|지금|요즘|요새|오늘|내일|주말|저녁|점심|아침|퇴근\s*후|퇴근|외식|대신|집에서|즐기는|즐길|끓이는|끓일|끓여|"
    r"가족|아이들|아이|아기|부모님|어른|남편|아내|손님|친구|자취생|자취|혼자|혼밥|1인\s*가구|맞벌이|주부|직장인|어머니|아버지|엄마|아빠|시부모님|할머니|할아버지|"
    r"\d{1,2}0\s*대|\d{1,2}\s*명|감사|답례|품격\s*있는|고급|프리미엄|실속형|실속|가성비|저렴한|싼|이하|이내|정도|실패\s*없는|실패없는|믿을\s*만한|신선한|맛있는|맛있게|"
    r"좋은|좋아하는|괜찮은|높고|높은|많은|적은\s*양|적은|먹기|먹는|먹을|먹일|드실|드릴|줄|보낼|할|만들|사기|식재료|재료|음식|먹거리|거리|상품|제품|"
    r"그럼|그러면|그리고|혹시|추천|골라|찾아|알려|보여|소개|비교|부탁|뭐가|뭐야|뭐|무엇|어떤|있을까|있어|좀|더|것|거|걸|게|수|"
    r"해\s*주세요|해\s*줘|주세요|줘|줄래요?|해요|할까요?|이야|예요|인가요|까요|나요|요"
)
_PARTICLES = re.compile(
    r"^(?:도|은|는|이|가|을|를|와|과|랑|이랑|로|으로|에|에서|에게|한테|용|의|만|고|면|들|인데|라서|이라서|해)*$"
)
_NOT_SHOP = re.compile(r"레시피|만드는\s*법|끓이는\s*법|보관|효능|칼로리|왜|뭔가요|무슨\s*뜻|차이|맛집|식당|어디서|곳")


# 2026-12-24: '간식 추천해줘'가 '간식'이라는 낱말로 찾아 소시지와 핫도그만 나왔다 — 먹을 사람·때·유행을 말하지 않은 말만
_JUST_SNACK = re.compile(
    r"^(?:그럼|그러면|그냥|혹시|오늘|지금)?\s*(?:맛있는|맛난|괜찮은|좋은|먹을(?:\s*만한)?|집에서\s*먹을)?\s*간식(?:거리)?(?:을|를|은|이나|으로)?\s*"
    r"(?:좀|하나|몇\s*개|뭐가?|어떤\s*게|이하로|이하|안에서|안으로|정도로?|까지|괜찮은\s*거|좋은\s*거)*\s*"
    r"(?:추천|골라|찾아|보여|사고\s*싶|살래|있어|있을까|좋을까|좋아)[가-힣\s]*[?.!~]*$"
)
# 이름에 간식이 들어도 사람이 먹는 과자·견과·떡이 아닌 것
_NOT_SNACK = re.compile(r"강아지|애견|반려|고양이|애묘|햄스터|(?<![가-힣])펫|사료|떡볶이|떡국|조랭이|만들기|재료|(?:쿠키|케이크|케익|빵|머핀|호떡|와플|핫케이크|팬케이크|브라우니|도넛|스콘|베이킹)\s*믹스|믹스\s*가루|프리믹스|파우더|틀(?![가-힣])|수납|보관함|장난감")


def _no_money(t: str) -> str:
    from app.services.chat.budget import strip_budget

    t = re.sub(r"(?:예산|가격)(?:은|이)?", " ", strip_budget(t))
    return re.sub(r"^\s*(?:이하|이내|정도|안)?(?:으?로|에서|에)?\s+|(?<=간식)\s+으?로(?=\s)", " ", " " + " ".join(t.split())).strip()


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    if not PATH.exists():
        return ()
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(dict(r) for r in csv.DictReader(fh))


def _leftover(text: str, group_rx: re.Pattern) -> list[str]:
    """아는 말을 모두 지우고 남은 낱말 (조사만 남은 것은 뺀다)."""
    from app.services.chat.budget import strip_budget

    rest = group_rx.sub(" ", strip_budget(text))
    rest = re.sub(r"\d+\s*(?:만|천)?\s*원\s*대?", " ", rest)
    rest = _KNOWN.sub(" ", rest)
    return [w for w in re.split(r"[^가-힣A-Za-z0-9]+", rest) if w and not _PARTICLES.match(w)]


_WEIGHT = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kg|g)(?![A-Za-z])(?!\s*당)", re.IGNORECASE)


def more_cond(text: str) -> bool:
    """넓은 답 뒤에 조건만 덧붙인 말인가 — '3만원 이하요'·'1kg으로'·'무농약으로'·'소포장으로'."""
    t = " ".join((text or "").split())
    if not t or len(t) > 25 or _NOT_SHOP.search(t) or any(rx.search(t) for _g, rx in _GROUPS):
        return False
    from app.services.chat.budget import parse_budget

    has = (
        ATTR.search(t)
        or _SMALL.search(t)
        or _SOFT.search(t)
        or _SWEET.search(t)
        or _DOMESTIC.search(t)
        or _WEIGHT.search(t)
        or _GIFT.search(t)
        or parse_budget(t)
    )
    return bool(has) and not _leftover(
        re.sub(r"이하|이내|정도|안쪽|까지|으로|로", " ", _WEIGHT.sub(" ", t)), re.compile(r"(?!)")
    )


def broad(text: str, today: dt.date | None = None) -> dict | None:
    """{'group','rows','more','conds','attrs','small','gift','budget','notes'} 또는 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 90 or _NOT_SHOP.search(t):
        return None
    from app.services.chat import cheese_shelf

    if got := cheese_shelf.plan(t):      # 2026-12-27: '치즈 추천'·'까르보나라에 넣을 치즈 찾아줘'
        return got
    for group, rx in _GROUPS:
        if not rx.search(t):
            continue
        if group == "에어간식" and not _AIR.search(t):
            continue
        if group == "간식" and not (ATTR.search(t) or _SEASON.search(t)):
            continue
        if group == "넓은간식" and not _JUST_SNACK.match(_no_money(t)):
            continue
        if group == "반찬" and not re.search(r"재료|제철", t):  # '밑반찬 추천'은 반찬 상품을 찾는 말
            continue
        if group == "국거리" and not (_SEASON.search(t) or _MINUTES.search(t)):
            continue
        if group != "넓은간식" and _leftover(_WEIGHT.sub(" ", t), rx):      # 넓은간식은 _JUST_SNACK 이 문장 전체를 본다
            return None
        return _plan(t, group, (today or dt.date.today()).month)
    return None


def _plan(t: str, group: str, month: int) -> dict | None:
    from app.services.chat.budget import parse_budget

    rows = [r for r in _rows() if r["group"] == group and (not r["months"] or str(month) in r["months"].split("|"))]
    if group == "수산물" and _GIFT.search(t):  # 생굴 '선물세트'가 아니라 선물로 파는 수산물 품목
        rows = [r for r in _rows() if r["group"] == "특산물" and re.search(r"굴비|전복|김", r["name"])]
    attrs = list(dict.fromkeys(ATTR.findall(t)))
    soft, sweet, gift = bool(_SOFT.search(t)), bool(_SWEET.search(t)), bool(_GIFT.search(t))

    def tagged(r: dict, tag: str) -> bool:
        return tag in r["tags"].split("|")

    if group == "과일":
        if soft:
            rows = [r for r in rows if tagged(r, "부드러움")] or rows
        if sweet:
            rows = [r for r in rows if tagged(r, "단맛")] or rows
        if gift:
            rows = [r for r in rows if tagged(r, "선물")] or rows
    if group == "수산물" and _HEALTH.search(t):
        rows = [r for r in rows if tagged(r, "국물")] or rows
    if group == "국거리" and _PREPPED.search(t):
        rows = [r for r in rows if tagged(r, "손질")] or rows
    if not rows:
        return None
    budget = parse_budget(t)
    if budget and budget.get("none"):
        budget = None
    w = _WEIGHT.search(t)
    max_g = float(w.group(1)) * (1000 if w.group(2).lower() == "kg" else 1) if w else None
    small = bool(_SMALL.search(t))
    conds = (
        ([f"{budget['label']}"] if budget else [])
        + ([f"{w.group(0)} 이하 포장"] if w else [])
        + attrs
        + (["소포장"] if small else [])
        + (["국내산"] if wants_domestic(t) else [])
        + (["선물용"] if gift else [])
        + (["손질된 것"] if _PREPPED.search(t) else [])
        + (["부드러운 식감"] if soft else [])
        + (["단맛"] if sweet else [])
        + (["에어프라이어"] if group == "에어간식" else [])
    )
    notes = []
    if soft or sweet:
        notes.append(
            "부드러움·단맛은 품목의 일반적인 특성으로 골랐어요. 상품마다의 실제 맛은 확인하지 못해요 — 당도 숫자는 판매자 표기예요."
        )
    if _HEALTH.search(t):
        notes.append("기력 보충 같은 건강 효과는 말씀드리지 않아요. 따뜻하게 끓여 먹기 좋은 재료로 골랐어요.")
    if _HOT.search(t):
        notes.append("지금 유행하는 순위로 고른 것은 아니에요.")
    if m := _MINUTES.search(t):
        notes.append(
            f"{m.group(1)}분 안에 되는지는 크기·해동 상태·조리 도구에 따라 달라요. 속까지 익었는지 확인하고 드세요."
        )
    if group == "특산물" or (group == "에어간식" and _LOCAL.search(t)):
        notes.append("상품명의 지역 이름만으로 산지가 확인된 것은 아니에요. 판매처의 원산지 표시를 함께 확인해 주세요.")
    return {
        "group": group,
        "rows": rows[:SHOW],
        "more": rows[SHOW:],
        "conds": conds,
        "attrs": attrs,
        "small": small,
        "max_g": max_g,
        "gift": gift,
        "domestic": wants_domestic(t),
        "origin": {"unsure": [], "foreign": 0},
        "baby": bool(_BABY.search(t)),
        "budget": budget,
        "notes": notes,
        "season": bool(_SEASON.search(t)),
    }


def without(plan: dict | None) -> dict | None:
    """빼 달라고 한 식품이 이름인 종류는 제안하지 않는다 ('게는 빼줘' 뒤의 해산물 밀키트에서 꽃게탕, 2026-12-24). 남는 종류가 없으면 None."""
    from app.services.chat import out_say

    if not plan:
        return None
    rows = [r for r in [*plan["rows"], *plan["more"]] if not (out_say.barred(r["name"]) or out_say.barred(r["query"]))]
    return dict(plan, rows=rows[:SHOW], more=rows[SHOW:]) if rows else None


def query_of(row: dict, plan: dict) -> str:
    q = row["query"]
    if plan["attrs"]:
        q = f"{plan['attrs'][0]} {q}"
    elif plan["domestic"]:
        q = f"국내산 {q}"
    if plan["gift"] and "선물" not in q:
        q = f"{q} 선물세트"
    return q


# 품목 이름이 들어가도 그 식재료가 아닌 것 (감귤 주스·딸기 모종·굴소스 …)
PROCESSED = re.compile(
    r"주스|쥬스|음료|즙|잼|쨈|젤리|칩|과자|쿠키|초콜릿|사탕|캔디|분말|가루|모종|묘목|씨앗|종자|비누|향수|방향제|인형|장난감|"
    r"말랭이|통조림|식초|소스|시럽|타르트|케이크|모찌|빵|라떼|요거트|우유|아이스"
)
_BABY = re.compile(r"다짐|다진|곱게|이유식|베베|아기")       # 가족 반찬·국거리에 이유식용 다진 대구가 먼저 나왔다 (12-16 실제 서버)


def keep(cards: list[dict], row: dict, plan: dict) -> tuple[list[dict], str | None]:
    """조건에 맞는 상품만 (상품명·가격 기준). 남는 게 없으면 ([], 왜 없는지)."""
    from app.services.chat.budget import fits

    if plan["group"] == "치즈":
        from app.services.chat import cheese_shelf

        got = cheese_shelf.keep(cards, row)
    else:
        got = [
            c
            for c in cards
            if re.search(row["must"], c.get("title") or "")
            and (plan["group"] in ("밀키트", "넓은간식") or not PROCESSED.search(c.get("title") or ""))
        ]
    if plan["group"] == "넓은간식":
        from app.services.chat import snack_wide

        got = [c for c in got if not _NOT_SNACK.search(c.get("title") or "") and snack_wide.allowed(c.get("title") or "", plan)]
    if plan["group"] in ("반찬", "국거리", "수산물") and not plan["baby"]:
        got = [c for c in got if not _BABY.search(c.get("title") or "")]
    if not got:
        return [], "이번 검색에서 상품을 찾지 못했어요"
    if plan["attrs"]:
        got = [c for c in got if all(a in re.sub(r"\s+", "", c.get("title") or "") for a in plan["attrs"])]
        if not got:
            return [], f"상품명에 '{'·'.join(plan['attrs'])}' 표기가 있는 상품을 찾지 못했어요"
    if plan["gift"]:
        got = [c for c in got if re.search(r"선물|세트", c.get("title") or "")]
        if not got:
            return [], "선물용으로 표기된 상품을 찾지 못했어요"
    if cap := plan["max_g"] or (SMALL_G if plan["small"] else None):
        got = [c for c in got if c.get("weight_g") and c["weight_g"] <= cap]
        if not got:
            size = f"{cap / 1000:g}kg" if cap >= 1000 else f"{cap:g}g"
            return [], f"{size} 이하로 확인되는 포장을 찾지 못했어요"
    if plan["budget"]:
        got = [c for c in got if c.get("price") and fits(int(c["price"]), plan["budget"])]
        if not got:
            return [], f"{plan['budget']['label']} 상품을 찾지 못했어요"
    if plan["domestic"]:  # 국내산은 추천 자격 — 확인 필요·수입산은 plan["origin"] 에 따로 (2026-12-16).
        # 다른 조건(무농약·예산…)까지 맞는 상품만 확인 필요로 보이게 맨 끝에서 가른다
        parts = split_origin(got, row["name"])
        plan["origin"]["unsure"] += parts["unsure"]
        plan["origin"]["foreign"] += len(parts["foreign"])
        note_words(plan["origin"], parts)
        got = parts["keep"]
        if not got:
            return [], "상품명으로 국내산을 확인할 수 있는 상품을 찾지 못했어요"
    return got, None


def label(plan: dict) -> str:
    return {
        "과일": "과일",
        "수산물": "수산물",
        "반찬": "반찬 재료",
        "국거리": "국거리",
        "밀키트": "해산물 밀키트",
        "에어간식": "에어프라이어 간식",
        "간식": "간식",
        "넓은간식": "간식",
        "치즈": "치즈",
        "특산물": "지역 특산물",
    }[plan["group"]]


def intro(plan: dict) -> str:
    what = label(plan)
    if plan.get("only"):
        r = plan["rows"][0]
        return f"**{r['name']}** 쪽에서 {plan['budget']['label'] + ' ' if plan['budget'] else ''}상품을 골라 봤어요.\n\n- **{r['name']}** — {r['note']}"
    if plan.get("back"):
        lead = f"**{'·'.join(plan['back'])}**도 다시 넣어 **{'·'.join(r['name'] for r in plan['rows'])}** 쪽으로 골라 봤어요."
        return "\n".join([lead, ""] + [f"- **{r['name']}** — {r['note']}" for r in plan["rows"]])
    if plan["group"] == "치즈":
        from app.services.chat import cheese_shelf

        return cheese_shelf.intro(plan)
    lines = [
        f"**{what}**{_eun(what)} 종류가 많아서, 먼저 **{'·'.join(r['name'] for r in plan['rows'])}** 쪽으로 골라 봤어요.",
        "",
    ]
    return "\n".join(lines + [f"- **{r['name']}** — {r['note']}" for r in plan["rows"]])


def sources(plan: dict) -> str | None:
    src = list(dict.fromkeys(r["source"] for r in plan["rows"] if r.get("source")))
    return "품목 근거: " + " · ".join(src) if src else None


def _eun(word: str) -> str:
    ch = (word or " ")[-1]
    return "은" if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 else "는"


# ── 두 품목 비교 ─────────────────────────────────────────────────────────────────────────
_VS = re.compile(r"([가-힣A-Za-z]+)\s*(?:vs\.?|VS\.?|대)\s+([가-힣A-Za-z]+)")
_AND = re.compile(r"([가-힣]+?)(?:(?:이랑|랑|하고|와|과)\s+|\s*[·/]\s*)([가-힣]+)")
_TOPIC = re.compile(
    r"^(?:가격|값|당도|식감|맛|배송|배송비|중량|용량|단가|영양|칼로리|무게|크기|품질|향|색|원산지|등급|양|둘|이것|저것|그것|상품|제품|"
    r"이거|저거|그거|첫|두|세|가성비|성분|후기|리뷰|보관|조리|선물|가족|부모님|아이|친구|남편|아내|엄마|아빠|혼자)"
)
_TAIL = re.compile(r"(?:을|를|은|는|이랑|랑|중에서|중에|중|의)$")
_SETS = re.compile(r"선물\s*세트|세트")


def two(text: str) -> tuple[str, str] | None:
    """'조생귤 vs 한라봉 … 비교해 줘' → ('조생귤', '한라봉'). 비교를 부탁하는 말일 때만."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or "비교" not in t or re.search(r"레시피|만드는|관심|찜한|\d\s*번", t):
        return None
    for rx in (_VS, _AND):
        for m in rx.finditer(t):
            if rx is _AND and (m.start(1) > 0 and re.match(r"[가-힣]", t[m.start(1) - 1])):
                continue
            a, b = m.group(1), _TAIL.sub("", m.group(2)) or m.group(2)
            if _TOPIC.match(a) or _TOPIC.match(b) or a == b or not (_food(a) and _food(b)):
                continue
            sets = _SETS.search(t[m.end() : m.end() + 6]) or _SETS.search(b)
            if sets or _GIFT.search(t):
                return f"{_SETS.sub('', a).strip()} 선물세트", f"{_SETS.sub('', b).strip()} 선물세트"
            return a, b
    return None


_FOODS = re.compile(
    r"귤|감귤|밀감|봉$|향$|과일|사과|배$|딸기|포도|샤인|감$|곶감|멜론|수박|참외|복숭아|자두|키위|망고|바나나|오렌지|레몬|토마토|"
    r"한우|한돈|소고기|쇠고기|돼지|삼겹|목살|등심|안심|채끝|갈비|불고기|닭|오리|양고기|앞다리|뒷다리|항정|"
    r"굴$|굴비|전복|새우|오징어|문어|낙지|꽃게|대게|홍게|고등어|갈치|삼치|연어|참치|방어|광어|우럭|참돔|조기|명태|대구|멸치|김$|미역|"
    r"쌀|현미|잡곡|고구마|감자|양파|마늘|배추|무$|버섯|시금치|상추|김치|두부|계란|달걀|우유|치즈|요거트|버터|꿀|견과|호두|아몬드|잣|밤$|"
    r"라면|국수|파스타|만두|떡|빵|어묵|햄|소시지|커피|홍차|녹차|과메기|한과|홍삼|올리브유|참기름|들기름|간장|된장|고추장"
)


_FRUIT = re.compile(r"과일|사과|배(?![가-힣])|감귤|한라봉|천혜향|레드향|황금향|샤인|포도|딸기|멜론|곶감|망고")


def fits_side(title: str, name: str) -> bool:
    """두 품목 비교의 한쪽에 맞는 상품인가 (상품명 기준)."""
    core = re.sub(r"\s*선물세트$", "", name)
    gift = core != name
    if gift and not re.search(r"선물|세트", title):
        return False
    if core == "과일":
        return bool(_FRUIT.search(title)) and not PROCESSED.search(title)
    if not gift and PROCESSED.search(title) and not PROCESSED.search(core):
        return False
    row = fact_row(name)
    if row and core not in ("조생귤",):
        return bool(re.search(row["must"], title))
    if core == "조생귤":
        return bool(re.search(r"조생", title))
    return re.sub(r"\s+", "", core) in re.sub(r"\s+", "", title)


_MEAT = re.compile(r"삼겹|목살|앞다리|뒷다리|항정|갈비|등심|안심|채끝|한우|한돈|소고기|돼지|닭|오리")


def same_kind(a: str, b: str) -> bool:
    """100g당 값을 나란히 적어도 되는 짝인가 — 둘 다 고기이거나 둘 다 과일일 때만."""
    if "세트" in a or "세트" in b:
        return False
    return bool(
        (_MEAT.search(a) and _MEAT.search(b))
        or (fact_row(a) and fact_row(b) and fact_row(a)["group"] == fact_row(b)["group"] == "과일")
        or (_FRUIT.search(a) and _FRUIT.search(b))
    )


MEAT_SOUP = re.compile(
    r"(?:소고기|쇠고기|한우|돼지고기|한돈)\s*국거리|국거리\s*(?:용\s*)?(?:소고기|쇠고기|한우|돼지고기|한돈)"
)
MEAT_TITLE = re.compile(r"소고기|쇠고기|한우|육우|와규|돼지|한돈|양지|사태|목심|설도|앞다리|우둔|쇠|돈육|우육|정육")


def _food(word: str) -> bool:
    return bool(_FOODS.search(word or ""))


def fact_row(name: str) -> dict | None:
    """비교하는 품목의 한 줄 설명 (표에 있을 때만)."""
    core = re.sub(r"\s*선물세트$", "", name)
    return next((r for r in _rows() if r["group"] in ("과일", "수산물") and re.search(r["must"], core)), None)


def season_line(name: str, month: int) -> str | None:
    r = fact_row(name)
    if not r or not r["months"]:
        return None
    ms = [int(x) for x in r["months"].split("|")]
    span = f"{ms[0]}~{ms[-1]}월"
    return f"나오는 때 {span}" + ("" if month in ms else " (아직 본격적으로 나오기 전이거나 지난 때예요)")


# ── 먹을 사람만 말한 문장 · 보여 준 상품 비교 ────────────────────────────────────────────────
_WHO = re.compile(
    r"\d{1,2}0\s*대|주부|자취생|직장인|맞벌이|신혼|1인\s*가구|부모님|가족|식구|아이들|아이|남편|아내|엄마|아빠|어머니|아버지|혼자|둘이|친구|손님"
)
_WHO_REST = re.compile(
    r"저는|나는|제가|내가|우리|먹을\s*거(?:야|예요|에요|라서|거든요?)?|먹을\s*건데|먹으려고요?|먹어요?|먹을래요?|먹을|드실\s*거(?:예요|에요)?|드실|드려요|"
    r"드릴\s*거(?:야|예요|에요)?|줄\s*거(?:야|예요|에요)?|같이|함께|끼리|살아요?|사는|남성|여성|남자|여자|입니다|이에요|예요|이야|인데요?|인데|이고|여서|라서|이라서|거야|거예요|요"
)


def who_only(text: str) -> str | None:
    """'40대 주부인데 가족이랑 먹을 거야' → '가족'. 음식·요청 말이 섞이면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 40 or not (said := _WHO.findall(t)) or _food(re.sub(_WHO, " ", t)):
        return None
    if not re.search(r"먹|드실|드릴|드려|줄\s*거|인데|이에요|예요|이야|입니다|살아|라서", t):
        return None
    rest = _WHO_REST.sub(" ", _WHO.sub(" ", t))
    if [w for w in re.split(r"[^가-힣A-Za-z0-9]+", rest) if w and not _PARTICLES.match(w)]:
        return None
    eater = [w for w in said if not re.match(r"\d|주부|자취생|직장인|맞벌이|신혼|1인", w)]
    return eater[-1] if eater else "혼자" if re.search(r"자취|1인", t) else said[-1]


COMPARE_N = re.compile(
    r"^\s*(?:그럼\s*|그중\s*(?:에서?\s*)?|이\s*중\s*(?:에서?\s*)?)?(?:상품\s*)?(?:\d\s*[~∼-]\s*)?(\d|두|세|네)\s*(?:개|가지|종)\s*(?:정도\s*)?(?:만\s*)?"
    r"(?:상품\s*)?(?:을\s*|를\s*)?(?:비교|견줘|견주)(?:해|하)?\S*(?:\s*(?:줘|주세요|볼래|줄래요?))?\s*[.!?~]*\s*$"
)


def compare_n(text: str) -> int | None:
    m = COMPARE_N.match(text or "")
    if not m:
        return None
    n = {"두": 2, "세": 3, "네": 4}.get(m.group(1)) or int(m.group(1))
    return n if 2 <= n <= 5 else None
