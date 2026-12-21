"""맛·식감 취향을 조건으로 — '달달하고 쫀득한 거. 너무 느끼한 건 싫어.' (2026-12-20 시험 PDF '1번 새로운 발견').

전에는 '입맛'·'느끼한'을 검색어로 보내거나 식품 이름을 되물었다. 취향은 검색어가 아니라 조건이다.

- 읽는 것: 좋아하는 맛·식감(want) · 피하고 싶은 것(avoid) · '인기보다 입맛'(taste_first) · '다른 느낌으로'(other)
  · '없으면 없다고 해'(strict — 답하는 방침).
- 판정은 **상품명 표기로만**: 맞음(표기 있음) / 모름(표기 없음 — 없다는 뜻 아님) / 피함(피하고 싶다고 한 표기가 있음).
  이름만 보고 맛을 짐작하지 않는다 (슈톨렌이 버터 빵이라 느끼하다고 단정하지 않음).
- '느끼한 건 싫어'를 크림·버터·유제품 전체 제외(알레르기 같은 필수 조건)로 키우지 않는다 — 표기가 있는 상품만 뒤로 뺀다.
- 인기보다 입맛: 트렌드 근거는 지우지 않고 보조 정보로 둔다 (조건에 맞는 순서가 먼저).
"""

from __future__ import annotations

import re

# 이름 · 손님 말(좋아함) · 상품명 표기
ATTRS: dict[str, dict] = {
    "sweet": {
        "label": "달콤",
        "say": r"달달|달콤|단맛|단\s*(?:거|것|쪽)|스위트|(?<![가-힣])달고(?!나)",
        "mark": r"달콤|달달|꿀|시럽|초코|초콜릿|카라멜|캐러멜|딸기|단팥|팥|흑당|연유|허니|슈가|설탕|잼|머랭|케이크|쿠키|약과|양갱",
    },
    "chewy": {
        "label": "쫀득",
        "say": r"쫀득|쫄깃|찰진|찰떡|모찌|말랑",
        "mark": r"쫀득|쫄깃|찹쌀|모찌|떡|젤리|구미|말랭이|곶감|쫀드기|양갱|누가|인절미|약과|마카롱|츄잉|캐러멜",
    },
    "crispy": {
        "label": "바삭",
        "say": r"바삭|파삭|크리스피|아삭",
        "mark": r"바삭|크리스피|칩|크래커|쿠키|스낵|강정|부각|과자|비스킷|웨하스|머랭",
    },
    "savory": {
        "label": "고소",
        "say": r"고소",
        "mark": r"고소|견과|땅콩|아몬드|호두|캐슈|피스타치오|참깨|흑임자|누룽지|들깨|곡물|오트|그래놀라",
    },
    "spicy": {
        "label": "매콤",
        "say": r"매콤|매운\s*(?:거|것|쪽|맛)|얼큰|칼칼",
        "mark": r"매운|매콤|불닭|청양|마라|핫\s*칠리|땡초",
    },
    # 2026-12-21 남은 빈틈 '담백한 걸로' — 어떤 종류가 담백한지는 자료가 없어 상품명에 '담백'이라고 적힌 것만 확인으로 친다
    "mild": {"label": "담백", "say": r"담백", "mark": r"담백"},
}
# 피하고 싶은 것 (말 → 상품명 표기)
AVOIDS: dict[str, dict] = {
    "greasy": {
        "label": "느끼한 것",
        "say": r"느끼|기름(?:진|기|지)",
        "mark": r"버터|크림|치즈|생크림|마스카포네|휘핑|라드|튀김|크림치즈|마요",
    },
    "too_sweet": {
        "label": "너무 단 것",
        "say": r"(?:너무|많이|엄청)\s*단\s*(?:거|것|건)|달기만|단\s*건|덜\s*단|달지\s*않",
        "mark": r"꿀|시럽|연유|슈가|설탕\s*코팅|카라멜|캐러멜|초코\s*코팅",
    },
    "spicy": {"label": "매운 것", "say": r"매운\s*(?:거|것|건)|매운\s*맛", "mark": ATTRS["spicy"]["mark"]},
    # 2026-12-21 기본 연속 대화 16: '쫀득한 건 좋은데 이에 너무 달라붙는 건 싫어' — 쫀득 선호는 두고 끈적임만 피한다
    "sticky": {"label": "이에 너무 달라붙는 것", "say": r"달라붙|들러붙|끈적", "mark": r"끈적"},
    # 2026-12-21 사용자 PDF '간식': '떡 전부 싫다는 건 아니고 콩고물 많이 묻은 게 싫어' — 떡이 아니라 고물이 많은 것
    "powder": {
        "label": "콩고물 많이 묻은 것",
        "say": r"(?:고물|콩가루|가루)\S{0,2}\s*(?:너무\s*|좀\s*)?(?:많|잔뜩|범벅|묻|날리)",
        "mark": r"콩고물|콩가루",
    },
}
# '로우슈가 잼'의 슈가, '무설탕'의 설탕은 단맛을 피하는 표기다 (2026-12-21)
LESS_SWEET = re.compile(r"무가당|무설탕|저당|저당질|당\s*제로|제로\s*슈가|슈가\s*(?:프리|제로)|로우\s*슈가|설탕\s*무첨가|덜\s*단")
_NEG = r"(?:싫|시러|별로|별루|말고|빼|제외|안\s*좋|못\s*먹|피하|부담|패스|사절|노노|질색)"
_BOTH_NO = re.compile(
    rf"(?P<a>[가-힣]*(?:한|운|은|는|단|달달|짠))\s*(?:거|것|건|맛)\s*(?:이랑|랑|하고|과|와|이나|나)\s+(?P<b>[가-힣]+\s*(?:거|것|건)\S?\s*(?:둘\s*다\s*|다\s*|모두\s*)?(?P<no>{_NEG}).*)"
)
_NOT_GREASY = re.compile(r"(?:안|덜)\s*느끼|느끼하지\s*(?:는\s*|만\s*)?않")
_NOT_STICKY = re.compile(r"(?:안|덜)\s*끈적|끈적이지\s*(?:는\s*|만\s*)?않|달라붙지\s*(?:는\s*|만\s*)?않")  # '느끼하지 않은 간식' (2026-12-20)
# 2026-12-21 남은 빈틈: '안'·'덜'이 앞에 오는 부정 — '안 달고 쫀득한 거'를 달콤 선호로, '안 매운 걸로'를 못 읽었다.
#   '안'은 낱말 머리에서만 ('만 원 안으로'의 '안'이 아니다)
_PRE = r"(?<![가-힣])(?<!원\s)(?:안|덜)\s*"
_NOT = {
    "too_sweet": re.compile(rf"{_PRE}(?:달(?:고|아|게|지|달|콤)|단\s*(?:거|것|건|걸|맛|쪽|간식))"),
    "spicy": re.compile(rf"{_PRE}(?:맵|매운|매콤)|맵지\s*(?:는\s*|만\s*)?않"),
}
# 2026-12-21 처음 보는 문장: '안 바삭한 건 별로' — 부정이 두 번이면 그 맛을 좋아한다는 말
def _twice(key: str) -> str:
    say = r"맵|매운|매콤" if key == "spicy" else ATTRS[key]["say"]
    return rf"{_PRE}(?:{say})[가-힣]{{0,4}}\s*(?:거|것|건|걸)[가-힣]?\s*(?:좀\s*|진짜\s*)?{_NEG}"


# '달달구리한 것도 패스'·'달콤한 건 별로' — 단맛을 피한다 (달콤 선호로 읽지 않는다)
_SWEET_NO = re.compile(rf"(?:달달|달콤|단맛)[가-힣]{{0,4}}\s*(?:(?:거|것|건|걸)[가-힣]?\s*)?(?:좀\s*|진짜\s*)?{_NEG}")
# '크림은 조금 들어가도 돼' — 피하던 것을 푼다
_RELAX = {
    # 2026-12-21 시험 2-3·기본 9: '크림은 조금 들어가도 괜찮아'는 느끼함 기피를 푸는 말이 아니다 — 그 표기만 허용 (snack_talk.allow)
    "greasy": re.compile(r"느끼한\s*(?:거|것|건)?\S{0,3}\s*(?:조금|약간|좀)?\S?\s*(?:들어가도|있어도|괜찮|상관\s*없)")
}
_TWIN = {"too_sweet": "sweet", "spicy": "spicy"}  # 피할 것 → 같은 맛의 좋아함
_TASTE_FIRST = re.compile(
    r"(?:많이\s*팔리는|잘\s*팔리는|인기|유행|뜨는|많이\s*찾는)\S{0,4}\s*(?:거|것)?\s*(?:보다|말고|보단|대신).{0,12}(?:입맛|취향)"
    r"|(?:내|제)\s*(?:입맛|취향)(?:에|대로|으로|이)|입맛\s*(?:대로|위주|기준)|취향\s*(?:대로|위주|기준)"
)
_OTHER = re.compile(
    r"다른\s*(?:느낌|스타일|종류|계열|맛|쪽|방향|분위기|것도|거도|걸로)|색다른|분위기\s*(?:바꿔|다른)|(?:느낌|방향)\s*(?:을|를)?\s*바꿔"
)
_STRICT = re.compile(
    r"(?:없다면|없으면)\s*(?:그냥|솔직하게|굳이)?\s*(?:없다고|말해|솔직)|억지로\s*(?:고르지|추천하지|끼워|채우지|찾지|하지|권하지|보여\s*주지|맞추지)|"
    r"(?:조건|맞는\s*(?:게|것|거))\S{0,4}\s*없으면\s*없다|못\s*찾\S{0,2}면\s*못\s*찾았다"
)


def read(text: str) -> dict | None:
    """{'want': [...], 'avoid': [...], 'taste_first', 'other', 'strict'} 중 알아들은 것. 하나도 없으면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 80:
        return None
    # '너무 단 거랑 느끼한 건 둘 다 별로야' — 이어 붙인 앞말에도 같은 부정이 걸린다 (2026-12-21: 단맛을 좋아한다고 읽었다)
    t = _BOTH_NO.sub(lambda m: f"{m['a']} 거 {m['no']}, {m['b']}", t)
    out: dict = {}
    avoid = []
    for key, a in AVOIDS.items():
        if (
            re.search(rf"(?:{a['say']})\S{{0,6}}\s*(?:\S+\s*){{0,2}}?{_NEG}", t)
            or re.search(rf"{_NEG}\S*\s*(?:{a['say']})", t)
            or (key == "greasy" and _NOT_GREASY.search(t))
            or (key == "sticky" and _NOT_STICKY.search(t))
            or (key in _NOT and _NOT[key].search(t))
            or (key == "too_sweet" and _SWEET_NO.search(t))
        ) and not (key in _TWIN and re.search(_twice(_TWIN[key]), t)):
            avoid.append(key)
    # '너무 단 건 싫어'의 '단'을 달콤 선호로 읽지 않게 — 피하는 말에 쓰인 맛은 좋아함에서 뺀다
    want = []
    for key, a in ATTRS.items():
        if re.search(_twice(key), t):
            want.append(key)
            continue
        if key == "spicy" and "spicy" in avoid:
            continue
        if key == "sweet" and "too_sweet" in avoid:
            continue
        if (
            re.search(a["say"], t)
            and not re.search(rf"(?:{a['say']})\S{{0,4}}\s*(?:(?:거|것|건)[가-힣]?)?\s*{_NEG}", t)
            and not re.search(rf"{_PRE}(?:{a['say']})", t)  # '안 쫀득한 거'는 쫀득 선호가 아니다
        ):
            want.append(key)
    if want:
        out["want"] = want
    if avoid:
        out["avoid"] = avoid
    if _TASTE_FIRST.search(t):
        out["taste_first"] = True
    if _OTHER.search(t):
        out["other"] = True
    if _STRICT.search(t):
        out["strict"] = True
    relax = [k for k, rx in _RELAX.items() if rx.search(t)]
    if relax:
        out["relax"] = relax
        out["avoid"] = [a for a in out.get("avoid") or [] if a not in relax]
        if not out["avoid"]:
            out.pop("avoid")
    return out or None


def merge(conds: dict, got: dict) -> dict:
    """조건에 더한다 (이미 있는 것은 그대로, 피함과 좋아함이 부딪히면 새 말이 이긴다)."""
    c = dict(conds or {})
    want = [w for w in c.get("want") or [] if w not in (got.get("avoid") or [])]
    avoid = [a for a in c.get("avoid") or [] if a not in (got.get("want") or []) and a not in (got.get("relax") or [])]
    c["want"] = list(dict.fromkeys([*want, *(got.get("want") or [])]))
    c["avoid"] = list(dict.fromkeys([*avoid, *(got.get("avoid") or [])]))
    for k in ("taste_first", "strict"):
        if got.get(k):
            c[k] = True
    if not c["want"]:
        c.pop("want")
    if not c["avoid"]:
        c.pop("avoid")
    return c


def verdict(title: str, conds: dict) -> tuple[str, list[str], list[str]]:
    """('ok'|'unknown'|'avoid', 확인된 맛, 피하는 표기). ok = 원하는 맛이 모두 상품명에 있음."""
    t = title or ""
    hits = [ATTRS[k]["label"] for k in conds.get("want") or [] if re.search(ATTRS[k]["mark"], t)]
    hits += [ATTRS[k]["label"] for k in conds.get("loose") or [] if re.search(ATTRS[k]["mark"], t)]
    plain = LESS_SWEET.sub(" ", t)
    allow = conds.get("allow") or []    # '크림은 조금 괜찮아' — 그 표기는 피할 표기로 치지 않는다
    bad = [
        m
        for k in conds.get("avoid") or []
        if (m := next((x[0] for x in re.finditer(AVOIDS[k]["mark"], plain) if not any(a in x[0] for a in allow)), None))
    ]
    if bad:
        return "avoid", hits, bad
    want = conds.get("want") or []
    got = [ATTRS[k]["label"] for k in want if re.search(ATTRS[k]["mark"], t)]
    loose = conds.get("loose") or []
    loose_ok = not loose or any(re.search(ATTRS[k]["mark"], t) for k in loose)
    if (want or loose) and len(got) == len(want) and loose_ok:
        return "ok", hits, []
    return "unknown", hits, []


def label(conds: dict) -> str | None:
    parts = [ATTRS[k]["label"] for k in conds.get("want") or []]
    s = "·".join(parts)
    if conds.get("loose"):
        s = (s + " · " if s else "") + "식감은 " + "·".join(ATTRS[k]["label"] for k in conds["loose"]) + " 다 괜찮음"
    av = [AVOIDS[k]["label"] for k in conds.get("avoid") or []]
    if av:
        s = (s + ", " if s else "") + " · ".join(av) + "은 피하기"
    return s or None


def name_fits(name: str, conds: dict) -> bool:
    """식품 이름만으로 원하는 맛 중 하나라도 표기에 닿는가 ('약과' → 달콤·쫀득). 피하는 표기가 있으면 False."""
    if any(re.search(AVOIDS[k]["mark"], name or "") for k in conds.get("avoid") or []):
        return False
    want = (conds.get("want") or []) + (conds.get("loose") or [])
    return not want or any(re.search(ATTRS[k]["mark"], name or "") for k in want)


ASK_TASTE = (
    "좋아요, **인기보다 입맛** 기준으로 볼게요. 트렌드 근거는 참고로만 남겨 둘게요. "
    "어떤 맛이나 식감이 좋으세요? 예를 들어 **달달·쫀득**, **바삭·고소**, **매콤**처럼 말씀해 주시면 그 기준으로 다시 고를게요."
)
TASTE_CHIPS = ["달달하고 쫀득한 거", "바삭하고 고소한 거", "매콤한 거"]
