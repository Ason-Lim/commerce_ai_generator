"""요청서 — 조건이 여럿이거나 마음을 말한 긴 부탁 (2026-12-17 사용자 승인 · claude/dialog_upgrade_plan_2026-12-17.md 1단계).

전에는 긴 문장을 낱말 하나('단백질'·'스트레스'·'유기농 쿠팡')로 줄여 검색하고 나머지 조건을 말없이 버렸다.
- 꼭 지킬 것(예산) · 되도록(영양·유기농·가격·입맛) · 상황(혼자·아이) · 부탁한 일(추천·비교)을 나눠 적는다.
- 다음 말은 새 검색이 아니라 요청서를 고치는 일로 읽는다 ('더 저렴한 대안'·'첨가물을 더 우선'·'컬리 제품만').
- 확인할 자료가 없는 조건(리뷰 수·영양 수치·첨가물·컬리 가격)은 지킨 척하지 않고 먼저 말한다.
- 꼭 지킬 조건을 확인하지 못했다고 마음대로 풀지 않는다 — 조건은 그대로 두고 '참고 후보'라고 말한다. 푸는 것은 손님만 (GPT 검토 12-17).
- 순위 점수는 만들지 않는다 — 판매처 순서에서 조건으로 거르고, 손님이 말한 표기가 있는 것만 앞에 둔다.
규칙으로만 읽는다 (AI 호출 없음). 품목은 data/brief_picks.csv.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from app.services.chat.budget import _man, fits, is_budget_answer, parse_budget, plain

PATH = Path(__file__).resolve().parents[3] / "data" / "brief_picks.csv"
SHOW = 3  # 상품을 찾을 품목 수
PER_ITEM = 2  # 품목마다 보여 줄 상품 수
MODEST_MAX = 20_000  # '너무 비싸지 않게' — 숫자를 말하지 않았을 때 우선 보는 상한 (가정임을 밝힌다)
SOLO_G = 1000  # 혼자 먹을 양 — 중량이 확인되면 이 이하만
OVER_RATIO = 1.5  # '조건을 조금 넘어요' 칸에 보일 가격 (상한의 1.5배까지)

GENERIC = re.compile(r"간식|음식|먹을\s*(?:거|것|만한)|먹거리|주전부리|디저트|야식|군것질|먹고\s*싶")
_NOT = re.compile(
    r"레시피|만드는\s*법|만들|끓이는\s*법|보관|효능|뭔가요|무슨\s*뜻|맛집|식당|알레르기\s*(?:있어도|괜찮)|선물|재료"
)
_MOOD = re.compile(
    r"위로|스트레스|힐링|지쳤|지친|지치|기분\s*전환|기분이?\s*(?:안|가라|꿀꿀|우울)|우울|울적|속상|힘든\s*하루|힘들었|고생한\s*나|나를\s*위한"
)
_NUTS = {
    "당": re.compile(r"(?<![가-힣A-Za-z0-9])당(?:류|분)?(?:이|은|을|도|\s)|저당|혈당|덜\s*단"),
    "단백질": re.compile(r"단백질|프로틴"),
    "칼로리": re.compile(r"칼로리|열량|저칼로리"),
    "나트륨": re.compile(r"나트륨|저염|덜\s*짠"),
}
_REVIEW = re.compile(r"(?:리뷰|후기|평점|별점)\s*(?:가|이|수)?\s*(?:(\d[\d,]*)\s*(?:개|건))?\s*(이상|많|좋|충분|높)?")
_ADD = re.compile(r"첨가물|무첨가|방부제|색소|합성\s*향")
_CERT = re.compile(r"유기농|무농약|무항생제|친환경")
_CHILD = re.compile(r"아이(?!스)|아기|유아|애들|어린이|초등|유치원")
_SOLO = re.compile(r"혼자|1\s*인분|일\s*인분|나\s*혼자|소량")
_MILD = re.compile(r"(?:맛이?|향이?)\s*(?:너무\s*)?(?:강하지|세지|자극적이지)\s*않|순한|담백|자극적이지\s*않|안\s*매운")
_CHEAP = re.compile(r"저렴|싸(?:면|고|게)|싼|가성비|부담\s*(?:없|되지|안)|비싸지\s*않")
_MODEST = re.compile(r"비싸지\s*않|부담\s*(?:없|되지|안)")
_NOVEL = re.compile(r"새로운|색다른|이색|특이한|안\s*먹어\s*본|새롭")
_SPECIAL = re.compile(r"특별")
_WARM = re.compile(r"따뜻|따끈|뜨끈|국물|든든")
_SWEET = re.compile(r"달콤|달달|단\s*(?:거|것|걸|쪽|음식)|디저트|케이크|초콜릿")
_SHIP = re.compile(r"배송비\s*(?:까지\s*)?(?:포함|합쳐|합해|더해)")
MALLS = {
    "컬리": re.compile(r"마켓\s*컬리|컬리"),
    "SSG닷컴": re.compile(r"SSG|쓱닷컴|쓱배송|이마트몰", re.I),
    "11번가": re.compile(r"11\s*번가"),
    "G마켓": re.compile(r"G\s*마켓|지마켓", re.I),
    "네이버쇼핑": re.compile(r"네이버(?:\s*쇼핑)?"),
}
_COMPARE = re.compile(r"비교|어디가|어디서|더\s*나은|더\s*싸|더\s*저렴|차이")
# 먹는 영양제·캡슐은 '위로가 되는 음식'이나 간식이 아니다 (운영 12-17: '스트레스' 검색에 보충제 구미)
_SUPPLEMENT = re.compile(
    r"영양제|보충제|캡슐|\d+\s*정(?![가-힣])|타블렛|테아닌|마그네슘|비타민\s*[A-Z]|멜라토닌|가바|GABA|건강기능", re.I
)
_NUT = re.compile(r"견과|아몬드|땅콩|피넛|호두|피스타치오|캐슈|마카다미아|헤이즐넛|피칸")
_PET = re.compile(r"강아지|고양이|반려|애견|펫|장난감|인형|모형|틀|몰드|향초|디퓨저|방향제")

# 상품명에 적힌 표기만 읽는다 (판매자 표기)
MARKS = {
    "당": re.compile(r"저당|무설탕|무가당|당류?\s*0|제로\s*슈거|슈가\s*프리|로우\s*슈거"),
    "단백질": re.compile(
        r"고단백|단백질\s*\d{1,2}(?:\.\d+)?\s*g|(?<![\d.])\d{1,2}(?:\.\d+)?\s*g\s*단백질(?!\s*(?:바|쉐이크|셰이크|음료|칩|쿠키|과자|스낵))"
    ),
    "칼로리": re.compile(r"저칼로리|\d+\s*kcal", re.I),
    "나트륨": re.compile(r"저염|무염|저나트륨"),
    "첨가물": re.compile(
        r"무첨가|첨가물\s*(?:0|없|NO|무)|(?:과일|고구마|쌀|사과|원물)\s*100\s*%|100\s*%\s*(?:과일|고구마|쌀|사과|원물)"
    ),
    "아이": re.compile(r"아기|유아|어린이|키즈|베베|아이"),
}
_VALUE = {
    "단백질": (
        re.compile(
            r"단백질\s*(\d{1,2}(?:\.\d+)?)\s*g|(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*g\s*단백질(?!\s*(?:바|쉐이크|셰이크|음료|칩|쿠키|과자|스낵))"
        ),
        "g",
    ),
    "당": (re.compile(r"당류?\s*(\d+(?:\.\d+)?)\s*g"), "g"),
    "칼로리": (re.compile(r"(\d+(?:\.\d+)?)\s*kcal", re.I), "kcal"),
    "나트륨": (re.compile(r"나트륨\s*(\d+(?:\.\d+)?)\s*mg"), "mg"),
}


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    with PATH.open(encoding="utf-8", newline="") as fh:
        return tuple(csv.DictReader(fh))


def mall_of(text: str) -> str | None:
    return next((m for m, rx in MALLS.items() if rx.search(text or "")), None)


def nutrients(text: str) -> list[str]:
    t = _PER.sub(" ", text or "")  # '100g당 단백질'의 '당'은 당류가 아니다
    return [k for k, rx in _NUTS.items() if rx.search(t)]


_OUT = re.compile(
    # 2026-12-19 시험 PDF 8: '초콜릿 없는 간식'을 초콜릿으로 찾았다 — '없는'·'뺀'·'빠진'도 뺄 말
    r"(?P<w>[가-힣A-Za-z]{2,10}?)(?:은|는|이|가|도|을|를)?\s*(?:제외(?:하고|해서|로|한)?|빼고|뺀|빠진|말고|없이|없는|안\s*(?:들어간|들어가는|들어|든))(?=\s|[,.]|$)"
)
_NOT_HOT = re.compile(r"맵지\s*(?:는|도)?\s*(?:않|말)|덜\s*맵|안\s*맵")
# 2026-12-18 보류 세트 N02: '견과 들어간 애들은 치워줘'
_OUT_HAS = re.compile(
    r"(?P<w>[가-힣A-Za-z]{2,8}?)(?:이|가)?\s*(?:들어간|들어\s*있는|든|섞인|포함된)\s*(?:거|것|건|걸|애들?|놈들?|제품|상품)\S*\s*"
    r"(?:은|는|들은)?\s*(?:(?:다|싹|전부|모두|무조건|절대|아예|꼭)\s*)*(?:치워|빼|뺀|없애|제외|거르)"
)


def excluded(text: str) -> list[str]:
    """'초콜릿 제외로'·'너무 맵지 않게' → 뺄 것."""
    out = [m["w"] for m in _OUT_HAS.finditer(text or "")] + [
        m["w"]
        for m in _OUT.finditer(text or "")
        if m["w"] not in ("그거", "이거", "저거", "그것", "이것", "조건", "리뷰", "가격", "배송비", "필요", "상관", "걱정", "부담", "문제", "관계")
    ]
    return out + (["매운 것"] if _NOT_HOT.search(text or "") else [])


def read(text: str) -> dict | None:
    """긴 부탁 → 요청서. 조건이 하나뿐이거나 품목 이름을 바로 말한 문장이면 None (평소 쇼핑)."""
    t = " ".join((text or "").split())
    if not t or len(t) > 400 or not (GENERIC.search(t) or _MEAL.search(t)) or _NOT.search(t):
        return None
    foods, feel = _feel(t)
    nuts, cert = nutrients(t), list(dict.fromkeys(_CERT.findall(t)))
    review = _REVIEW.search(t)
    review = review if review and (review.group(1) or review.group(2)) else None
    mood, child, add, mall = bool(_MOOD.search(t)), bool(_CHILD.search(t)), bool(_ADD.search(t)), mall_of(t)
    budget = parse_budget(t)
    budget = None if not budget or budget.get("none") else budget
    avoid = excluded(t)
    n = (
        len(nuts)
        + len(cert)
        + len(avoid)
        + sum(map(bool, (review, add, mall, budget, _MILD.search(t), _CHEAP.search(t))))
    )
    order = _order(t, nuts)
    if mood:
        want = "위로"
    elif child and n >= 2:
        want = "아이간식"
    elif nuts and (
        n >= 2 or order or re.search(r"(?:높|많|적|낮)은\s*(?:간식|주전부리)", t)
    ):  # '단백질 높은 간식' — '단백질'을 검색하지 않는다
        want = "영양간식"
    elif (review or avoid) and n >= 2 and re.search(r"간식|주전부리|군것질", t):
        want = "간식"
    elif feel:  # '바삭하고 짭짤한 간식 5천 원 이하로 찾아줘' — 조건이 충분하면 되묻지 않고 찾는다
        want = "한끼" if _MEAL.search(t) else "간식"
    else:
        return None
    modest = bool(_MODEST.search(t)) and not budget
    return {
        "want": want,
        "ask": t[:200],
        "budget": {k: v for k, v in budget.items() if k != "span"} if budget else None,
        "modest": modest,
        "cheap": bool(_CHEAP.search(t)) and not modest,
        "nuts": nuts,
        "cert": cert,
        "add": add,
        "mild": bool(_MILD.search(t)),
        "review": (f"리뷰 {review.group(1)}개 이상" if review.group(1) else "리뷰 많은 것") if review else None,
        "solo": bool(_SOLO.search(t)),
        "child": child,
        "mood": mood,
        "taste": "든든"
        if _WARM.search(t) and not _SWEET.search(t)
        else "달콤"
        if _SWEET.search(t) and not _WARM.search(t)
        else None,
        "novel": bool(_NOVEL.search(t)),
        "soup": mood and "국물" in t,
        "hot": mood
        and bool(re.search(r"뜨(?:고|는)|유행|인기|핫한|대세", t)),  # '위로가 되는 음식으로 뭐가 뜨고 있어?'
        "picks": None,
        "coupang": "쿠팡" in t and not mall,
        "mall": mall if mall and (_COMPARE.search(t) or "쿠팡" not in t) else None,
        "ship": bool(_SHIP.search(t)),
        "cuts": [],
        "first": [],
        "below": None,
        "avoid": avoid,
        "order": order,
        "foods": foods if want in ("간식", "한끼") else [],
        "feel": feel if want in ("간식", "한끼") else [],
    }


_MEAL = re.compile(r"한\s*끼|끼니|식사")


def _feel(t: str) -> tuple[list[str], list[str]]:
    """(맛·식감에 맞는 음식들, 손님이 말한 맛·식감) — 간식·한 끼를 찾아 달라는 말이고 음식 이름이 따로 없을 때만."""
    from app.services.chat import guess

    if not re.search(r"간식|주전부리|군것질", t) and not _MEAL.search(t):
        return [], []
    if not re.search(r"찾아|추천|골라|보여|사고\s*싶|살래", t) or not guess.only_taste_and_conds(t):
        return [], []
    foods, feel = guess.for_brief(t, bool(_MEAL.search(t)))
    return (foods[:6], feel) if foods and feel else ([], [])


def _food_rows(names: list[str]) -> list[dict]:
    from app.services.chat import guess

    by = {f["name"]: f for f in guess.foods()}
    return [
        {
            "group": "맛",
            "name": f["name"],
            "query": f["query"],
            "must": f["must"],
            "tags": "|".join(f["contains"]),
            "note": "말씀하신 맛과 식감에서 떠올린 음식이에요.",
        }
        for n in names
        if (f := by.get(n))
    ]


def _order(t: str, nuts: list[str]) -> dict | None:
    """'100g당 단백질 높은 순으로' → {'nut': '단백질', 'high': True}."""
    m = re.search(r"(높은|많은|낮은|적은)\s*순", t)
    return {"nut": nuts[0], "high": m.group(1) in ("높은", "많은")} if m and nuts else None


def rows(b: dict) -> list[dict]:
    """이 요청서로 찾을 품목들 — '견과 빼고'·'매운 건 빼고'라고 한 것은 다시 권하지 않는다 (2026-12-17 평가 L05)."""
    from app.services.chat import followup

    return [
        r for r in _picked(b) if not any(followup.mentions(w, f"{r['name']} {r['note']}") for w in b.get("avoid") or [])
    ][:SHOW]


def _picked(b: dict) -> list[dict]:
    if b.get("picks"):  # 요즘 많이 찾는 것으로 골라 둔 품목
        return [r for n in b["picks"] for r in _rows() if r["name"] == n and r["group"].endswith("지금")]
    if b["want"] == "위로":
        new = "새로움" if b["novel"] else ""
        if b["taste"]:
            soup = b.get("soup") and b["taste"] == "든든"  # '국물 쪽으로' 뒤의 '더 특별하게' — 국물은 그대로
            return [r for r in _rows() if r["group"] == b["taste"] + new and (not soup or "국물" in r["tags"])]
        warm = [r for r in _rows() if r["group"] == "든든" + new]  # 아직 고르지 않았으면 두 갈래에서 하나씩
        sweet = [r for r in _rows() if r["group"] == "달콤" + new]
        return warm[:1] + sweet[:1]
    got = (
        _food_rows(b["foods"])
        if b.get("foods")
        else [r for r in _rows() if r["group"] == (b.get("group") or b["want"])]
    )
    if b.get("care"):  # 알레르기를 말한 대화 — 견과류를 먼저 권하지 않는다
        got = [r for r in got if "견과" not in r["name"] + r["tags"]]
    if b["want"] == "영양간식":  # 말한 영양 조건에 많이 맞는 품목부터 (일반 특성 — 상품마다의 수치는 아님)
        got = [r for r in got if set(r["tags"].split("|")) & set(b["nuts"])] or got
        got.sort(key=lambda r: -len(set(r["tags"].split("|")) & set(b["nuts"])))
    return got


def query_of(row: dict, b: dict) -> str:
    q = row["query"]
    if b["cert"]:
        q = f"{b['cert'][0]} {q}"
    elif "첨가물" in b["first"]:
        q = f"무첨가 {q}"
    return q


def limit(b: dict) -> dict | None:
    if b["budget"]:
        return b["budget"]
    return {"min": None, "max": MODEST_MAX, "label": "2만원 이하(가정)"} if b["modest"] else None


def wanted_marks(b: dict) -> list[str]:
    out = list(b["nuts"]) + (["첨가물"] if b["add"] else []) + (["아이"] if b["child"] else [])
    return [m for m in b["first"] if m in MARKS] + [m for m in out if m not in b["first"]]


def marks(title: str, b: dict) -> list[tuple[str, str]]:
    """[(조건, 상품명에 적힌 말)]"""
    return [(k, m.group(0)) for k in wanted_marks(b) if (m := MARKS[k].search(title or ""))]


def sift(cards: list[dict], row: dict, b: dict) -> dict:
    """{'fit','unsure','over'} — 조건에 맞음 / 유기농 등 표기가 없어 확인 필요 / 값이 조금 넘음."""
    from app.services.chat import followup
    from app.services.commerce import nutrition
    from app.services.commerce.nonfood import is_non_food_category, is_tableware

    out: dict[str, list] = {"fit": [], "unsure": [], "over": []}
    cap = limit(b)
    for c in cards:
        title = c.get("title") or ""
        price = c.get("price") or 0
        if b.get("care") and _NUT.search(title):
            continue
        if any(followup.mentions(w, title) for w in b.get("avoid") or []):
            continue
        if not re.search(row["must"], title) or _SUPPLEMENT.search(title) or _PET.search(title):
            continue
        if is_non_food_category(c.get("category")) or is_tableware(title) or not price:
            continue
        if b["solo"] and (c.get("weight_g") or 0) > SOLO_G:
            continue
        if b["below"] and price >= b["below"]:
            continue
        fact = nutrition.find(title)  # 식약처 자료 — 이름이 모두 맞을 때만, 100g당
        cut = [cut_state(title, k, fact) for k in b["cuts"]]
        if "불일치" in cut:
            continue
        if cap and not fits(int(price), cap):
            if cap.get("max") and cap["max"] < price <= cap["max"] * OVER_RATIO:
                over = int(price - cap["max"])
                out["over"].append(
                    dict(
                        c,
                        role=None,
                        role_label=None,
                        reason=None,
                        why=[{"text": f"말씀하신 상한보다 {over:,}원 비싸요", "basis": "calc"}],
                    )
                )
            continue
        if b["ship"] and cap and not c.get("free_shipping") and c.get("shipping_fee") is None:
            out["unsure"].append(
                dict(
                    c,
                    role=None,
                    role_label=None,
                    reason=None,
                    why=[{"text": "배송비를 확인하지 못해 포함 금액이 조건에 맞는지 몰라요", "basis": "note"}],
                )
            )
            continue
        if b["ship"] and cap and not fits(int(price + (c.get("shipping_fee") or 0)), cap):
            continue
        flat = re.sub(r"\s+", "", title)
        if b["cert"] and not all(x in flat for x in b["cert"]):
            out["unsure"].append(
                dict(
                    c,
                    role=None,
                    role_label=None,
                    reason=None,
                    why=[{"text": f"상품명에 '{'·'.join(b['cert'])}' 표기가 없어요", "basis": "note"}],
                )
            )
            continue
        got = marks(title, b)
        why = [{"text": f"상품명에 '{w}' 표기 (판매자 표기)", "basis": "title"} for _k, w in got]
        if b["cert"]:
            why.insert(
                0, {"text": f"상품명에 '{'·'.join(b['cert'])}' 표기 (인증 여부는 판매처에서 확인)", "basis": "title"}
            )
        ask = list(dict.fromkeys(b["nuts"] + [k["nut"] for k in b["cuts"]]))
        sweet = False
        if fact and ask and (line := nutrition.line(title, ask)):
            sweet = "당" in ask and fact["sugar"] >= nutrition.LOW_SUGAR
            why.insert(0, {"text": line + (" — 당류가 낮은 편은 아니에요" if sweet else ""), "basis": "official"})
        out["fit"].append(
            dict(c, role=None, role_label=None, reason=None, why=why, _marks=[k for k, _w in got], _sweet=sweet)
        )
    order = wanted_marks(b)
    if b["first"]:  # 손님이 앞세운 조건의 표기가 있는 것 먼저
        out["fit"].sort(key=lambda c: min([order.index(k) for k in c["_marks"]] or [99]))
    elif b["cheap"]:
        out["fit"].sort(key=lambda c: c["price"])
    else:
        out["fit"].sort(key=lambda c: -len(c["_marks"]))
    out["fit"].sort(key=lambda c: c["_sweet"])  # 당이 적은 것을 찾는데 당류가 5g 이상으로 확인된 것은 뒤로
    out["fit"] = [{k: v for k, v in c.items() if k not in ("_marks", "_sweet")} for c in out["fit"]]
    return out


def _meets(v: float, cut: dict) -> bool:
    return {"이하": v <= cut["n"], "미만": v < cut["n"], "이상": v >= cut["n"], "넘는": v > cut["n"]}[cut["op"]]


def cut_state(title: str, cut: dict, fact: dict | None = None) -> str:
    """'당 5g 이하' — 식약처 자료(100g당)나 상품명 수치로 충족·불일치, 수치가 없으면 미확인 (0 으로 보지 않는다)."""
    from app.services.commerce import nutrition

    if fact and not cut.get("serv") and (v := fact[nutrition.FIELD[cut["nut"]][0]]) is not None:
        return "충족" if _meets(v, cut) else "불일치"
    m = _VALUE[cut["nut"]][0].search(title or "")
    if not m:
        return "미확인"
    return "충족" if _meets(float(next(g for g in m.groups() if g)), cut) else "불일치"


def cut_name(cut: dict) -> str:
    return f"{cut['nut']} {cut['n']:g}{_VALUE[cut['nut']][1]} {cut['op']}" + (
        "(한 번 먹는 양)" if cut.get("serv") else ""
    )


def unverified(b: dict) -> list[str]:
    """손님이 꼭 지켜 달라고 했지만 우리가 확인할 수 없는 조건 — 풀지 않고 참고 후보로 보여 준다."""
    return ([b["review"]] if b["review"] else []) + [cut_name(c) for c in b["cuts"]]


# ── 다음 말 — 요청서를 고친다 ────────────────────────────────────────────────────────
_SORT = re.compile(r"(높은|낮은|적은|많은)\s*순|(?:가장|제일)\s*(높은|낮은|적은|많은)")
_CUT = re.compile(r"(\d+(?:\.\d+)?)\s*(g|그램|kcal|칼로리|mg)\s*(이하|미만|이상|넘는)", re.I)
# '더 싼 것보다 덜 손대는 게 우선' — 값이 먼저가 아니라는 말을 값 낮은 순으로 받지 않는다 (2026-12-22)
NOT_CHEAPER = re.compile(
    r"(?:싼|저렴한|낮은\s*가격)\s*(?:거|것|게|쪽|걸)?\S{0,2}\s*(?:보다|말고|아니라)|(?:싼|저렴한)\s*(?:게|거|것)\S{0,2}\s*(?:중요하지\s*않|다가?\s*아니)"
)
_CHEAPER = re.compile(
    r"(?:더|조금|좀)\s*(?:더\s*)?(?:저렴|싼|싸|낮은\s*가격)|저렴한\s*(?:대안|버전|쪽)|가성비\s*(?:좋은|버전|로)"
    # 2026-12-18 보류 세트 M10: '부담되네 값이'
    r"|(?:값|가격)\S{0,2}\s*(?:좀\s*)?부담|부담\S{0,3}\s*(?:값|가격)|^(?:너무\s*)?비싸(?:네|다|요|ㄴ데|군)?[.!?~]*$"
)
_ROOMY = re.compile(r"양(?:은|이)?\s*(?:좀\s*|조금\s*|약간\s*)?(?:많아도|넉넉해도|커도)\s*(?:괜찮|돼|상관)")
_CHEAPEST = re.compile(r"(?:제일|가장)\s*(?:저렴|싼|싸)")
_BIG = re.compile(
    r"(?:큰\s*(?:봉지|포장|거|것|건)|대용량)\S*\s*(?:너무\s*)?(?:싫|말고|빼|부담|안\s)|소포장|작은\s*(?:봉지|포장)"
)
_CHANGE = re.compile(r"바꿔|바꾸|말고|느낌|다른|걸로|쪽으로|추천|보여")
_FIRST = re.compile(r"우선|먼저|중요|중심|위주")
_DROP = re.compile(
    r"취소|빼\s*(?:도|줘|고|주세요)|상관\s*없|안\s*봐도|내가\s*(?:볼|확인|직접)|제가\s*(?:볼|확인|직접)|풀어|필요\s*없|(?:아니어도|없어도|아니라도)"
)
_UNDO = re.compile(
    r"방금\s*(?:변경|바꾼|한|조건)\S*\s*(?:\S+\s*)?(?:취소|돌려|되돌)|되돌려|아까\s*(?:걸로|대로|조건)|방금\s*(?:전|말)\S*\s*(?:취소|돌려)|이전\s*(?:조건|걸)로|원래\s*(?:조건|대로)"
    # 2026-12-19 시험 PDF 8: '아니, 방금 건 취소.'
    r"|(?:방금|아까)\s*(?:건|거|것|그거)\s*(?:은|는)?\s*(?:취소|없던\s*걸로|무를게|무르자)"
)
_DROP_WORDS = (
    ("review", re.compile(r"리뷰|후기|평점")),
    ("cert", _CERT),
    ("add", _ADD),
    ("mild", re.compile(r"순한|담백|자극")),
    ("budget", re.compile(r"가격|예산|금액")),
    ("solo", re.compile(r"1\s*인분|혼자|분량")),
    ("ship", re.compile(r"배송비")),
)
_PER = re.compile(r"100\s*(?:g|그램|ml)\s*(?:당|기준)?", re.I)
_SERV = re.compile(r"(?:한|1)\s*(?:번|회)\s*(?:에\s*)?(?:먹는|분량|섭취|제공)|1\s*회|한\s*(?:개|봉|봉지)\s*(?:당|기준)")
_AGE = re.compile(r"(\d{1,2})\s*(살|세|개월)")


def active(state: dict) -> dict | None:
    """지금 보던 상품이 이 요청서의 결과일 때만."""
    b = (state or {}).get("brief")
    seen = (state or {}).get("seen") or []
    stage = ((state.get("turns") or [{}])[-1] or {}).get("stage") or ""
    if not b or state.get("mode") != "shopping":
        return None
    return (
        b
        if stage.startswith("brief")
        or (seen and seen[-1].get("query") in (b.get("label"), f"{b.get('label')} (확인 필요)"))
        else None
    )


_BACK = re.compile(
    r"(?P<w>[가-힣A-Za-z]{2,10}?)(?:은|는|이|가|도|을|를)?\s*(?:다시\s*)?(?:포함|넣어|넣고|들어가도|있어도|괜찮|돼|풀어)"
)
_NSORT = re.compile(r"정렬|순서|순으로")


def follow(text: str, state: dict) -> dict | None:
    """요청서를 고치는 말 (_follow) + 뺀 것 다시 넣기 · 맵지 않게 · 처음 정렬 기준 (2026-12-17 시험 PDF 2·3·5)."""
    t, b = " ".join((text or "").split()), active(state)
    if b and t and len(t) <= 70:
        from app.services.chat import followup

        avoid = b.get("avoid") or []
        if avoid and not excluded(t) and (m := _BACK.search(t)):
            back = [w for w in avoid if followup.mentions(w, m["w"]) or m["w"] in w]
            if back:
                return {
                    "kind": "change",
                    "set": {"avoid": [w for w in avoid if w not in back]},
                    "say": f"**{'·'.join(back)}**{'을' if _bat(back[-1]) else '를'} 다시 넣어도 되는 것으로 바꿨어요",
                }
        if _NSORT.search(t) and (nuts := nutrients(t)) and not _SORT.search(t):
            order = b.get("order") if (b.get("order") or {}).get("nut") == nuts[0] else None
            high = order["high"] if order else nuts[0] == "단백질"
            return {"kind": "nsort", "nut": nuts[0], "high": high, "order": True}
    step = _follow(text, state)
    if b and _NOT_HOT.search(t) and "매운 것" not in (b.get("avoid") or []):
        more = [*(b.get("avoid") or []), "매운 것"]
        if step is None and len(t) <= 40:
            return {"kind": "change", "set": {"avoid": more}, "say": "**매운 것**을 빼고 다시 골랐어요"}
        if step and step["kind"] == "change":
            step = dict(step, set=dict(step["set"], avoid=more))
    return step


def _follow(text: str, state: dict) -> dict | None:
    """{'kind': 'nsort'|'ncut'|'mall'|'change'|'cheaper_shown'|'novel_shown'|'age', …} 또는 None."""
    from app.services.chat import followup, shown_ask

    t = " ".join((text or "").split())
    shown = shown_ask.base(state)
    b = active(state)
    if not t or len(t) > 70 or not (shown or b):
        return None
    if (
        read(t) is not None
    ):  # 조건을 갖춘 새 부탁 — 앞 주제에 이어 붙이지 않는다 (운영 12-17: 아이 간식 질문에 크림스프)
        return None
    if b:
        if _UNDO.search(t) and not re.search(r"손대지|냅두|놔두|그대로|건드리지|바꾸지", t):
            return {"kind": "undo"}
        # 2026-12-19 시험 PDF 8: '대신 양은 좀 많아도 괜찮아' — 혼자 드실 용도는 두고, 작은 구성만 고집하지 않는다 (큰 포장을 앞세우지는 않음)
        if _ROOMY.search(t) and len(t) <= 30:
            return {
                "kind": "change",
                "set": {"solo": False, "roomy": True, "alone": bool(b.get("solo") or b.get("alone"))},
                "say": "양이 조금 **넉넉한 구성도** 함께 볼게요. 큰 포장을 먼저 고르지는 않아요",
            }
        if edit := _drop(t, b):
            return edit
        if _SHIP.search(t):
            bud = parse_budget(t)
            cap = (
                {"min": None, "max": _won(t), "soft": False, "label": f"{_man(_won(t))} 이하"}
                if bud and _won(t)
                else b["budget"]
            )
            return {
                "kind": "change",
                "set": {"ship": True, "budget": cap, "modest": b["modest"] and not cap},
                "say": "가격을 **배송비 포함 금액**으로 바꿔 봤어요",
            }
    bare = re.sub(r"그대로\s*(?:두고|하고)|나머지는?", " ", re.sub(r"까지는?\s*(?:괜찮아|돼|가능)\S*", "까지", t))
    change = re.search(r"(?:예산|가격|금액)\S*\s.*(?:바꿔|바꿀|올려|올릴|늘려|늘릴|낮춰|낮출|줄여|줄일|변경|수정)", t) or re.search(
        r"(?:돈|예산)(?:은|는|이)?\s.*(?:쓸\s*수|쓸게|쓸래|쓸\s*거|낼\s*수|괜찮|가능)|까지\s*(?:쓸|낼)\s*(?:수|게|래)", t
    )  # 2026-12-18 보류 세트 N02: '돈은 만팔천원까지 쓸 수 있을 듯'
    if b and (is_budget_answer(t) or is_budget_answer(bare) or change) and (bud := parse_budget(t)):
        new = None if bud.get("none") else {k: v for k, v in bud.items() if k != "span"}
        if change and new and new.get("soft") and (w := _won(t)):  # '예산만 2만 원으로' — 앞처럼 상한으로
            new = {"min": None, "max": w, "soft": False, "label": f"{_man(w)} 이하"}
        return {
            "kind": "change",
            "set": {"budget": new, "modest": False, "below": None},
            "say": f"예산을 **{new['label']}**로 바꿨어요" if new else "예산 조건을 풀었어요",
        }
    if followup.parse(t):
        return None
    if b and (more := _add(t, b)):
        return more
    nuts = nutrients(t) or (["칼로리"] if re.search(r"kcal", t, re.I) else [])
    if b and not nuts and (b["nuts"] or b["cuts"]):  # '100g 기준으로 높은 순' — 앞서 말한 영양소
        last = b["cuts"][-1]["nut"] if b["cuts"] else b["nuts"][0]
        if _SERV.search(t) and re.search(r"기준|양", t):
            return {"kind": "basis", "nut": last}
        if re.search(r"(?:높|많|낮|적)은\s*순", t):
            nuts = [last]
            t = f"{last} " + _PER.sub(" ", t)
    if shown and nuts and (m := _CUT.search(t)):
        return {"kind": "ncut", "nut": nuts[0], "n": float(m.group(1)), "unit": m.group(2), "op": m.group(3)}
    if shown and nuts and (m := _SORT.search(t)):
        return {
            "kind": "nsort",
            "nut": nuts[0],
            "high": (m.group(1) or m.group(2)) in ("높은", "많은"),
            "order": bool(re.search(r"순|정렬", t)),
        }
    if (mall := mall_of(t)) and re.search(r"만|에서|제품|상품|비교|더\s*(?:싸|저렴|나은)|어때|가격", t):
        return {
            "kind": "mall",
            "mall": mall,
            "only": bool(re.search(r"만(?:으로|\s|$)|제품만|상품만", t)),
            "item": named_food(t),
        }
    if b:
        if _FIRST.search(t):
            first = [
                k
                for k, rx in (
                    ("첨가물", _ADD),
                    ("아이", re.compile(r"아이|입맛|취향")),
                    ("단백질", _NUTS["단백질"]),
                    ("당", _NUTS["당"]),
                    ("칼로리", _NUTS["칼로리"]),
                )
                if rx.search(t)
            ]
            if first or re.search(r"가격|저렴|싼", t):
                name = {
                    "첨가물": "첨가물이 적은 쪽",
                    "아이": "아이 입맛",
                    "단백질": "단백질",
                    "당": "낮은 당",
                    "칼로리": "낮은 칼로리",
                }
                say = "·".join(name[k] for k in first) or "가격"
                return {
                    "kind": "change",
                    "set": {"first": first, "cheap": not first, "add": b["add"] or "첨가물" in first},
                    "say": f"**{say}**{'을' if _bat(say) else '를'} 앞세워 다시 골랐어요",
                }
        kept = re.sub(r"^.*?말고", " ", t)  # '단 거 말고 뜨끈한 거'
        if b["want"] == "위로" and (bool(_WARM.search(kept)) != bool(_SWEET.search(kept))):
            taste = "든든" if _WARM.search(kept) else "달콤"
            return {
                "kind": "change",
                "set": {"taste": taste, "below": None, "picks": None, "soup": "국물" in t},
                "say": "**달콤한 쪽**으로 좁혔어요"
                if taste != "든든"
                else f"**따뜻한 국물{'이 있는 음식' if '국물' in t else '과 든든한 음식'}**으로 좁혔어요"
                if "국물" in t
                else "**따뜻하고 든든한 쪽**으로 좁혔어요",
            }
        if b["child"] and (m := _AGE.search(t)) and len(t) <= 25:
            return {"kind": "age", "n": int(m.group(1)), "unit": m.group(2)}
    if b and _CHEAPEST.search(t) and len(t) <= 25:
        return {
            "kind": "change",
            "set": {"cheap": True, "modest": b["modest"]},
            "say": "**표시 상품가가 낮은 것부터** 다시 놓았어요. 배송비는 따로 확인해 주세요",
        }
    if b and _BIG.search(t) and len(t) <= 30:
        return {"kind": "change", "set": {"solo": True}, "say": "용량이 **1kg을 넘는 포장**은 빼고 다시 골랐어요"}
    if _CHEAPER.search(t) and not GENERIC.search(t) and not NOT_CHEAPER.search(t):
        return {"kind": "cheaper"} if b else {"kind": "cheaper_shown"}
    if (_NOVEL.search(t) or _SPECIAL.search(t)) and _CHANGE.search(t) and not re.search(r"찾아\s*줘", t):
        if b and b["want"] == "위로":
            return {
                "kind": "change",
                "set": {"novel": True, "below": None, "picks": None},
                "say": "**평소와 다른 새로운 쪽**으로 바꿨어요",
            }
        return {"kind": "novel_shown"}
    return None


# 조건만 덧붙인 말인지 — 조건 말과 군말을 지우고 남는 것이 없어야 한다 ('쿠팡에서 1만 원 이하, 리뷰 200개 이상으로')
_COUPANG = re.compile(r"쿠팡\s*(?:에서|으로|것만|상품만|만)?")
_FILL = re.compile(
    r"그리고|그럼|그러면|조건(?:을|은|으로)?|추가(?:해|로)?|맞는|중에서?|상품|제품|간식|음식|걸로|것만|거로|것|거|만|(?:이면|였으면|었으면|으면|면)|"
    r"골라|찾아|보여|추천|알려|바꿔|다시|해\s*줘|해\s*주세요|줘|주세요|좋겠어|좋아|좋을|싶어|부탁(?:해|드려)?|하고|이고|이면서|인|으로|로|에서|"
    r"은|는|이|가|도|을|를|요|더|좀|꼭|[\s.,!~?]"
)


def _rest(t: str) -> str:
    bud = parse_budget(t)
    if bud and bud.get("span"):
        t = t[: bud["span"][0]] + " " + t[bud["span"][1] :]
    for rx in (_REVIEW, _COUPANG, _CERT, _ADD, _MILD, _CHEAP, _SOLO, *_NUTS.values()):
        t = rx.sub(" ", t)
    return _FILL.sub(
        "", re.sub(r"적(?:고|게|은|었)|낮(?:고|게|은|았)|높(?:고|게|은|았)|많(?:고|은|이)|이상|이하", " ", t)
    )


_MALL_WORD = re.compile(  # 한 글자 말은 넣지 않는다 — '만두'·'수박'·'해물'·'쪽파'를 지우지 않게
    r"(?:비교|가격|어디|어때|어떤|나은|나아|싼|싸|저렴|차이|구매|상품|제품|물건|이거|그거|이것|그것|배송|쿠팡|간식|음식|조건|같은|똑같은|파는|있는|말고|대신|"
    r"알려|보여|추천|골라|찾아|해줘|해주|줘|주세요|바꿔|다시|기준|검색|얼마|사고|사는|사도|싶|가능|괜찮|좋은|좋을|직접|그럼|그러면|중에서|중에|더나은).*"
)


def named_food(t: str) -> str | None:
    """판매처를 물으면서 말한 식품 이름 — '사과를 쿠팡이랑 컬리 비교해 줘' → '사과' (앞 주제에 이어 붙이지 않는다)."""
    for rx in MALLS.values():
        t = rx.sub(" ", t)
    for w in re.split(r"[\s.,!?~]+", t):
        w = re.sub(r"(?:이랑|하고|에서|으로|은|는|을|를|도|이|가|의|와|랑|로)$", "", w) if len(w) > 2 else w
        if len(w) >= 2 and re.fullmatch(r"[가-힣]+", w) and not _MALL_WORD.fullmatch(w):
            if re.fullmatch(r"(?:이랑|하고|에서|으로|까지|에서는|에서도|쇼핑|닷컴)", w):
                continue
            return w
    return None


def only_conds(t: str) -> dict | None:
    """조건만 말한 짧은 말 → {'budget','review','coupang','cert','nuts','add','mild','cheap','solo'} 중 말한 것."""
    t = " ".join((t or "").split())
    if not t or len(t) > 70 or _rest(t):
        return None
    bud, rv = parse_budget(t), _REVIEW.search(t)
    out: dict = {}
    if bud and not bud.get("none"):
        out["budget"] = {k: v for k, v in bud.items() if k != "span"}
    if rv and (rv.group(1) or rv.group(2)):
        out["review"] = f"리뷰 {rv.group(1)}개 이상" if rv.group(1) else "리뷰 많은 것"
    if _COUPANG.search(t):
        out["coupang"] = True
    if cert := list(dict.fromkeys(_CERT.findall(t))):
        out["cert"] = cert
    if nuts := nutrients(t):
        out["nuts"] = nuts
    out |= {k: True for k, rx in (("add", _ADD), ("mild", _MILD), ("solo", _SOLO), ("cheap", _CHEAP)) if rx.search(t)}
    return out or None


def _add(t: str, b: dict) -> dict | None:
    """말한 조건을 요청서에 더한다 — 나머지는 그대로."""
    if _SORT.search(t) or _CUT.search(t) or _CHEAPER.search(t) or _FIRST.search(t) or not (got := only_conds(t)):
        return None
    if set(got) == {"cheap"}:
        return None
    if "budget" in got:
        got |= {"modest": False, "below": None}
    for k in ("nuts", "cert"):
        if k in got:
            got[k] = list(dict.fromkeys(b[k] + got[k]))
    new = [c for c in conds(dict(b, **got)) if c not in conds(b)]
    said = " · ".join(c.removesuffix(" (확인 필요)") for c in new)
    return {
        "kind": "change",
        "set": got,
        "say": f"**{said}** 조건을 더해 다시 골랐어요" if new else "말씀하신 조건은 이미 넣어 두었어요",
    }


def _won(t: str) -> int | None:
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(만|천)?\s*원", plain(t))
    return int(float(m.group(1).replace(",", "")) * {"만": 10_000, "천": 1_000, None: 1}[m.group(2)]) if m else None


def _drop(t: str, b: dict) -> dict | None:
    """'리뷰는 내가 볼게'·'방금 당 조건만 취소해 줘' — 말한 조건만 푼다."""
    if not _DROP.search(t):
        return None
    nuts = nutrients(t)
    if nuts and (hit := [c for c in b["cuts"] if c["nut"] in nuts]):
        return {
            "kind": "change",
            "set": {"cuts": [c for c in b["cuts"] if c not in hit]},
            "say": f"**{'·'.join(cut_name(c) for c in hit)}** 조건만 풀었어요",
        }
    change: dict = {}
    names = []
    for key, rx in _DROP_WORDS:
        if rx.search(t) and (b[key] or (key == "budget" and limit(b))):
            names.append(
                {
                    "review": b["review"],
                    "cert": "·".join(b["cert"]),
                    "add": "첨가물",
                    "mild": "순한 맛",
                    "budget": "가격",
                    "solo": "혼자 먹을 양",
                    "ship": "배송비 포함",
                }[key]
            )
            change[key] = [] if key == "cert" else False if key in ("add", "mild", "solo", "ship") else None
            if key == "budget":
                change["modest"] = False
    if nuts and (keep := [n for n in b["nuts"] if n not in nuts]) != b["nuts"]:
        names += [n for n in b["nuts"] if n in nuts]
        change["nuts"] = keep
    return {"kind": "change", "set": change, "say": f"**{'·'.join(names)}** 조건을 풀었어요"} if change else None


def _bat(w: str) -> bool:
    c = ord((w or " ")[-1]) - 0xAC00
    return 0 <= c < 11172 and c % 28 != 0


# ── 답 ──────────────────────────────────────────────────────────────────────────────
def conds(b: dict) -> list[str]:
    cap = limit(b)
    nut = {"당": "당 적게", "단백질": "단백질 높게", "칼로리": "칼로리 낮게", "나트륨": "나트륨 낮게"}
    return (
        (["쿠팡"] if b["coupang"] else [])
        + ([cap["label"] + (" (배송비 포함)" if b["ship"] else "")] if cap else [])
        + ([f"{b['below']:,}원보다 싸게"] if b["below"] else [])
        + [nut[n] for n in b["nuts"]]
        + b["cert"]
        + (["첨가물 적게"] if b["add"] else [])
        + [f for f in b.get("feel") or [] if not (f == "순한" and b["mild"])]
        + (["담백한 맛" if "담백" in (b.get("ask") or "") else "순한 맛"] if b["mild"] else [])
        + (["가격 낮게"] if b["cheap"] else [])
        + (["혼자 먹을 양"] if b["solo"] else [])
        + (["혼자 드실 용도"] if b.get("alone") and not b["solo"] else [])
        + (["양은 조금 넉넉해도 괜찮음"] if b.get("roomy") else [])
        + (["아이 간식"] if b["child"] else [])
        + (["국물"] if b.get("soup") else [])
        + (["새로운 느낌"] if b["novel"] else [])
        + [f"{w} 빼고" for w in b.get("avoid") or []]
        + (["요즘 많이 찾는 것"] if b.get("picks") else [])
        + [f"{x} (확인 필요)" for x in unverified(b)]
    )


def label(b: dict) -> str:
    base = {
        "위로": "기분 좋은 한 끼·디저트",
        "영양간식": "영양 조건 간식",
        "아이간식": "아이 간식",
        "간식": "간식",
        "한끼": "한 끼",
    }[b["want"]]
    if b.get("feel"):
        base = f"{'·'.join(b['feel'])} {base}"
    if b["want"] == "위로" and b["taste"]:
        base = "따뜻하고 든든한 음식" if b["taste"] == "든든" else "달콤한 디저트"
    return f"새로운 느낌의 {base}" if b["novel"] else base


def intro(b: dict, say: str | None, clash: str | None = None) -> str:
    """clash: 실제로 받은 상품에서 조건끼리 부딪힌 것이 확인됐을 때만 넘긴다."""
    return _intro(b, say) + (f" {clash}" if clash else "")


def reference(b: dict) -> str | None:
    """확인하지 못한 꼭 지킬 조건이 있으면 — 조건에 맞는 상품이라고 부르지 않는다."""
    miss = unverified(b)
    return (
        f"**{'·'.join(miss)}**인지는 확인하지 못했어요. 아래는 나머지 조건으로 고른 **참고 후보**예요."
        if miss
        else None
    )


def clash_md(b: dict, fit: list[dict], unsure: list[dict]) -> str | None:
    """유기농과 낮은 가격 — 이번에 받은 상품에서 표기 상품이 실제로 더 비쌀 때만."""
    if not (b["cert"] and (b["cheap"] or b["modest"])) or not fit or not unsure:
        return None
    a, u = min(c["price"] for c in fit), min(c["price"] for c in unsure)
    what = "·".join(b["cert"])
    return (
        f"이번에 찾은 상품에서는 {what} 표기가 있는 쪽이 더 비쌌어요({a:,}원부터, 표기 없는 쪽은 {u:,}원부터). {what} 표기를 먼저 지켰어요."
        if a > u
        else None
    )


def _intro(b: dict, say: str | None) -> str:
    if say:  # 조건 이름은 바로 위 '지금 조건' 줄에 있다 — 글에서 되풀이하지 않는다
        return f"{say}. " + ("" if "되돌렸" in say or not conds(b) else "다른 조건은 그대로예요.")
    if b.get("picks"):
        return (
            "많이 지치셨나 봐요. 요즘 많이 찾는 음식 가운데 편하게 드실 만한 **"
            + " · ".join(r["name"] for r in rows(b))
            + "** 쪽으로 골라 봤어요."
        )
    if b["want"] == "위로":
        head = "많이 지치셨나 봐요. 오늘은 편하게 맛있는 걸 드셔도 좋겠어요. "
        if b["taste"]:
            return head + f"말씀하신 대로 **{label(b)}** 쪽에서 골라 봤어요."
        return head + "**따뜻하고 든든한 쪽**과 **달콤한 쪽**에서 하나씩 골라 봤어요. 어느 쪽이 더 당기세요?"
    if b["cert"] and (b["cheap"] or b["modest"]):
        return f"상품명에 **{'·'.join(b['cert'])}** 표기가 있는 것만 두고, 그 안에서 값이 낮은 것부터 봤어요."
    if b["want"] in ("영양간식", "간식", "한끼"):
        return f"말씀하신 조건에 가까운 {'한 끼' if b['want'] == '한끼' else '간식'} **{' · '.join(r['name'] for r in rows(b))}** 쪽에서 골랐어요."
    return f"아이 간식으로 **{' · '.join(r['name'] for r in rows(b))}** 쪽에서 골랐어요."


def limits_md(b: dict, cards: list[dict] = ()) -> str | None:
    """지키지 못했거나 확인하지 못한 조건 — 빠짐없이. cards: 보여 주는 상품 (영양 자료가 있는 것은 그렇다고 말한다)."""
    from app.services.commerce import nutrition

    known = [c for c in cards if nutrition.find(c.get("title"))] if b["nuts"] or b["cuts"] else []
    out = []
    if b["review"]:
        out.append(
            f"**{b['review']}** — 리뷰 수는 저희가 받는 상품 정보에 없어요. 직접 보시겠다면 '리뷰는 내가 볼게'라고 말씀해 주세요."
        )
    if b["cuts"]:
        out.append(
            f"**{'·'.join(cut_name(c) for c in b['cuts'])}** — 식약처 자료나 상품명에 수치가 있는 것만 가릴 수 있어요. 나머지는 포장에서 봐 주세요."
        )
    if b["nuts"]:
        out.append(
            f"**{'·'.join(b['nuts'])}** — {len(cards)}개 중 {len(known)}개는 식약처 자료에 같은 제품이 있어 100g당 수치를 적었어요. "
            "나머지는 확인하지 못해 품목의 일반적인 특성으로 골랐어요."
            if known and len(known) < len(cards)
            else f"**{'·'.join(b['nuts'])}** — 식약처 자료에서 같은 제품을 찾아 100g당 수치를 적었어요. 최근에 배합이 바뀌었을 수 있어요."
            if known
            else f"**{'·'.join(b['nuts'])}** — 이 상품들의 영양 수치는 확인하지 못했어요. 품목의 일반적인 특성과 상품명 표기로만 골랐어요."
        )
    if b.get("feel"):
        out.append(
            f"**{'·'.join(b['feel'])}** — 음식 종류의 일반적인 특성으로 골랐어요. 상품마다 실제 맛과 식감은 확인하지 못했어요."
        )
    if b["add"]:
        out.append("**첨가물** — 적은지 확인할 자료가 없어요. 원재료명에서 피하고 싶은 성분이 있는지 봐 주세요.")
    if b["mild"] or (b["child"] and "아이" in b["first"]):
        out.append("**맛** — 순한지, 아이가 잘 먹을지는 보장하지 못해요.")
    if b["modest"]:
        out.append(
            f"**가격** — '너무 비싸지 않게'는 우선 {MODEST_MAX // 10000}만 원 이하로 봤어요. 다르면 금액을 말씀해 주세요."
        )
    return (
        "확인하지 못한 조건이에요. 판매처 상세에서 확인해 주세요.\n" + "\n".join(f"- {x}" for x in out) if out else None
    )


def values(cards: list[dict], nut: str) -> tuple[list[tuple[float, dict]], list[dict]]:
    rx, _u = _VALUE[nut]
    known, unknown = [], []
    for c in cards:
        m = rx.search(c.get("title") or "")
        if m:
            known.append((float(next(g for g in m.groups() if g)), c))
        else:
            unknown.append(c)
    return known, unknown


def nutrient_md(got: dict, name: str, cards: list[dict], b: dict | None) -> str:
    from app.services.chat.ref_intent import circled

    from app.services.commerce import nutrition

    nut, unit = got["nut"], _VALUE[got["nut"]][1]
    known, unknown = values(cards, nut)
    facts = [(nutrition.value(c.get("title"), nut), c) for c in cards]
    facts = [(v, c) for v, c in facts if v is not None]
    no = lambda c: circled(int(c.get("rank") or 0)) if c.get("rank") else "·"  # noqa: E731
    kept = f" 앞서 말씀하신 조건({' · '.join(conds(b))})과 목록은 그대로 두었어요." if b and conds(b) else ""
    basis = "수치의 기준량(100g인지 한 번 먹는 양인지)도 함께 확인해 주세요."
    rest = [c for c in cards if all(c is not x for _v, x in facts)]
    if facts and not (got.get("serv") and got["kind"] == "ncut"):  # 식약처 자료 — 모두 100g당이라 서로 견줄 수 있다
        return _facts_md(got, facts, rest, kept, no)
    if got["kind"] == "ncut":
        low = got["op"] in ("이하", "미만")
        hit = [
            (v, c)
            for v, c in known
            if (
                v <= got["n"]
                if got["op"] == "이하"
                else v < got["n"]
                if got["op"] == "미만"
                else v >= got["n"]
                if got["op"] == "이상"
                else v > got["n"]
            )
        ]
        ask = f"{nut} {got['n']:g}{unit} {got['op']}"
        if not known:
            return (
                f"**{ask}**인 상품을 가려낼 수 없어요. 앞서 보여 드린 **{name}** {len(cards)}개는 상품명에 {nut} 수치가 없고, "
                f"영양성분표는 저희가 아직 확인하지 못해요. 추측해서 고르지 않을게요.{kept}\n\n판매처 상세의 영양성분표에서 확인해 주세요. {basis}"
            )
        lines = [f"상품명에 적힌 수치로만 보면 **{ask}**인 상품은 {len(hit)}개예요."]
        lines += [
            f"- {no(c)} {c.get('title') or ''} — {nut} {v:g}{unit} 표기"
            for v, c in sorted(hit, key=lambda x: x[0], reverse=not low)
        ]
        if unknown:
            lines.append(f"- 모름 {len(unknown)}개: {' '.join(no(c) for c in unknown)} — 수치 표기가 없어요")
        return "\n".join(lines) + f"\n\n{basis}{kept}"
    way = "높은" if got["high"] else "낮은"
    if not got.get("order", True) and not known:
        return (
            f"어느 것이 {nut}{'이' if _bat(nut) else '가'} 가장 {'많은' if got['high'] else '적은'}지 **모르겠어요.** 앞서 보여 드린 **{name}** "
            f"{len(cards)}개는 상품명에 {nut} 수치가 없고, 영양성분표는 저희가 아직 확인하지 못해요. 추측하지 않을게요.{kept}\n\n판매처 상세의 영양성분표에서 확인해 주세요. {basis}"
        )
    if len(known) < 2:
        one = f" 수치가 적힌 것은 {no(known[0][1])}({known[0][0]:g}{unit}) 하나뿐이에요." if known else ""
        return (
            f"**{nut} {way} 순으로는 정렬할 수 없어요.** 앞서 보여 드린 **{name}** {len(cards)}개는 상품명에 {nut} 수치가 "
            f"{'거의 ' if known else ''}없어요.{one} 추측해서 순서를 매기지 않을게요.{kept}\n\n판매처 상세의 영양성분표에서 확인해 주세요. {basis}"
        )
    lines = [f"상품명에 {nut} 수치가 적힌 상품만 **{way} 순**으로 늘어놓았어요. 새로 찾지는 않았어요."]
    lines += [
        f"{i}. {no(c)} {c.get('title') or ''} — {nut} {v:g}{unit} 표기"
        for i, (v, c) in enumerate(sorted(known, key=lambda x: x[0], reverse=got["high"]), 1)
    ]
    if unknown:
        lines.append(f"\n순서에서 뺀 상품: {' '.join(no(c) for c in unknown)} — 상품명에 수치가 없어요.")
    return "\n".join(lines) + f"\n\n판매자가 적은 수치라 기준량이 서로 다를 수 있어요. {basis}{kept}"


def _facts_md(got: dict, facts: list, rest: list, kept: str, no) -> str:
    """식약처 자료가 있는 상품만 100g당으로 견준다. 나머지는 모른다고 말한다."""
    nut, unit = got["nut"], _VALUE[got["nut"]][1]
    word = {"당": "당류", "칼로리": "열량"}.get(nut, nut)
    line = lambda v, c: f"{no(c)} {c.get('title') or ''} — 100g당 {word} {v:g}{unit}"  # noqa: E731
    unsure = (
        f"\n\n**모름 {len(rest)}개** {' '.join(no(c) for c in rest)} — 같은 제품의 자료를 찾지 못했어요. 포장의 영양성분표에서 확인해 주세요."
        if rest
        else ""
    )
    tail = "\n\n식약처 식품영양성분 자료예요. 최근에 배합이 바뀌었으면 포장과 다를 수 있어요." + kept
    if got["kind"] == "ncut":
        hit = [(v, c) for v, c in facts if _meets(v, got)]
        miss = [(v, c) for v, c in facts if not _meets(v, got)]
        ask = f"{word} {got['n']:g}{unit} {got['op']}"
        head = (
            f"**100g당 {ask}**로 확인된 상품은 **{len(hit)}개**예요."
            if hit
            else f"**100g당 {ask}**로 확인된 상품은 없어요."
        )
        out = [head, *(f"- {line(v, c)}" for v, c in hit)]
        if miss:
            out += ["", "**조건을 벗어나는 상품**", *(f"- {line(v, c)}" for v, c in miss)]
        return "\n".join(out) + unsure + "\n\n한 번 먹는 양을 기준으로 말씀하신 거라면 알려 주세요." + tail
    order = sorted(facts, key=lambda x: x[0], reverse=got["high"])
    way = "높은" if got["high"] else "낮은"
    if len(order) == 1:
        head = f"{word} 수치를 확인한 상품이 **하나뿐이라** 순서를 매기지 못했어요."
    else:
        head = f"수치를 확인한 {len(order)}개만 **100g당 {word}{'이' if _bat(word) else '가'} {way} 순**으로 늘어놓았어요. 새로 찾지는 않았어요."
    return "\n".join([head, *(f"{i}. {line(v, c)}" for i, (v, c) in enumerate(order, 1))]) + unsure + tail


def basis_md(nut: str, b: dict) -> str:
    """'그건 한 번 먹는 양 기준이야' — 기준을 바꿔 적고, 아는 것과 모르는 것을 나눈다."""
    cut = next((c for c in b["cuts"] if c["nut"] == nut), None)
    what = f"**{cut_name(cut)}**으로" if cut else "**한 번 먹는 양**으로"
    return (
        f"네, 기준을 {what} 바꿔 적어 둘게요. 다만 이 기준으로는 아직 가려내지 못해요. 저희 자료는 모두 100g당 수치이고, "
        "한 번 먹는 양은 제품마다 달라요.\n\n포장에서 **1회 제공량(또는 1개)당** 수치를 보시거나, 100g당 수치에 한 개 무게를 곱해 100으로 나누면 돼요. "
        "예를 들어 100g당 20g이고 한 개가 40g이면 한 개에 8g이에요."
    )


def mall_md(mall: str, name: str | None, only: bool) -> str:
    what = f"**{name}**" if name else "상품"
    return (
        f"{mall} 상품은 **가격 자료가 없어 비교하지 못해요.** 지금은 쿠팡 상품만 받고 있어요."
        + (f" {mall} 상품만 따로 골라 드릴 수도 없어요." if only else "")
        + f" 어느 쪽이 낫다고 말씀드리지 않을게요.\n\n아래에서 {what}{'을' if _bat(name or '상품') else '를'} 직접 찾아보실 수 있어요. "
        "같은 제품·같은 용량인지 먼저 맞춰 보고, 배송비까지 더한 값과 받는 날을 견줘 보세요."
    )


def age_md(n: int, unit: str) -> str:
    months = n if unit == "개월" else n * 12
    out = f"네, {n}{unit} 아이가 먹을 간식이군요. "
    if months < 12:
        out += "**돌 전 아기에게는 꿀이 든 간식을 주지 마세요.** "
    if months < 48:
        out += "딱딱하거나 동그란 간식은 목에 걸릴 수 있으니 작게 잘라 주시고, 드시는 동안 곁에서 봐 주세요. "
    return (
        out
        + "제품마다 권하는 나이가 다르니 판매처의 권장 연령과 알레르기 표시를 확인해 주세요. 앞서 본 조건은 그대로예요."
    )
