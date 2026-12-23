"""식품 개념 비교 — '잼과 스프레드 차이점이 뭐야?' (2026-12-21 사용자 시험).

무엇이 잘못됐나: 차이를 묻는 말이 검색 관문을 지나 '잼과'(조사 '과'를 못 뗌)로 상품을 찾았고, 해외 직구 칸에는 잼이 아니라
잼 보관용 빈 병이 나왔다. 손님은 상품이 아니라 **두 식품이 어떻게 다른지**를 물었다.

처리 순서
    문장에서 비교 대상 두 개(A·B)를 찾는다 — 아래 표에 있는 식품 개념만 ('과·와·랑·하고·vs·대신'은 신호일 뿐 무조건 자르지 않는다)
    → 비교 종류: 개념(차이·포함) · 영양(당류·지방 — 종류 이름만으로 판단 안 함) · 대체(같은 양·대신) · 용도
    → 상품 검색 없이 답한다. 표에 없는 개념이면 지어내지 않고 모른다고 말한다.
    → 이어지는 말('피스타치오 스프레드 얘기야' · '쿠키 속에 넣으려고' · '잼이랑 같은 양 넣으면 돼?')은 같은 비교 안에서 받는다.
    → '조건 맞는 상품 찾아줘'에서야 상품 검색으로 넘긴다 (좁힌 대상으로).

표의 설명은 식품 분류의 일반적인 정의만 쓴다 (식품공전 잼류 구분 · Codex 잼 규격처럼 공개된 분류).
제품별 당류·지방·함량은 말하지 않는다 — 그건 원재료·영양표시로만 확인한다.
"""

from __future__ import annotations

import re

# 개념: 부르는 말 · 한 줄 정의 · 대표 예 · 비교할 때 볼 표시
CONCEPTS: dict[str, dict] = {
    "잼": {
        "say": r"잼(?!병|\s*병)",
        "what": "과일(또는 과일 퓨레)에 당류를 넣고 졸여 걸쭉하게 만든 식품",
        "ex": "딸기잼·살구잼",
        "check": "과일 함량·당류·질감",
    },
    "마멀레이드": {
        "say": r"마멀레이드|마말레이드",
        "what": "오렌지·유자 같은 감귤류로 만든 잼류 — 껍질이 함께 들어간 제품이 많아요",
        "ex": "오렌지 마멀레이드",
        "check": "과일·껍질 함량·당류",
    },
    "스프레드": {
        "say": r"스프레드",
        "what": "빵·크래커 등에 **발라 먹는 제품을 넓게 부르는 말** — 과일·견과·초콜릿·유제품 등 주원료가 제품마다 달라요",
        "ex": "과일 스프레드·견과(땅콩·피스타치오) 스프레드·초콜릿 스프레드",
        "check": "주원료·당류·지방·질감",
    },
    "버터": {
        "say": r"(?<!땅콩)(?<!피넛)버터",
        "what": "우유의 지방(크림)을 모아 굳힌 유제품",
        "ex": "가염·무염 버터",
        "check": "유지방 함량·가염 여부",
    },
    "마가린": {
        "say": r"마가린",
        "what": "식물성 유지 등을 주원료로 버터와 비슷하게 만든 가공 유지",
        "ex": "제과용·가정용 마가린",
        "check": "원료 유지 종류",
    },
    "땅콩버터": {
        "say": r"땅콩\s*버터|피넛\s*버터",
        "what": "볶은 땅콩을 갈아 만든 스프레드 — 이름에 '버터'가 있지만 유제품 버터와는 다른 식품",
        "ex": "크리미·크런치 땅콩버터",
        "check": "땅콩 함량·당류·첨가 유지",
    },
    "생크림": {
        "say": r"생크림|유크림",
        "what": "우유에서 지방을 분리한 크림 (동물성)",
        "ex": "휘핑용·요리용 생크림",
        "check": "유지방 함량",
    },
    "휘핑크림": {
        "say": r"휘핑\s*크림",
        "what": "거품을 내기 위한 크림 — 우유 크림으로 만든 것도 있고 식물성 유지로 만든 것도 있어요",
        "ex": "동물성·식물성 휘핑크림",
        "check": "원재료(유크림인지 식물성 유지인지)",
    },
    "꿀": {
        "say": r"(?<![가-힣])꿀(?!떡|고구마|사과|배|호떡|빵)",
        "what": "꿀벌이 꽃꿀 등을 모아 저장한 것",
        "ex": "아카시아꿀·잡화꿀",
        "check": "꿀 종류·원산지",
    },
    "조청": {
        "say": r"조청",
        "what": "쌀 같은 곡류를 엿기름으로 삭힌 뒤 졸인 묽은 엿",
        "ex": "쌀조청",
        "check": "원료 곡류",
    },
    "물엿": {
        "say": r"물엿",
        "what": "전분을 분해해 만든 끈기 있는 당류 시럽",
        "ex": "요리용 물엿",
        "check": "원료·당류",
    },
    "올리고당": {
        "say": r"올리고당",
        "what": "전분이나 설탕 등에서 만든 당류 제품 — 제품마다 올리고당 함량이 달라요",
        "ex": "요리용 올리고당",
        "check": "올리고당 함량 표시",
    },
}

# 두 개념의 관계 — 같은 쌍은 한 번만 (순서 무관)
RELATION: dict[frozenset, str] = {
    frozenset(
        {"잼", "스프레드"}
    ): "**잼도 일상적인 의미에서는 스프레드의 한 종류**로 볼 수 있어요. 스프레드는 '발라 먹는 용도'를, 잼은 '과일을 졸인 식품 종류'를 가리키는 말이라 기준이 달라요.",
    frozenset(
        {"잼", "마멀레이드"}
    ): "**마멀레이드는 잼류의 한 종류**예요. 감귤류로 만든 것을 따로 마멀레이드라고 불러요.",
    frozenset({"마멀레이드", "스프레드"}): "마멀레이드도 빵에 발라 먹으니 넓은 의미의 스프레드에 들어가요.",
    frozenset(
        {"버터", "마가린"}
    ): "쓰임은 비슷하지만 **원료가 달라요** — 버터는 우유 지방, 마가린은 주로 식물성 유지예요.",
    frozenset(
        {"땅콩버터", "버터"}
    ): "이름만 비슷하고 **다른 식품**이에요 — 땅콩버터는 땅콩을 간 스프레드, 버터는 유제품이에요.",
    frozenset({"땅콩버터", "스프레드"}): "**땅콩버터는 견과 스프레드의 한 종류**예요.",
    frozenset(
        {"생크림", "휘핑크림"}
    ): "겹치는 말이에요 — 거품용 생크림을 휘핑크림이라고도 부르지만, **식물성 휘핑크림은 생크림이 아니에요**. 원재료 표시로 구분해요.",
    frozenset(
        {"꿀", "조청"}
    ): "둘 다 단맛을 내는 데 쓰지만 **원료가 달라요** — 꿀은 꿀벌이 모은 것, 조청은 곡류를 삭혀 졸인 것이에요.",
    frozenset(
        {"물엿", "올리고당"}
    ): "둘 다 요리에 단맛·윤기를 내는 데 쓰는 당류 제품이에요. 이름보다 **원재료·당류 표시**로 비교해요.",
    frozenset(
        {"물엿", "조청"}
    ): "둘 다 엿 계열이지만 조청은 곡류를 엿기름으로 삭혀 만들고, 물엿은 전분을 분해해 만든 시럽이에요.",
}

_ASK = re.compile(
    r"차이|별개|다른\s*점|다른\s*거|뭐가\s*다른|다른\s*건(?:데|가|지)|뭐가\s*달라|어떻게\s*달라|무엇이\s*달라|다르(?:지|니|나|냐|ㄴ가|ㄴ지|게)|달라\s*\?|같은\s*거(?:야|예요|에요|니|냐)"
    r"|포함(?:되|돼|이)|속하|일종|종류(?:야|예요|에요|인가|냐|니)|\bvs\b|대신\s*(?:써|쓰|넣)"
)
_SUGAR = re.compile(
    r"덜\s*달|더\s*달|(?:덜|더)\s*단\s*(?:건|것|게)|당류|당\s*(?:이|은)?\s*(?:적|많|낮|높)|설탕\s*(?:이|은)?\s*(?:적|많)|칼로리|열량|지방\s*(?:이|은)?\s*(?:적|많)|덜\s*느끼|건강"
)
_SUB = re.compile(r"같은\s*양|대신\s*(?:\S{1,6}\s*)?(?:써|쓰|넣)|바꿔\s*(?:써|넣)|대체|비율")
_USE = re.compile(r"(?:에|으로|로)\s*(?:넣으려|넣을|쓰려|쓸|바르려|바를)|용도|속\s*재료|속재료|토핑")
_NARROW = re.compile(r"(?:얘기|이야기|말한|말하는)\s*(?:거|건)?\S{0,3}|기준(?:으로|이야|이에요)")
_FIND = re.compile(
    r"(?:상품|제품)\S{0,2}\s*(?:찾아|보여|추천|골라)|(?:찾아|추천해|보여|골라)\s*(?:줘|주세요|줄래|봐|주실)|살\s*만한"
    r"|추천\s*(?:좀|부탁|받|할\s*만한|요|$)|(?:추천|골라)\s*해?\s*봐"
)
_NOT_CONTAINER = re.compile(r"(?:병|용기|보관병|유리병|빈\s*병|통)\s*(?:말고|빼고|제외)|먹는\s*(?:제품|것|거)만")


def concepts_in(text: str) -> list[str]:
    """문장에 나온 개념 (앞에 나온 순서, '땅콩버터'가 있으면 '버터'는 따로 세지 않는다)."""
    t = text or ""
    hits = []
    for k, c in CONCEPTS.items():
        if m := re.search(c["say"], t):
            hits.append((m.start(), k))
    keys = [k for _i, k in sorted(hits)]
    if (
        "땅콩버터" in keys
        and "버터" in keys
        and not re.search(r"(?<!땅콩)(?<!피넛)(?<!땅콩\s)버터", t.replace("땅콩버터", ""))
    ):
        keys.remove("버터")
    return keys


def read(text: str) -> dict | None:
    """새 비교 질문 — {'a','b','kind'}. 두 개념이 표에 있고 비교 신호가 있을 때만."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60:
        return None
    keys = concepts_in(t)
    if len(keys) < 2 or not (_ASK.search(t) or _SUGAR.search(t) or _SUB.search(t)):
        return None
    kind = (
        "sugar" if _SUGAR.search(t) else "sub" if _SUB.search(t) and not re.search(r"차이|다른\s*점", t) else "concept"
    )
    more = keys[2:] if kind == "concept" else []  # '그리고 마멀레이드랑은 또 어떻게 달라요?' (2026-12-21)
    return {"a": keys[0], "b": keys[1], "kind": kind} | ({"more": more} if more else {})


def _other_food(t: str) -> bool:
    from app.services.chat import say_trim, search_gate

    # 찾는 말 바로 앞이 식품 이름일 때만 ('딸기 들어간 거 추천해줘'는 견주던 것 안의 재료다)
    m = re.search(r"([가-힣]{2,})\s*(?:좀\s*)?(?:추천|찾아|골라)", t)
    return bool(m) and not search_gate._meta_word(m[1]) and say_trim.is_food(search_gate._JOSA.sub("", m[1]))


def follow(text: str, cmp: dict) -> dict | None:
    """비교 중의 이어지는 말 — {'kind': sugar|sub|use|narrow|find|container|concept, ...}. 아니면 None."""
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or not cmp:
        return None
    keys = concepts_in(t)
    if _NOT_CONTAINER.search(t):
        return {"kind": "container"}
    if _FIND.search(t) and not _ASK.search(t):
        # '그럼 스프레드로 추천해 줘' — 둘 중 하나를 말했으면 그쪽을 찾는다 (둘 다·말 없음이면 어느 쪽인지 묻는다)
        said = [k for k in keys if not re.search(rf"(?:{CONCEPTS[k]['say']})\s*(?:은|는)?\s*(?:말고|빼고|대신)", t)]
        if not said and re.search(r"바르|발라", t) and "스프레드" in (cmp.get("a"), cmp.get("b")):
            return {"kind": "find", "key": "스프레드", "use": "spread"}  # '빵에 바르기 좋은 걸로 추천해봐'
        if not keys and _other_food(t):
            return None  # '그럼 두부 추천해줘' — 견주던 것이 아닌 식품이면 평소 검색이 받는다 (2026-12-21)
        return {"kind": "find", "key": said[0]} if len(said) == 1 else {"kind": "find"}
    if _SUGAR.search(t) or re.search(r"둘\s*중", t) and re.search(r"적은|많은|낮은|높은|좋은", t):
        return {"kind": "sugar"}
    if _SUB.search(t):
        return {"kind": "sub"}
    if _USE.search(t):
        m = re.search(r"([가-힣]+?)\s*(속|안|위)?\s*(?:에|으로|로)\s*(넣|쓰|쓸|바르|바를)", t)
        if not m:
            use = "속재료" if re.search(r"속\s*재료|속재료", t) else "토핑" if "토핑" in t else "말씀하신 용도"
        elif m[3].startswith("바"):
            use = f"{m[1]}에 바르기"
        else:
            use = f"{m[1]} 속재료" if m[2] == "속" else f"{m[1]}에 넣기"
        return {"kind": "use", "use": use}
    if _NARROW.search(t) and keys:
        m = re.search(r"([가-힣A-Za-z]+\s*)?(" + "|".join(CONCEPTS[k]["say"] for k in keys) + ")", t)
        return {"kind": "narrow", "key": keys[0], "detail": re.sub(r"\s+", " ", (m.group(0) if m else keys[0])).strip()}
    if keys and _ASK.search(t):
        other = [k for k in keys if k not in (cmp.get("a"), cmp.get("b"))]
        if len(keys) >= 2:
            return {"kind": "concept", "a": keys[0], "b": keys[1]}
        if other:
            return {"kind": "concept", "a": other[0], "b": cmp.get("b") if other[0] != cmp.get("b") else cmp.get("a")}
    return None


def _j(word: str, pair: str) -> str:
    """받침에 맞는 조사 — pair 는 '과와'·'은는'·'을를'·'이가' (받침 있을 때 앞 글자)."""
    c = ord((word or " ")[-1]) - 0xAC00
    return word + (pair[0] if 0 <= c < 11172 and c % 28 else pair[1])


# ── 답 ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _row(k: str) -> str:
    c = CONCEPTS[k]
    return f"- **{k}**: {c['what']} (예: {c['ex']})"


SPREAD_NOTE = (
    "빵에 발라 드실 거라 **스프레드**로 찾았어요. 과일 맛을 원하시면 '잼으로 찾아줘'라고 말씀해 주세요."
)


def _many_md(keys: list[str]) -> tuple[str, list[str]]:
    """셋 이상 — 하나씩 정의하고, 표에 있는 관계만 덧붙인다."""
    pairs = [frozenset({x, y}) for i, x in enumerate(keys) for y in keys[i + 1 :]]
    rel = [f"- {RELATION[p]}" for p in pairs if p in RELATION]
    lines = [f"**{'·'.join(keys)}**의 차이를 정리하면 이래요.", *map(_row, keys)]
    if rel:
        lines.append("\n서로의 관계는 이래요.\n" + "\n".join(rel))
    lines.append("\n이름만으로 어느 쪽이 덜 달다고 정할 수는 없어요. 제품의 원재료·영양표시로 확인해요.")
    return "\n".join(lines), ["빵에 바를 거야", "조건 맞는 상품 찾아줘"]


def concept_md(a: str, b: str, more: list[str] | None = None) -> tuple[str, list[str]]:
    if more:
        return _many_md([a, b, *more])
    rel = RELATION.get(frozenset({a, b}))
    lines = [
        f"**{_j(a, '과와')[:-1]}**{_j(a, '과와')[-1]} **{b}**의 차이를 정리하면 이래요."
        if a != b
        else f"**{a}** 정리예요.",
        _row(a),
    ]
    if b != a:
        lines.append(_row(b))
    if rel:
        lines.append("\n" + rel)
    lines.append(
        f"\n비교할 때는 {_j(a, '은는')} {CONCEPTS[a]['check']}, {_j(b, '은는')} {CONCEPTS[b]['check']}을 보면 돼요. "
        "이름만으로 어느 쪽이 덜 달거나 가볍다고 정할 수는 없어요 — 제품의 원재료·영양표시로 확인해요."
    )
    lines.append("\n어디에 쓰실 건가요? (빵에 바르기 · 디저트 속재료 등) 용도를 알려 주시면 그 기준으로 볼게요.")
    return "\n".join(lines), ["빵에 바를 거야", "쿠키 속에 넣으려고", "조건 맞는 상품 찾아줘"]


def sugar_md(cmp: dict) -> str:
    a = cmp.get("detail") or cmp.get("a")
    b = cmp.get("b") if not cmp.get("detail") or cmp.get("detail_of") != "b" else cmp.get("a")
    return (
        f"**종류 이름만으로는 정할 수 없어요.** {_j(a, '과와')} {b} 모두 제품마다 당류·지방 배합이 달라서, "
        "'스프레드라서 덜 달다'거나 '잼이라서 더 달다'고 말할 수 없어요. "
        "같은 중량(예: 100g) 기준 **영양표시의 당류·지방**을 나란히 봐야 해요. "
        "비교할 두 제품을 알려 주시면 표시된 정보로만 견줘 드릴게요."
    )


def sub_md(cmp: dict) -> str:
    use = f" ({cmp['use']})" if cmp.get("use") else ""
    a, b = cmp.get("a"), cmp.get("detail") or cmp.get("b")
    return (
        f"**같은 양으로 바꿔도 된다고 단정할 수는 없어요**{use}. {_j(a, '과와')} {_j(b, '은는')} 제품마다 수분·당류·지방 배합과 되기가 달라서 "
        "같은 양을 넣어도 단맛·질감·굽는 동안 퍼지는 정도가 달라질 수 있어요. "
        "쓰시려는 **레시피의 기준 재료**와 **바꿔 넣을 제품**을 알려 주시면, 원재료·영양표시로 무엇이 다른지 짚어 드릴게요."
    )


def use_md(cmp: dict) -> str:
    what = cmp.get("detail") or cmp.get("b") or "그 재료"
    return (
        f"**{cmp['use']}**로 쓰신다는 거죠 — 용도로 기억해 둘게요. 속재료로 쓰실 때는 {what}의 **되기(흐르는지)·당류·지방**이 결과에 영향을 줘요. "
        "이건 제품과 레시피마다 달라서, 쓰시려는 제품을 정하시면 원재료 표시로 확인해 드릴게요."
    )


def narrow_md(cmp: dict) -> str:
    d = cmp["detail"]
    k = cmp["key"]
    other = cmp.get("a") if k == cmp.get("b") else cmp.get("b")
    return (
        f"**{d}**로 좁혀서 볼게요. {_j(d, '은는')} 이름의 재료를 넣은 {k}이고, {_j(other, '과와')}는 **주원료부터 달라요**. "
        f"다만 {d}도 제품마다 {d.replace(k, '').strip() or '주원료'} 함량·당류·유지 배합이 달라서 원재료 표시로 확인해야 해요."
    )


def unknown_md(text: str) -> str:
    return (
        "두 식품의 일반적인 차이는 아직 정리해 둔 자료가 없어서 지어내 답하지 않을게요. "
        "특정 상품 두 개를 비교하시려면 상품 이름을 알려 주세요 — 표시된 원재료·가격·양으로 견줘 드릴게요."
    )


def find_query(cmp: dict, key: str | None = None) -> str | None:
    """좁힌 대상 → 이번 문장에서 말한 쪽(key) → None (어느 쪽인지 묻는다). 좁힌 것과 다른 쪽을 말했으면 말한 쪽."""
    if key and key != cmp.get("key"):
        return key
    return cmp.get("detail") or key


CONTAINER_MD = "네, **먹는 제품만** 볼게요. 잼병·보관 용기 같은 도구는 식품 추천에서 뺄게요."

# 식품 검색 결과에서 뺄 용기·도구 (상품명 기준) — 해외 직구 'jam jar' 검색에서 빈 병이 나왔다 (2026-12-21)
CONTAINER_TITLE = re.compile(
    r"(?:빈\s*병|공병|보관\s*병|보관병|유리\s*병|유리병|밀폐\s*용기|보관\s*용기|잼\s*병|잼병)(?!.*(?:잼|꿀|소스)\s*\d)"
    r"|\b(?:empty|mason|canning|storage)\s+jars?\b|\bjars?\s+(?:with\s+lids?|set|only)\b|\b(?:lids|jar\s+opener|funnel|dispenser)\b",
    re.I,
)
