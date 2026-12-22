"""차이·이유 답 바로 뒤의 긴 부탁 — 찾을 것과 뺄 것을 나눠 읽는다 (2026-12-21 처음 보는 문장).

'그럼 빵에 발라 먹을 건데 너무 달지 않은 저당 과일 잼으로만 2개 추천해 줘. 유리병이나 잼 만드는 생과일 같은 건 빼고.'를
첫 낱말로 검색하고 빼 달라는 말도 잃었다. '3만 원 이하로 1병짜리 국산 냉압착 제품만 찾아줘'는 무엇의 제품인지(앞에서 묻던 식품) 잃었다.

- 찾는 문장 하나에서 식품 이름·조건 말·개수·예산을, '빼고' 문장에서 뺄 말을 읽는다. 식품 이름이 없으면 앞에서 이야기하던 식품이다.
- 조건 말(국산·냉압착·저당 …)은 상품명에 적힌 것만 맞는 것으로 친다. 하나도 없으면 없다고 말한다. AI 호출 없음.
"""

from __future__ import annotations

import re

from app.services.chat import budget, taste_pref

_FIND = re.compile(
    r"\s*(?:(?P<n>\d{1,2}|한|두|세|네)\s*(?:개|가지)\s*(?:만|정도)?\s*)?(?:좀\s*)?(?:추천|찾아|골라)\s*(?:해\s*)?(?:줘|주세요|줄래|봐|주실)"
)
_N = {"한": 1, "두": 2, "세": 3, "네": 4}
_CLAUSE = re.compile(r"^.*(?:건데|거라서?|거니까|려고|라서|니까|는데|지만|이고)[\s,]+")
_OUT = re.compile(r"^(?P<w>.+?)\s*(?:같은\s*(?:거|것|건)\S?)?\s*(?:은|는)?\s*(?:빼고|빼\s*줘|빼|제외)\S{0,5}$")
# 상품명에 적혀 있어야 하는 조건 → 같은 뜻의 표기
CONDS = {
    "국산": r"국산|국내산",
    "국내산": r"국산|국내산",
    "냉압착": r"냉압착|저온\s*압착|콜드\s*프레스",
    "저온압착": r"냉압착|저온\s*압착|콜드\s*프레스",
    "저당": taste_pref.LESS_SWEET.pattern,
    "무가당": r"무가당|설탕\s*무첨가",
    "무설탕": r"무설탕|무가당|설탕\s*무첨가|슈가\s*프리",
    "유기농": r"유기농",
    "무농약": r"무농약|유기농",
}
_ONE_PACK = re.compile(r"(?:1|한)\s*(?:병|개|팩|봉지?)\s*(?:짜리|만|들이|구성)")
_MULTI = re.compile(r"(?<![\d.])(?:[2-9]|[1-9]\d+)\s*(?:개|병|팩|봉|박스)(?![가-힣])")
_BULK = re.compile(r"업소용|대용량|벌크")
_DROP = re.compile(
    r"^(?:너무|많이|아주|부담|적게|가볍게|작게|처음|제품|상품|것|거|걸|좀|으?로|만|\d+\S*짜리|한\s*병짜리|안쪽(?:으로)?|이내로?|[1한]\s*(?:병|개|팩))$|(?:않은|없는|같은|좋은|괜찮은)$|^달지$"
)


def read(text: str, topic: str | None) -> dict | None:
    """{'food','query','conds','n','cap','out','one_pack','no_bulk','taste'} — 찾는 식품을 모르면 None."""
    from app.services.chat import say_trim

    t = " ".join((text or "").split())
    if not 20 <= len(t) <= 200:
        return None
    find, out = None, []
    for s in (x.strip() for x in re.split(r"[.!?~]+", t)):
        if not s:
            continue
        if m := _FIND.search(s):
            if find:
                return None  # 찾는 부탁이 둘이면 여기서 정하지 않는다
            find = (s[: m.start()], m["n"])
        elif m := _OUT.match(s):
            for w in re.split(r"(?:이나|이랑|하고|나|랑)\s+|,\s*|·", m["w"]):
                if words := w.split():
                    out.append(re.sub(r"(?:은|는|도)$", "", words[-1]) if len(words[-1]) > 2 else words[-1])
    if not find:
        return None
    core = re.sub(r"(?:으로만|로만|으로|로|만|을|를|은|는)$", "", _CLAUSE.sub("", re.sub(r"^.*(?:묶음|대용량|업소용)\S*\s*말고\s+", "", find[0])).strip())
    b = budget.parse_budget(core)
    cap = b["max"] if b and b.get("max") and not b.get("none") else None
    if cap and b.get("soft"):
        cap = round(cap / 1.1)
    words = [w for w in budget.strip_budget(core).split() if not _DROP.search(w)]
    conds = [w for w in words if w in CONDS]
    names = [w for w in words if w not in CONDS]
    if names and say_trim.is_food(names[-1]) and len(names) <= 3:
        food = names[-1]
        query = " ".join(words)
    elif not names and topic:
        food, query = topic, " ".join([*conds, topic])
    else:
        return None
    if not (conds or cap or out or find[1]):
        return None  # 조건 없는 '○○ 추천해 줘'는 평소 검색이 받는다
    tp = taste_pref.read(core[-80:]) or {}
    n = find[1]
    return {
        "food": food,
        "query": query,
        "conds": conds,
        "n": min(_N.get(n) or int(n), 5) if n else 3,
        "cap": cap,
        "out": out,
        "one_pack": bool(_ONE_PACK.search(find[0])),
        "no_bulk": bool(re.search(r"대용량|묶음|업소용", t) and re.search(r"부담|싫|말고|빼|별로", t)),
        "taste": {k: tp[k] for k in ("want", "avoid") if tp.get(k)},
    }


def fits(card: dict, f: dict) -> bool:
    from app.services.chat import food_compare

    title = card.get("title") or ""
    if any(w in title for w in f["out"]) or food_compare.CONTAINER_TITLE.search(title):
        return False
    if f["cap"] and (card.get("price") or 0) > f["cap"]:
        return False
    if (f["one_pack"] and _MULTI.search(title)) or ((f["one_pack"] or f["no_bulk"]) and _BULK.search(title)):
        return False
    return all(re.search(CONDS[c], title) for c in f["conds"])


def said(f: dict) -> list[str]:
    out = [f"상품명에 '{c}' 표기" for c in f["conds"]]
    if f["one_pack"]:
        out.append("한 개 구성")
    if f["cap"]:
        cap = f["cap"]
        out.append(f"상품가 {(cap + 1) // 10_000}만원 미만" if (cap + 1) % 10_000 == 0 else f"상품가 {cap:,}원 이하")
    return out + [f"'{w}' 빼기" for w in f["out"]]


def lead_md(f: dict, n: int) -> str:
    conds = " · ".join(said(f))
    if n:
        md = f"**{f['food']}**에서 말씀하신 조건({conds})에 맞는 상품을 골랐어요."
        if n < f["n"]:
            md += f" 조건에 모두 맞는 것은 {n}개뿐이라 다른 상품으로 채우지 않았어요."
        return md + " 배송비와 실제 구성은 판매처에서 확인해 주세요."
    return (
        f"**{f['food']}** 중 말씀하신 조건({conds})에 모두 맞는 상품을 이번에는 찾지 못했어요. 조건 밖 상품으로 대신 채우지 않았어요. "
        "어느 조건을 풀어 볼까요?"
    )
