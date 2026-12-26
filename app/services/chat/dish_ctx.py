"""지금 만드는 요리 기억 (2026-12-10 사용자 PDF '왜 이 상품을 추천했어?' · GPT 검토).

문제(PDF, 해물파전 대화 6문장)
1. '함께 준비하면 좋은 재료도 보여줘' · '함께 보면 좋은 상품 다시 보여줘' → '함께'로 쿠팡 검색 → 판매자 이름 '함께산지' 방어회.
2. '쪽파랑 식용유는 집에 있어' → 같은 세션의 지난 김장 조건(절임배추 20kg·전라도식)에 반영.
3. '새우는 빼고 오징어만 넣을래' → 오징어 검색에 마른오징어 스틱·숏바디 간식이 섞임.
4. '왜 이 상품을 추천했어?' → 잘못된 추천을 다시 보지 않고 카드 문구만 되풀이.

여기서 하는 일 — 요리 하나의 가벼운 기억 `state["dish_ctx"]`: {dish, have[], exclude[], only[], turn}
- 시작: 요리 이름이 분명한 차례(요리+가루 상품 질문, 조리 팁, 레시피)에서. 다른 요리(김장 기억·준비 목록)를 하고 있었으면
  plan_archive 로 보관하고 그 차례에 park 표시 → 김장 조건은 새 요리에 쓰지 않는다('김장 이어서'로 되돌림).
- '함께 준비할 재료·함께 볼 상품' = 행동(관계 추천)이지 검색어가 아니다 — 지금 요리의 재료 표(data/together_relations.yaml)에서
  있음·뺌을 빼고 재료별 칩. 집에 있는지 모르는 재료를 '구매 필요'로 확정하지 않는다.
- 있음·빼기·'○○만'은 이 요리에만 — 기억에는 재료 이름만 (양·개인정보 없음).
"""

from __future__ import annotations

import re

_REL_ASK = re.compile(
    r"(?:함께|같이|곁들여|곁들일)\s*(?:준비|사면|살|사야|볼|보면|봐야|쓸|쓰면|넣을|넣으면|필요|먹을|먹으면)\S*\s*"
    r"(?:좋은|만한|할|하면\s*좋은|필요한)?\s*(?:재료|상품|거|것|것들|게|식재료|제품)"
    r"|(?:또|더)\s*(?:뭐|무엇|뭘)\s*(?:가|이)?\s*(?:필요|사야|준비)"
    r"|(?:나머지|다른)\s*재료\s*(?:도|는)?\s*(?:보여|알려|추천|뭐)"
)
_NOT_REL = re.compile(r"최저가|가격\s*비교")
_HAVE = re.compile(
    # 2026-12-11 사용자 PDF '확인해 보니 오징어도 냉동실에 200g 있네' — 앞말·보관 장소·양·'있네' 끝맺음
    r"^(?:(?:확인해|알고|찾아|봤더니)\s*(?:보니(?:까)?)?\s*)?(?P<items>[가-힣A-Za-z ,·]{1,30}?)\s*(?:(?:은|는|도)\s*"
    r"(?:집에|이미|벌써|냉동실에|냉장고에|냉장실에|찬장에)?\s*(?P<amount>\d+(?:\.\d+)?\s*(?:g|kg|ml|mL|L|개|마리|봉|팩|큰술|컵))?"
    # 2026-12-13 사용자 PDF '부침가루 100g 있어' — 조사 없이 양만 붙여 말해도 (양이 있을 때만)
    r"|\s(?P<amount2>\d+(?:\.\d+)?\s*(?:g|kg|ml|mL|L|개|마리|봉|팩|큰술|컵)))\s*"
    r"(?:다\s*)?(?:있어|있어요|있음|있다|있습니다|있으니|있는데|있네|있더라|있었어|충분)"
)
_EXCL_ONLY = re.compile(
    r"^(?P<ex>[가-힣A-Za-z ,·]{1,20}?)\s*(?:은|는)?\s*(?:빼고|말고|없이|안\s*넣고)\s*"
    r"(?P<only>[가-힣A-Za-z]{1,10}?)\s*(?:만|으로만|로만)\s*(?:넣을|넣고|쓸|할|살|넣어|쓰)\S*"
)
_SPLIT = re.compile(r"\s*(?:이랑|랑|하고|과|와|,|·|및|\s)\s*")
# 2026-12-11 사용자 PDF('쪽파 사실 집에 없어' → '사실'·'집에'가 재료로): 재료 이름이 아닌 말
_FILLER = {"집", "집에", "집엔", "이미", "다", "그리고", "또", "사실", "실은", "지금", "이제", "아직", "벌써", "원래", "그냥", "좀",
           "우리", "저희", "냉장고", "냉장고에", "알고", "보니", "확인", "해보니",
           # 2026-12-11 GPT 검토 예시 '아니, 대파는 아예 안 넣을래' — 정정·강조 말
           "아니", "아니야", "아예", "근데", "그런데", "역시", "그럼", "음", "어", "응"}
# 같은 재료로 이어 줄 이름 — 무조건 같은 말로 합치지 않고, 이 묶음에 있는 것만 잇는다. 이어 줄 때는 답에서 밝힌다
# ('쪽파 → 레시피의 실파로 적었어요'). 다른 재료로 바꿔 쓰는 대체(카놀라유↔식용유, 대파↔쪽파)는 여기 넣지 않는다.
ALIASES = [{"쪽파", "실파"}, {"계란", "달걀"}, {"부침가루", "부침개가루", "전가루"}, {"새우", "칵테일새우", "새우살"}]
# 쇼핑 검색어로 쓰면 안 되는 말 — 행동·꾸밈말만 남은 검색어 (GPT: '함께'를 금칙어로만 막지 말 것 → 위 의도 판정이 먼저, 이건 안전망)
FUNCTION_WORDS = {
    "함께",
    "같이",
    "좋은",
    "재료",
    "상품",
    "거",
    "것",
    "것들",
    "추천",
    "다시",
    "더",
    "또",
    "보여",
    "준비",
    "곁들일",
}


def related_ask(text: str | None) -> bool:
    t = (text or "").strip()
    return bool(t) and len(t) <= 40 and bool(_REL_ASK.search(t)) and not _NOT_REL.search(t)


def function_only(query: str | None) -> bool:
    words = [w for w in re.split(r"\s+", (query or "").strip()) if w]
    return bool(words) and all(w in FUNCTION_WORDS for w in words)


def _names(raw: str) -> list[str]:
    return [w for w in _SPLIT.split(raw or "") if w and w not in _FILLER and len(w) <= 10]


def have_amount(text: str | None) -> str | None:
    """'오징어도 냉동실에 200g 있네' → '200g' (양을 말했을 때만)."""
    m = _HAVE.search((text or "").strip())
    amt = m and (m["amount"] or m["amount2"])
    return re.sub(r"\s+", "", amt) if amt else None


# ── 2026-12-13 GPT 검토: 한 말에 여러 정보 — 상태 변경 · 현재 요리 재료 질문 · 하지 말라는 말을 나눠 읽는다 ──────────
_CLAUSE = re.compile(r"[.!?。]\s*|\s*,?\s*(?:그렇지만|그런데|근데|하지만|그치만)\s*,?\s*")
_DONT = re.compile(r"(?:고르|사|찾|검색하|담|추천하|보여\s*주)지\s*(?:마|말아|말고|않아도)|아직\s*(?:안\s*(?:살|사|골라)|상품)")
_ASK_ACT = re.compile(r"추천\s*해|찾아\s*(?:줘|봐|줄래)|보여\s*(?:줘|주세요|줄래)|골라\s*(?:줘|주세요)|사\s*줘|담아\s*줘|어디서\s*사")
_COUNT = r"(?:한|두|세|네|반|1|2|3)\s*(?:병|봉지|봉|통|팩|개|단|마리|줌|캔|박스)|조금|좀|약간|많이|넉넉히"
_HAVE_CNT = re.compile(
    r"^(?P<items>[가-힣A-Za-z ,·]{1,20}?)\s*(?:은|는|도)\s*(?:집에\s*)?(?P<cnt>" + _COUNT + r")\s*(?:정도\s*)?(?:있|남)")
# 2026-12-16: '굵은소금은 충분해'의 첫 '은'에서 끊겨 재료를 '굵'으로 읽던 것
_ENOUGH = re.compile(r"^(?P<items>[가-힣A-Za-z ,·]{1,20}?)\s*(?<![굵묵삶볶익])(?:은|는|도)(?=\s|충분|넉넉|모자|안)\s*(?:.{0,20}?)(?:충분|넉넉|모자라지\s*않|안\s*모자라)")
_OPT_Q = re.compile(r"선택\s*재료|안\s*넣어도|없어도\s*(?:돼|되|괜찮|만들)|빼도\s*(?:돼|되|괜찮)|꼭\s*(?:넣어야|필요)")
_UNKNOWN_LEFT = re.compile(r"얼마나\s*남았는지|남은\s*양은?\s*(?:몰|모르)|잔량")


def parse_turn(text: str | None, ctx: dict) -> dict | None:
    """준비 중인 요리 기준으로 한 말을 나눠 읽는다 — {changes: [(kind, names, extra)], questions: [(kind, name)],
    dont: 상품 찾기·고르기를 하지 말라는 말이 있는지, act: 상품 찾기를 실제로 부탁했는지, new: 새 꼴(충분·개수·재료 질문)이 있는지}.
    아무것도 못 읽으면 None — 예전 판정(kitchen_gate)이 받는다."""
    t = " ".join((text or "").split())
    if not t or not ctx:
        return None
    changes, questions, dont, act, new = [], [], False, False, False
    for c in [x.strip(" ,~") for x in _CLAUSE.split(t) if x and x.strip(" ,~")]:
        if _DONT.search(c):
            dont = True
            continue
        if _ASK_ACT.search(c):
            act = True
        names_in = _names_in(c, ctx)
        if names_in and _OPT_Q.search(c) and (re.search(r"\?|야$|나요?$|까$|돼$|되나|돼요$", c) or "?" in t):
            questions.append(("optional", names_in[0]))
            new = True
            continue
        if m := _ENOUGH.search(c):
            if names := _pick(m["items"], ctx):
                changes.append(("enough", names, None))
                new = True
                continue
        if m := _HAVE_CNT.search(c):
            if names := _pick(m["items"], ctx):
                changes.append(("have", names, {"amount": re.sub(r"\s+", " ", m["cnt"]).strip(),
                                                "left_unknown": bool(_UNKNOWN_LEFT.search(t))}))
                new = True
                continue
        if (un := unhave_items(c)) and (names := _pick(" ".join(un), ctx)):
            changes.append(("unhave", names, None))
            continue
        if (ex := exclude_items(c)) and (names := _pick(" ".join(ex), ctx)):
            changes.append(("exclude", names, None))
            continue
        if (hv := have_items(c)) and (names := _pick(" ".join(hv), ctx)):
            changes.append(("have", names, {"amount": have_amount(c)} if have_amount(c) else None))
            continue
    if not changes and not questions:
        return None
    return {"changes": changes, "questions": questions, "dont": dont, "act": act, "new": new}


def _pick(raw: str, ctx: dict) -> list[str]:
    """말한 재료 이름 — 이 요리 재료로 맞추고(쪽파 → 실파), 목록에 없는 흔한 재료(식용유 등)는 말한 그대로."""
    names = _names(raw)
    if not names:
        return []
    known = known_names(ctx, names)
    if known:
        return known
    return [n for n in names if len(n) <= 6]


def _names_in(text: str, ctx: dict) -> list[str]:
    """문장 속 이 요리의 재료 이름 (질문 꼴 — '달걀은 선택 재료야?')."""
    flat = re.sub(r"\s+", "", text)
    pool = ingredients(ctx["dish"], ctx) + sorted({x for g in ALIASES for x in g})
    hits = [p for p in pool if re.sub(r"\s*\(.*?\)", "", p) and re.sub(r"\s*\(.*?\)", "", p) in flat]
    return hits      # 손님이 쓴 말 그대로 ('달걀') — 같은 재료 판단은 same() 이 한다


def base_from_record(record: dict | None, servings: int | None) -> dict | None:
    """2026-12-13 GPT 검토: 준비 시작 때 기준 배합 — 이미 만들어 둔 레시피(AI 제안 등)가 있을 때만, 그 분량을 인분에 맞춰.
    없으면 None (필요량을 지어내지 않는다)."""
    from fractions import Fraction

    from app.services.recipe_chat import servings as sv

    if not record or not record.get("ingredients"):
        return None
    m = re.search(r"(\d+)\s*인분", str(record.get("servings") or ""))
    base_n = int(m.group(1)) if m else None
    n = servings or base_n
    if not base_n or not n:
        return None
    factor = Fraction(n, base_n)
    need = {}
    for i in record["ingredients"]:
        amt = (i.get("amount") or "").strip()
        if not i.get("name") or not amt:
            continue
        need[i["name"]] = amt if factor == 1 else (sv.scale(amt, factor) or amt)
    label = "AI 제안 레시피" if record.get("source") == "ai" else (record.get("source_name") or "레시피")
    return {"servings": n, "source": label, "need": need, "scaled": factor != 1}


def need_of(ctx: dict, name: str) -> str | None:
    """이 재료의 필요량 (쪽파 ↔ 실파처럼 같은 재료로 잇는다) — 열린 레시피의 지금 인분 기준 · 기준 배합 · 레시피를 열 때 적어 둔 양 순서.
    2026-12-16: 레시피에 '무 300g'이 있는데 재료 카드에는 보이지 않아 충분한지 답할 수 없었다. 없으면 None (지어내지 않음)."""
    for k, v in (ctx.get("_stock") or {}).items():
        if same(k, name) and v.get("need"):
            return v["need"]
    for src in ((ctx.get("base") or {}).get("need") or {}, ctx.get("need") or {}):
        for k, v in src.items():
            if same(k, name) and v:
                return v
    return None


def _mark(ctx: dict, name: str) -> list:
    """이 재료의 지금 기록 — 어림 양을 적은 뒤 다른 말(정확한 양·충분·없음)을 했는지 알아보는 표시."""
    rec = next((v for k, v in (ctx.get("_stock") or {}).items() if same(k, name)), {})
    flags = [k for k in ("have", "enough", "none", "exclude") if any(same(x, name) for x in ctx.get(k) or [])]
    amt = next((v for k, v in (ctx.get("amount") or {}).items() if same(k, name)), None)
    return [rec.get("status"), rec.get("stock"), flags, amt]


def approx_of(ctx: dict, name: str) -> dict | None:
    """어림으로 말한 보유량 ('종이컵 반') — 그 뒤에 다른 기록이 생겼으면 쓰지 않는다 (나중에 한 말이 기준)."""
    ap = next((v for k, v in (ctx.get("approx") or {}).items() if same(k, name)), None)
    return ap if ap and ap.get("mark") == _mark(ctx, name) else None


_HAS_END = re.compile(r"\s*(?:남아\s*)?(?:있|남)(?:어요|어|음|다|네요|네|습니다|았어요|았어)?\s*[.!~]*$")


def approx_say(text: str | None, ctx: dict) -> tuple[str, dict] | None:
    """'국간장은 종이컵 반 정도 있어' → ('국간장', 어림 양). 지금 요리의 재료이고 아는 어림 말일 때만."""
    from app.services.recipe_chat import approx

    t = " ".join((text or "").split())
    if not _HAS_END.search(t):
        return None
    for p in sorted(ingredients(ctx["dish"], ctx), key=len, reverse=True):      # '다진 마늘'이 '마늘'보다 먼저
        w = re.sub(r"\s*\(.*?\)", "", p).strip()
        if h := re.match(rf"^{re.escape(w)}(?:은|는|이|가|도)?\s+(?:집에\s*)?", t):
            if ap := approx.read(_HAS_END.sub("", t[h.end():]), p, need_of(ctx, p)):
                return p, ap
        if (h := re.match(rf"^(?:집에\s*)?(?P<n>.{{1,14}}?)\s+{re.escape(w)}(?:은|는|이|가|도)?\s*(?:있|남)", t)) and (
                ap := approx.read(h["n"], p, need_of(ctx, p))):        # '종이컵 반쯤 육수 있어'
            return p, ap
    return None


def gap_of(ctx: dict, name: str) -> str | None:
    """'enough' · '50g'(부족량) · 'unknown'(단위가 달라 계산 못 함) · None(기준·양 모름). 같은 단위일 때만 뺀다."""
    if ap := approx_of(ctx, name):        # 어림으로 말한 양 — 'near'(비슷함)도 있다 (2026-12-16)
        from app.services.recipe_chat import approx

        res, miss = approx.compare(ap, name, need_of(ctx, name))
        return miss if res == "short" else res
    need, amt = need_of(ctx, name), _amount_of(ctx, name)
    if not need or not amt or not re.search(r"\d", amt):
        return None
    res = compare_amount(amt, need)
    return "enough" if res == "enough" else res[6:] if res.startswith("short:") else "unknown"


def apply_changes(ctx: dict, changes: list, turn: int) -> dict:
    """parse_turn 의 상태 변경을 기록한다 (손님이 말한 차례 번호와 함께). 검색·추정 없음."""
    for kind, names, extra in changes:
        if kind == "have":
            ctx = add(remove(ctx, "none", names, turn=turn), "have", names, turn=turn)
            if extra and extra.get("amount"):
                ctx = dict(ctx, amount=dict(ctx.get("amount") or {}, **{names[0]: extra["amount"]}))
        elif kind == "enough":
            ctx = add(add(remove(ctx, "none", names, turn=turn), "have", names, turn=turn), "enough", names, turn=turn)
        elif kind == "unhave":
            ctx = add(remove(remove(ctx, "have", names, turn=turn), "enough", names, turn=turn), "none", names, turn=turn)
        elif kind == "exclude":
            ctx = add(ctx, "exclude", names, turn=turn)
    return ctx


def bare_amount_have(text: str | None) -> bool:
    """'부침가루 100g 있어' — 조사 없이 양만 붙인 꼴 (2026-12-13)."""
    m = _HAVE.search((text or "").strip())
    return bool(m and m["amount2"])


def have_items(text: str | None) -> list[str] | None:
    m = _HAVE.search((text or "").strip())
    if not m:
        return None
    names = _names(m["items"])
    return names or None


_EXCL = re.compile(
    r"^(?P<items>[가-힣A-Za-z ,·]{1,20}?)\s*(?:은|는|도)?\s*(?:빼\s*(?:줘|주세요|고\s*싶어|자|요)?|빼줘|안\s*넣을\S*|"
    r"안\s*쓸\S*|필요\s*없어\S*|제외\S*)\s*[.!~]*$"
)


def exclude_items(text: str | None) -> list[str] | None:
    """'새우는 빼 줘' · '계란은 안 넣을래' — 이 요리에서 빼기 (재료 목록의 [빼기] 버튼이 보내는 말)."""
    m = _EXCL.search((text or "").strip())
    if not m:
        return None
    names = _names(m["items"])
    return names or None


# 2026-12-10 GPT 검토 다음 시험: '쪽파 사실 없어'(있음 고치기) · '새우도 다시 넣을래'(뺌 되돌리기)
_UNHAVE = re.compile(
    r"^(?P<items>[가-힣A-Za-z ,·]{1,20}?)\s*(?:은|는|도|이|가)?\s*(?:사실|실은|알고\s*보니|확인해\s*보니)?\s*"
    r"(?:없어|없네|없어요|없더라|다\s*떨어\S*|떨어졌\S*)\s*[.!~]*$"
)
_REINCLUDE = re.compile(
    r"^(?P<items>[가-힣A-Za-z ,·]{0,20}?)\s*(?:은|는|도)?\s*다시\s*(?:넣을\S*|넣어\S*|넣기|추가\S*|포함\S*|쓸\S*|넣고\s*싶\S*)"
    r"\s*(?:줘|주세요|줄래|줄래요)?\s*[.!~]*$"
)


def unhave_items(text: str | None) -> list[str] | None:
    m = _UNHAVE.search((text or "").strip())
    return (_names(m["items"]) or None) if m else None


# '문어 추가해 줘'·'문어 넣을래' — '다시'가 없어도 **뺀 재료일 때만** 되돌리기로 읽는다 (2026-12-16)
_PUT_IN = re.compile(
    r"^(?P<items>[가-힣A-Za-z ,·]{1,20}?)\s*(?:은|는|도|을|를)?\s*(?:추가\S*|넣을\S*|넣어\S*|넣자)\s*(?:줘|주세요|줄래|줄래요)?\s*[.!~]*$"
)


def put_back_items(text: str | None, ctx: dict) -> list[str] | None:
    m = _PUT_IN.search((text or "").strip())
    names = known_names(ctx, _names(m["items"])) if m else []
    gone = said(ctx, "exclude")
    return names if names and all(any(same(n, x) for x in gone) for n in names) else None


def reinclude_items(text: str | None) -> list[str] | None:
    """'새우도 다시 넣을래' → ['새우'] · 이름 없이 '다시 넣어 줘' → [] (지금 뺀 재료를 가리킨다)."""
    m = _REINCLUDE.search((text or "").strip())
    if not m:
        return None
    return _names(m["items"]) if m["items"].strip() else []


def exclude_only(text: str | None) -> dict | None:
    m = _EXCL_ONLY.search((text or "").strip())
    if not m:
        return None
    ex, only = _names(m["ex"]), _names(m["only"])
    return {"exclude": ex, "only": only} if ex and only else None


def ingredients(dish: str, ctx: dict | None = None) -> list[str]:
    """지금 요리의 재료 목록 — 레시피를 열었으면 그 레시피 재료(물·선택 재료 빼고), 아니면 관계 표."""
    if ctx and ctx.get("dish") == dish and ctx.get("recipe_items"):
        return list(ctx["recipe_items"])
    from app.services.trends import together

    return together.dish_ingredients(dish)


def _core(name: str) -> str:
    return re.sub(r"\(.*?\)|\s+", "", name or "")


def same(a: str, b: str) -> bool:
    """같은 재료인가 — 괄호·띄어쓰기 떼고, 한쪽이 다른 쪽을 품거나, 다른 이름 묶음(쪽파=실파)이 같으면."""
    x, y = _core(a), _core(b)
    if not x or not y:
        return False
    if x == y or (len(x) >= 2 and x in y) or (len(y) >= 2 and y in x):
        return True
    return any((x in g or any(len(w) >= 2 and w in x for w in g)) and (y in g or any(len(w) >= 2 and w in y for w in g))
               for g in ALIASES)


def _amount_of(ctx: dict, name: str) -> str | None:
    """손님이 말한 양('오징어 200g') — 레시피 이름(오징어(손질 후))과도 잇는다. 레시피 기록(_stock)이 먼저."""
    if ap := approx_of(ctx, name):
        return ap["text"] if ap["key"] in ("조금", "약") or ap["key"].startswith("수:") and float(ap["n"]).is_integer() else f"{ap['text']}쯤"
    for k, v in (ctx.get("_stock") or {}).items():
        if same(k, name) and v.get("stock"):
            return v["stock"]
    for k, v in (ctx.get("amount") or {}).items():
        if same(k, name):
            return v
    return None


_MASS = {"g": 1.0, "kg": 1000.0}
_VOL = {"ml": 1.0, "l": 1000.0}


def _qty(v: str | None) -> tuple[float, str] | None:
    """'200g' → (200, 'mass') · '1.5kg' → (1500, 'mass') · '800mL' → (800, 'vol') · 그 밖(마리·개·큰술)은 None."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(kg|g|ml|mL|L|l)\s*$", v or "")
    if not m:
        return None
    n, u = float(m[1]), m[2].lower()
    return (n * _MASS[u], "mass") if u in _MASS else (n * _VOL[u], "vol")


def compare_amount(have: str | None, need: str | None) -> str:
    """보유량과 필요량 — 같은 단위로 바꿀 수 있을 때만 비교한다 (2026-12-11 GPT 검토: 1마리 ↔ 50g은 판단 보류).
    'enough' · 'short:<부족량>' · 'unknown'."""
    a, b = _qty(have), _qty(need)
    if not a or not b or a[1] != b[1]:
        return "unknown"
    if a[0] >= b[0]:
        return "enough"
    gap = b[0] - a[0]
    unit = "g" if a[1] == "mass" else "mL"
    return f"short:{gap:g}{unit}"


def _bare(w: str) -> str:
    """'쪽파는'·'새우도' → 말끝 조사 뗀 이름 (답에 보일 때만)."""
    c = _core(w)
    return c[:-1] if len(c) >= 2 and c[-1] in "은는이가도을를" and (len(c) >= 3 or c[:-1]) else c


def mapping_note(said: list[str], mapped: list[str]) -> str:
    """손님이 말한 이름과 목록 이름이 다르면 어떻게 이었는지 밝힌다 — '쪽파는 목록의 실파로 적었어요.'"""
    pairs = [(_bare(a), b) for a, b in zip(said, mapped)]
    pairs = [(a, b) for a, b in pairs if a != _core(b) and a not in _core(b)
             and a != _core(re.sub(r"\s*\(.*?\)", "", b))]
    if not pairs:
        return ""
    return " ".join(f"{a}{'는' if _has_no_batchim(a) else '은'} 목록의 **{b}**{'로' if _has_no_batchim(_core(b)) or _core(b)[-1:] and (ord(_core(b)[-1]) - 0xAC00) % 28 == 8 else '으로'} 적었어요."
                    for a, b in pairs)


def _has_no_batchim(w: str) -> bool:
    c = (w or " ")[-1]
    return not ("가" <= c <= "힣") or (ord(c) - 0xAC00) % 28 == 0


# '삶은 문어'의 '삶은' — 재료가 아니라 손질·보관 상태 (2026-12-16 사용자 화면: 재료 이름이 '문어'인 레시피에서 2개를 뺀 것으로 적었다)
_STATE_WORD = re.compile(r"(?:삶은|데친|볶은|구운|튀긴|찐|익힌|말린|다진|썬|깐|으깬|손질한|손질된|씻은|불린|절인|얼린|냉동|냉장|생|신선한|남은)")


def known_names(ctx: dict, names: list[str]) -> list[str]:
    """손님이 말한 이름을 지금 요리의 재료 이름으로 맞춘다(쪽파 → 레시피의 실파).
    하나도 재료 목록에 없으면 [] — 이 요리 이야기가 아니다. 목록에 없는 나머지(식용유 등)는 말한 그대로 둔다."""
    pool = ingredients(ctx["dish"], ctx) + [n for k in ("have", "none", "exclude") for n in ctx.get(k) or []]
    def hit(n):
        h = next((p for p in pool if same(n, p)), None)
        if h is None and len(n) >= 2 and n[-1] in "은는이가도을를":    # '무는'·'파도' — 한 글자 재료 + 조사
            h = next((p for p in pool if _core(p) == n[:-1] or _core(re.sub(r"\s*\(.*?\)", "", p)) == n[:-1]), None)
        return h

    # '삶은 문어' 처럼 띄어 쓴 재료 이름이 낱말로 나뉘어 왔으면 다시 붙여 본다 (2026-12-14 사용자 PDF)
    joined, i = [], 0
    while i < len(names):
        two = f"{names[i]} {names[i + 1]}" if i + 1 < len(names) else ""
        if two and any(_core(two) == _core(re.sub(r"\s*\(.*?\)", "", p)) for p in pool):
            joined.append(f"{names[i]} {names[i + 1]}")
            i += 2
        else:
            joined.append(names[i])
            i += 1
    # 남은 상태 말('삶은')은 뒤 재료에 붙은 꾸밈말이다 — 재료로 적지 않는다
    names = [n for n in joined if not _STATE_WORD.fullmatch(n)]
    hits = [hit(n) for n in names]
    if not any(hits):
        return []
    out = []
    for n, hit in zip(names, hits):
        v = hit or n
        if v not in out:
            out.append(v)
    return out


def known(dish: str | None) -> bool:
    return bool(dish) and bool(ingredients(dish))


def alt_dishes(dish: str) -> list[dict]:
    from app.services.trends import together

    return list((together.relations().get("alt_dishes") or {}).get(dish) or [])


def current(state: dict) -> dict | None:
    ctx = state.get("dish_ctx")
    return ctx if isinstance(ctx, dict) and ctx.get("dish") else None


def start(state: dict, dish: str, turn: int) -> tuple[dict, str | None]:
    """(새 state, 보관한 요리 이름). 같은 요리면 기억을 이어 간다."""
    from app.services.chat import plan_archive

    ctx = current(state)
    if ctx and ctx["dish"] == dish:
        return state, None
    parked = plan_archive.active_dish(state)
    parked = parked if parked and parked != dish else None
    if parked:
        state = plan_archive.stash(state, turn)
    elif state.get("kimchi_ctx") is None and _kimchi_talk(state):
        state = dict(state, kimchi_parked=True)  # 저장되지 않은(앞 말에서 만든) 김장 기억도 새 요리에 번지지 않게
        parked = "김장"
    # 다른 요리로 넘어가면 앞 대화에서 소개한 이름(사과 품종 등)으로 오타를 고치지 않는다 (mentioned 비움)
    return dict(
        state, mentioned=[], dish_ctx={"dish": dish, "have": [], "exclude": [], "only": [], "turn": turn}
    ), parked


def _kimchi_talk(state: dict) -> bool:
    from app.services.chat import convo_ctx

    return convo_ctx.kimchi_ctx(state) is not None


def mark_park(state: dict) -> dict:
    """방금 기록한 차례에 park — 그 앞의 김장 말은 다시 읽지 않는다."""
    turns = list(state.get("turns") or [])
    if turns:
        turns[-1] = dict(turns[-1], park=True)
    return dict(state, turns=turns)


def add(ctx: dict, key: str, names: list[str], turn: int | None = None) -> dict:
    """있음·뺌·만 쓰기 — 손님이 말한 차례 번호(src)를 함께 남긴다 (2026-12-10 GPT 검토: 근거 없는 보유 표시 금지)."""
    vals = list(dict.fromkeys(list(ctx.get(key) or []) + names))
    src = dict(ctx.get("src") or {})
    for n in names:
        src[f"{key}:{n}"] = turn
    out = dict(ctx, **{key: vals}, src=src)
    if key == "have":
        out["exclude"] = [x for x in out.get("exclude") or [] if x not in names]
        out["none"] = [x for x in out.get("none") or [] if x not in names]
    if key in ("exclude", "none"):
        out["have"] = [x for x in out.get("have") or [] if x not in names]
    return out


def remove(ctx: dict, key: str, names: list[str], turn: int | None = None) -> dict:
    """있음·뺌을 되돌린다 — 되돌린 차례도 남긴다. '없음'(none)은 확인된 미보유로 따로."""
    vals = [x for x in ctx.get(key) or [] if not any(n in x or x in n for n in names)]
    src = dict(ctx.get("src") or {})
    for n in names:
        src.pop(f"{key}:{n}", None)
        src[f"undo_{key}:{n}"] = turn
    out = dict(ctx, **{key: vals}, src=src)
    if key == "exclude" and out.get("only"):
        out["only"] = list(dict.fromkeys(list(out["only"]) + names))  # '새우도 다시' — 해물은 오징어·새우
    return out


def said(ctx: dict, key: str) -> list[str]:
    """근거(손님이 말한 차례)가 기록된 것만 — 근거 없는 옛 기록은 '확인 전'으로 돌린다."""
    src = ctx.get("src") or {}
    return [n for n in ctx.get(key) or [] if src.get(f"{key}:{n}") is not None and not _STATE_WORD.fullmatch(n)]


def plan_view(ctx: dict) -> dict:
    """재료별 상태 — have(있음, 추천 보류) · exclude(뺌) · open(보유 확인 전)."""
    have, ex, none = said(ctx, "have"), said(ctx, "exclude"), said(ctx, "none")
    enough = said(ctx, "enough")      # 2026-12-13 GPT 검토: 손님이 '이번에 만들 만큼 충분해'라고 확인 (양은 몰라도)
    rows = []
    for ing in ingredients(ctx["dish"], ctx):
        st = (
            "enough"
            if any(same(h, ing) for h in enough) and not any(same(x, ing) for x in ex + none)
            else "have"
            if any(same(h, ing) for h in have)
            else "exclude"
            if any(same(e, ing) for e in ex)
            else "none"
            if any(same(x, ing) for x in none)
            else "open"
        )
        rows.append((ing, st))
    # 표에 없는 재료도 손님이 말했으면 그대로 보인다 (GPT 검토: 식용유 '있음'이 저장됐는데 요약에 쪽파만 보였다)
    # 2026-12-12 재료 기록 통합: 레시피 재고 기록(DB)이 겹쳐 있으면(_stock) 그 판단이 기준 — 뺌은 준비 재료 쪽만 안다
    stock = ctx.get("_stock") or {}
    if stock:
        to = {"absent": "none", "short": "short", "enough": "enough", "have": "have"}
        merged = []
        for ing, st in rows:
            rec = next((v for k, v in stock.items() if same(k, ing)), None)
            if st != "exclude" and rec and (rec.get("status") in to or rec.get("stock")):
                st = to.get(rec.get("status")) or "have"
                if st == "none" and rec.get("stock"):
                    # 2026-12-14 GPT 검토(삶은 문어): '없어요' 뒤에 '샀어. 400g 있어' — 나중에 적은 남은 양이 기준
                    res = compare_amount(rec["stock"], rec.get("need")) if rec.get("need") else ""
                    st = "enough" if res == "enough" else "short" if res.startswith("short:") else "have"
            merged.append((ing, st))
        rows = merged
    listed = {r[0] for r in rows}
    rows += [(h, "enough") for h in enough if not any(same(h, x) for x in listed) and not any(same(h, x) for x in ex + none)]
    listed |= set(enough)
    rows += [(h, "have") for h in have if not any(same(h, x) for x in listed)]
    rows += [(e, "exclude") for e in ex if not any(same(e, x) for x in listed)]
    rows += [(x, "none") for x in none if not any(same(x, y) for y in listed)]
    return {"rows": rows}


def related_md(ctx: dict, parked: str | None = None) -> tuple[str, list[str]]:
    dish = ctx["dish"]
    rows = plan_view(ctx)["rows"]
    open_ = [i for i, s in rows if s == "open"]
    have = [i for i, s in rows if s == "have"]
    ex = [i for i, s in rows if s == "exclude"]
    lines = [f"**{dish}**에 함께 준비하면 좋은 재료예요 (지금 대화의 {dish} 기준 · 일반 조리 정보)."]
    if open_:
        lines.append("- 준비 재료: " + " · ".join(open_) + " — 집에 있는지 아직 몰라요. 사야 하는 재료만 골라 보세요.")
    if have:
        lines.append("- 있음: " + " · ".join(have) + " — 추가 구매 추천은 보류했어요.")
    if ex:
        lines.append("- 뺌: " + " · ".join(ex))
    if ctx.get("only"):
        lines.append("- 해물은 " + "·".join(ctx["only"]) + "만 쓰기로 했어요.")
    alts = alt_dishes(dish)
    if alts:
        lines.append(
            "\n다른 스타일로 만들어 보고 싶다면(이색 대안 · 기본 재료와 따로): "
            + " · ".join(a["dish"] for a in alts)
            + " — 제품마다 재료·조리법이 달라요."
        )
    if parked:
        lines.append(
            f"\n앞서 하던 **{parked}** 조건은 이 요리에 쓰지 않고 보관했어요 — '{parked} 이어서'라고 하면 돌아가요."
        )
    chips = [f"{i} 추천해 줘" for i in open_[:4]]
    if parked:
        chips.append(f"{parked} 이어서")
    return "\n".join(lines), chips


def have_md(ctx: dict, names: list[str]) -> str:
    dish = ctx["dish"]
    return (
        f"있음으로 표시했어요: **{'·'.join(names)}** — 추가 구매 추천은 보류해요. **{dish}** 계획은 그대로예요 "
        "(양이 충분한지는 확인하지 않았어요)."
    )


def relevant(title: str, words: list[str]) -> bool:
    t = re.sub(r"\s+", "", title or "")
    return any(re.sub(r"\s+", "", w) in t for w in words if w)


_PREP = re.compile(r"준비(?:할|하려|해\s*볼|하고\s*싶|해\s*줘)|만들(?:래|려고?\s*(?:해|하는데)?$|\s*거야|고\s*싶|어\s*볼래)|"
                   r"(?:해|부쳐|구워)\s*먹(?:을래|으려|고\s*싶)")
_PREP_NOT = re.compile(r"레시피|만드는\s*(?:법|방법)|어떻게|방법|추천|찾아|보여|검색|사\s*(?:려|고|야)|살\s*(?:래|거)|가격|얼마|"
                       r"팁|요령|눅눅|바삭|칼로리|뭐야|\?")


def wants_prep(text: str | None) -> bool:
    """'해물파전 2인분 준비할래'·'해물파전 만들래' — 상품·레시피 요청이 아닌 준비 시작 말 (2026-12-13 사용자 PDF)."""
    t = " ".join((text or "").split()).rstrip(" .!~")
    return bool(_PREP.search(t)) and not _PREP_NOT.search(t)


def find(text: str | None) -> str | None:
    """문장 속 요리 이름 — 관계 표의 요리(긴 이름 먼저). '해물파전'이 '파전'보다 먼저."""
    from app.services.trends import together

    flat = re.sub(r"\s+", "", text or "")
    names = sorted((together.relations().get("dishes") or {}), key=len, reverse=True)
    return next((n for n in names if re.sub(r"\s+", "", n) in flat), None)


ROLE_OPTIONAL = {"계란", "달걀"}


def _unit(need: str | None) -> str | None:
    """필요량의 단위 — '300g' → 'g' (양 칸에 숫자만 적으면 이 단위로 읽는다)."""
    m = re.match(r"^\s*\d+(?:\.\d+)?\s*(kg|g|mL|ml|L|개|마리|봉|팩|큰술|컵)\s*$", need or "")
    return m.group(1) if m else None


def _have_label(ctx: dict, name: str) -> str:
    amt = _amount_of(ctx, name)
    g = gap_of(ctx, name)
    if g == "enough":
        return f"충분 · {amt} 있음"
    if g == "near":
        return f"필요량과 비슷 · {amt} 있음"
    if g and g != "unknown":
        return f"{g} 부족 · {amt} 있음"
    if g == "unknown" and approx_of(ctx, name):
        return f"있음 · {amt}"
    if g == "unknown":
        return f"있음 · {amt} (단위 달라 계산 못 함)"
    return f"있음 · {amt}"


def card(ctx: dict, *, mode: str = "full", changed: str | None = None, parked: str | None = None,
         focus: list[str] | None = None) -> dict:
    """화면 블록(ingredient_actions) — 짧은 제목·재료별 행동·접힌 현황 (2026-12-10 사용자 '가독성이 낮아요' · GPT 검토).
    mode=full: 재료 전체 · mode=compact: 있음·뺌을 말한 뒤 — 확인할 재료만 행동, 현황은 접어서."""
    from app.services.recipe_chat import approx

    dish = ctx["dish"]
    rows = plan_view(ctx)["rows"]
    out_rows = []
    for name, st in rows:
        unsure = st == "have" and not gap_of(ctx, name) == "enough"      # 있음만 알고 충분한지는 모르는 재료 — 아직 확인할 것
        if mode == "compact" and st not in ("open", "none", "short") and not unsure and not any(same(name, f) for f in focus or []):
            continue  # 2026-12-13 GPT 검토: 방금 바꾼 재료는 접지 않고 보여 준다 (focus)
        word = re.sub(r"\s*\(.*?\)", "", name).strip() or name   # 버튼 말에는 괄호 설명을 넣지 않는다(오징어(손질 후) → 오징어)
        pt = "은" if "가" <= word[-1] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 else "는"
        need = need_of(ctx, name)
        gap = gap_of(ctx, name) if st == "have" else None
        # 2026-12-16 사용자 승인: 있어요/없어요를 먼저 묻고, 있으면 충분한지·양을, 부족하거나 없으면 상품을 — 한 줄에 기본 버튼 2개까지.
        #   record: 말풍선 없이 기록만 하고 그 줄을 바로 고친다 (상품 검색 없음 — 상품은 [상품 보기]를 누를 때만)
        have = {"label": "있어요", "send": f"{word}{pt} 집에 있어", "record": True}
        none_ = {"label": "없어요", "send": f"{word}{pt} 없어요", "record": True}
        drop = {"label": "빼기", "send": f"{word}{pt} 빼 줘", "record": True, "more": True}
        enough = {"label": "충분해요", "send": f"{word}{pt} 충분해", "record": True}
        shop = {"label": "상품 보기", "send": f"{word} 추천해 줘"}
        qty = {
            "label": "양 입력", "record": True, "send": f"{word}{pt} {{양}} 있어",
            "input": {"example": need if need and re.match(r"^\s*\d", need) else "200g", "unit": _unit(need),
                      "options": approx.options(name, need)},       # 정확히 재지 않아도 되게 — 어림 말을 먼저
            # 앞서 '충분'이라고 했으면 그 판단을 거두고 적은 양으로 다시 본다
            "before": have["send"] if st == "enough" else None,
        }
        more = lambda a: dict(a, more=True)  # noqa: E731
        if st == "open":
            acts = [have, none_, more(shop), drop]
        elif st == "enough" or gap == "enough":
            acts = [more(qty), drop]
        elif gap == "near":                       # 어림으로는 비슷 — 충분한지 손님이 정한다
            acts = [enough, shop, more(qty), drop]
        elif st == "short" or (gap and gap != "unknown"):
            acts = [dict(shop, primary=True), more(enough), more(qty), drop]
        elif st == "have":
            # '약간'처럼 숫자가 없는 필요량은 양을 물어도 견줄 수 없다
            ask_qty = not need or re.search(r"\d", need)
            acts = [enough, qty if ask_qty else more(qty), *([] if _amount_of(ctx, name) else [more(none_)]), more(shop), drop]
        elif st == "none":
            acts = [dict(shop, primary=True), more(have), drop]
        else:
            acts = [{"label": "다시 넣기", "send": f"{word}도 다시 넣을래", "record": True}]
        out_rows.append(
            {
                "name": name,
                "state": st,
                # 레시피를 열었으면 레시피 표기('(선택)')가 기준 — 레시피가 달걀 1개를 넣으면 필수 (2026-12-11 GPT 검토)
                "optional": ("선택" in name) if ctx.get("recipe_items") else name in ROLE_OPTIONAL,
                "need": need,
                "label": (_have_label(ctx, name) if st == "have" and _amount_of(ctx, name) else
                          {"open": "확인 전", "have": "있음 · 양 미확인", "exclude": "뺌", "none": "없음 · 구매 미정",
                           "short": "부족", "enough": ("충분 · 고객 확인" if any(same(name, x) for x in said(ctx, "enough"))
                                                     else "있음 · 충분")}[st]),
                "actions": acts,
            }
        )
    # 2026-12-13 GPT 검토: '있음 2' 대신 준비 판단에 쓰이게 — 충분 · 있음(양 기록) · 양 확인
    enough_ = [n for n, s_ in rows if s_ == "enough"]
    # 2026-12-15 GPT 검토: '한 병'·'조금'처럼 숫자 양이 아니면 남은 양은 모른다 — '있음'으로 세면 확인이 끝난 듯 보인다
    def _known(n):      # 어림 양은 필요량과 견줄 수 있었을 때만 '있음'으로 센다
        return gap_of(ctx, n) not in ("unknown", "near") if approx_of(ctx, n) else _measured(_amount_of(ctx, n))

    have_amt = [n for n, s_ in rows if s_ == "have" and _known(n)]
    have_q = [n for n, s_ in rows if s_ == "have" and not _known(n)]
    ex = [n for n, s_ in rows if s_ == "exclude"]
    nn = [n for n, s_ in rows if s_ in ("none", "short")]
    status = []
    if enough_:
        status.append({"label": "충분", "items": enough_})
    if have_amt:
        status.append({"label": "있음", "items": [f"{n} {_amount_of(ctx, n)}" for n in have_amt]})
    if have_q:
        status.append({"label": "양 확인", "items": [f"{n} ({_amount_of(ctx, n)})" if _amount_of(ctx, n) else n
                                                   for n in have_q]})
    if ex:
        status.append({"label": "뺌", "items": ex})
    if nn:
        status.append({"label": "없음", "items": nn})
    if ctx.get("only"):
        status.append({"label": "해물은", "items": [f"{'·'.join(ctx['only'])}만"]})
    alts = alt_dishes(dish)
    return {
        "dish": dish,
        "mode": mode,
        "title": f"{dish} 준비 재료" if mode == "full" else "확인할 재료",
        "lead": (
            "필요한 재료를 골라 보세요. 집에 있는지 [있어요]·[없어요]로 알려 주세요." if mode == "full" else None
        ),
        # 2026-12-13 GPT 검토: 필요량의 근거 — 기준 배합이 있을 때만 '기본 배합 기준 · 2인분'
        "basis": (f"필요량: {ctx['base']['source']} 기준 · {ctx['base']['servings']}인분 (일반 정보 · 원문 아님)"
                  if ctx.get("base") else None),
        "changed": changed,
        "rows": out_rows,
        # 2026-12-16 사용자: 뺀 재료를 다시 넣을 길이 없었다 — 확인할 재료만 보이는 카드에서도 [다시 넣기]는 펼쳐 둔다
        "excluded": [{"name": n, "send": f"{re.sub(r'\s*\(.*?\)', '', n).strip() or n}도 다시 넣을래"} for n in ex
                     if not any(r["name"] == n for r in out_rows)],
        "summary": " · ".join(f"{g['label']} {len(g['items'])}" for g in status if g["label"] != "해물은") or None,
        "status": status,
        "alts": (
            {
                "title": "다른 스타일로 만들어 보기",
                "items": [a["dish"] for a in alts],
                "note": "기본 재료와 따로 — 제품마다 재료·조리법이 달라요",
            }
            if alts and mode == "full"
            else None
        ),
        "parked": (f"앞서 하던 {parked} 조건은 보관했어요 — '{parked} 이어서'라고 하면 돌아가요." if parked else None),
        "tip": (f"{dish} 바삭하게 굽는 팁" if "전" in dish or "파전" in dish else None),
    }


def _measured(amount: str | None) -> bool:
    """숫자와 단위로 적은 양인가 ('1kg'·'300g' 예 · '한 병'·'조금' 아니오)."""
    return bool(amount) and bool(re.search(r"\d", str(amount)))
