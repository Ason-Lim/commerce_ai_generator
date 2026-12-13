"""상품 종류 거르기 — 재료를 찾는데 완제품·도구·다른 원료가 같은 비교에 섞이지 않게 (2026-12-10 사용자 PDF '찐빵 만드는 밀가루는?').

문제(PDF): '찐빵 만드 밀가루' 검색 결과에서 쌀가루(상품명 '중력분')가 100g당 최저 1위, 완제품 찐빵 2개가 '다른 선택',
네이버 결과에는 반죽 성형기까지 — 검색 결과를 그대로 견주면 단가 비교가 틀린다.
→ 가격을 견주기 전에 종류를 나눈다: 같은 종류만 비교 · 다른 원료·배합 가루는 '다른 종류'로 수만 밝힘 · 완제품·기계는 뺌.

지금은 밀가루 묶음(밀가루·중력분·강력분·박력분)만. 상품명으로만 판정하고(쿠팡 상세는 읽지 않음), 모르면 '종류 확인 필요'.
"""

from __future__ import annotations

import re

FLOUR_ASK = re.compile(r"밀가루|중력분|강력분|박력분|다목적\s*(?:용\s*)?가루")
# 손님이 다른 가루를 직접 말했으면 이 거르기를 쓰지 않는다 ('쌀가루'·'찐빵 믹스'·'부침가루')
_ASKED_OTHER = re.compile(r"쌀\s*가루|믹스|프리믹스|부침|튀김|글루텐\s*프리|통밀|호밀|메밀|전분|빵가루")

_EQUIPMENT = re.compile(r"기계|성형기|분할기|반죽기|제조기|제면기|튀김기|찜기|밀대|스크래퍼|몰드|틀\b|저울|체\b")
_RICE = re.compile(r"쌀\s*가루|쌀가루|쌀\s*분|미분|글루텐\s*프리|gluten\s*free", re.I)
_MIX = re.compile(r"믹스|프리믹스|premix|mix\b", re.I)
_OTHER_POWDER = re.compile(
    r"부침\s*가루|튀김\s*가루|빵\s*가루|전분|감자\s*가루|옥수수\s*가루|메밀|호밀|통밀|아몬드\s*가루"
)
_FLOUR_WORD = re.compile(
    r"밀가루|중력분|강력분|박력분|중력\s*밀|강력\s*밀|박력\s*밀|다목적\s*(?:용\s*)?(?:밀|가루)|flour", re.I
)
_KINDS = re.compile(r"(강력|중력|박력)")

LABEL = {
    "equipment": "반죽 기계·도구",
    "finished": "완제품(찐빵 등)",
    "rice": "쌀가루",
    "mix": "배합 믹스",
    "other_powder": "다른 가루(부침·튀김가루 등)",
}


def flour_request(text: str | None) -> bool:
    """이번 검색이 밀가루(종류 포함)를 찾는 말인가 — 다른 가루를 직접 말했으면 아님."""
    return bool(text and FLOUR_ASK.search(text) and not _ASKED_OTHER.search(text))


def classify(title: str) -> str:
    """plain_flour · flour_kind_unknown(여러 종류 나열) · rice · mix · other_powder · equipment · finished."""
    t = title or ""
    if _EQUIPMENT.search(t):
        return "equipment"
    if _RICE.search(t):
        return "rice"  # '쌀가루 (중력분)'도 쌀가루 — '중력분' 한 낱말로 밀가루로 보지 않음
    if _MIX.search(t):
        return "mix"
    if _OTHER_POWDER.search(t) and not re.search(r"밀가루", t):
        return "other_powder"
    if not _FLOUR_WORD.search(t):
        return "finished"  # '우리밀 찐빵 1.3kg' — 가루 표기가 없으면 재료가 아니라 완제품
    if len(set(_KINDS.findall(t))) >= 2:
        return "flour_kind_unknown"  # '강력분…중력분…박력분' 나열 — 어느 옵션인지 상품명으로 모름
    return "plain_flour"


def split(cards: list[dict]) -> dict:
    """{'keep': 견줄 카드(밀가루 · 종류 나열은 확인 필요 표시), 'other': {종류: 수}, 'drop': {종류: 수}}."""
    keep, other, drop = [], {}, {}
    for c in cards or []:
        k = classify(c.get("title") or "")
        if k == "plain_flour":
            keep.append(c)
        elif k == "flour_kind_unknown":
            keep.append(
                dict(
                    c,
                    why=list(c.get("why") or [])
                    + [
                        {
                            "text": "상품명에 강력·중력·박력분이 함께 적혀 있어 어떤 가루인지 옵션에서 확인이 필요해요",
                            "basis": "mall",
                        }
                    ],
                )
            )
        elif k in ("rice", "mix", "other_powder"):
            other[k] = other.get(k, 0) + 1
        else:
            drop[k] = drop.get(k, 0) + 1
    return {"keep": keep, "other": other, "drop": drop}


def note(groups: dict) -> str | None:
    parts = [f"{LABEL[k]} {n}개" for k, n in {**groups["drop"], **groups["other"]}.items()]
    if not parts:
        return None
    return (
        "밀가루끼리만 견줬어요 — "
        + " · ".join(parts)
        + "는 종류가 달라 가격 비교에서 뺐어요."
        + (" 쌀가루·믹스는 밀가루와 같은 양으로 바꿔 쓰지 않아요." if groups["other"] else "")
    )


# ── 부침가루 (2026-12-10 사용자 PDF '해물파전 부침가루' · GPT 검토) ─────────────────────────────────────────────
# 문제: '해물파전용 부침가루'에 반쎄오(베트남 쌀 팬케이크) 믹스가 '단가 최저' 1위, 찹쌀감자·메밀 부침가루도 같은 단가 비교.
# → 일반 부침가루끼리만 견주고, 다른 요리용 믹스는 비교에서 빼고, 변형 가루(메밀·찹쌀·감자·녹두…)는 '변형'으로 수만 밝힘
#   (+ 손님이 원하면 칩으로 따로 보기). 반쎄오 믹스를 '못 쓴다'는 뜻이 아니라, 파전용 근거 없이 가격으로 기본 추천하지 않는다.
BUCHIM_ASK = re.compile(r"부침\s*가루|부침개\s*가루|전\s*가루|파전\s*가루|지짐\s*가루")
_BUCHIM_ASKED_VARIANT = re.compile(r"메밀|찹쌀|감자|녹두|도토리|쌀|글루텐\s*프리|튀김|반쎄오|반세오|오코노미")
_OTHER_DISH_MIX = re.compile(
    r"반\s*쎄오|반\s*세오|bot\s*banh|banh\s*xeo|오코노미\s*야[끼키]|타코\s*야[끼키]|호떡|핫\s*케이크|"
    r"팬\s*케이크|와플|크레페|붕어빵|떡볶이|부각",
    re.I,
)
_BUCHIM_VARIANT = re.compile(
    r"메밀|찹쌀|감자|녹두|도토리|쌀\s*부침|쌀\s*가루|글루텐\s*프리|통밀|우리밀|저당|단백질", re.I
)
_BUCHIM_WORD = re.compile(r"부침\s*가루|부침개\s*가루|전\s*가루|부침\s*믹스")
_TEMPURA_ONLY = re.compile(r"튀김\s*가루")
BUCHIM_LABEL = {
    "other_dish": "다른 요리용 믹스(반쎄오·오코노미야키 등)",
    "variant": "변형 부침가루(메밀·찹쌀·감자 등)",
    "tempura": "튀김가루",
    "equipment": "도구",
    "finished": "완제품 전",
}


def buchim_request(text: str | None) -> bool:
    """일반 부침가루를 찾는 말인가 — 메밀·찹쌀·튀김·반쎄오 등을 직접 말했으면 아님."""
    return bool(text and BUCHIM_ASK.search(text) and not _BUCHIM_ASKED_VARIANT.search(text))


def classify_buchim(title: str) -> str:
    """plain · variant · other_dish · tempura · equipment · finished."""
    t = title or ""
    if _EQUIPMENT.search(t) and not _BUCHIM_WORD.search(t):
        return "equipment"
    if _OTHER_DISH_MIX.search(t):
        return "other_dish"  # '봇반세오 부침가루'도 반쎄오 믹스 — '부침가루' 낱말로 일반 부침가루로 보지 않음
    if not _BUCHIM_WORD.search(t):
        return "tempura" if _TEMPURA_ONLY.search(t) else "finished"
    if _BUCHIM_VARIANT.search(t):
        return "variant"
    return "plain"


def split_buchim(cards: list[dict]) -> dict:
    keep, other, drop, variants, style = [], {}, {}, [], []
    for c in cards or []:
        k = classify_buchim(c.get("title") or "")
        if k == "other_dish":
            style.append(c)  # 2026-12-12 GPT 검토: 비교엔 넣지 않되 '다른 스타일로 만들어 보기'로 따로 보여 준다
        if k == "plain":
            keep.append(c)
        elif k == "variant":
            variants.append(c)
            other[k] = other.get(k, 0) + 1
        elif k in ("other_dish", "tempura"):
            other[k] = other.get(k, 0) + 1
        else:
            drop[k] = drop.get(k, 0) + 1
    return {"keep": keep, "other": other, "drop": drop, "variants": variants, "style": style}


STYLE_NOTE = ("일반 부침가루와 배합·조리법이 달라요 — 같은 양으로 바로 바꿔 쓰는 상품이 아니에요. "
              "가격 비교·추천 순서에는 넣지 않았어요. 만드는 법은 상품 안내를 따라 주세요.")


def style_cards(cards: list[dict]) -> list[dict]:
    """다른 요리용 믹스 — 역할·비교 이유를 떼고 '다른 스타일' 한 줄만 (상품명 표기 기준)."""
    out = []
    for c in cards or []:
        why = [{"text": "다른 요리용 믹스예요 (상품명 표기 기준) — 해물파전 배합과 달라요", "basis": "note"}]
        out.append(dict(c, role=None, role_label=None, why=why, reason=why[0]["text"], evidence=[]))
    return out


def note_buchim(groups: dict) -> str | None:
    parts = [f"{BUCHIM_LABEL[k]} {n}개" for k, n in {**groups["drop"], **groups["other"]}.items()]
    if not parts:
        return None
    return (
        "일반 부침가루끼리만 가격을 견줬어요 — "
        + " · ".join(parts)
        + "는 용도·원료가 달라 같은 단가 비교에 넣지 않았어요."
        + (" 다른 요리용 믹스는 파전용으로 확인된 상품이 아니라 아래 '다른 스타일로 만들어 보기'에 따로 두었어요."
           if groups["other"].get("other_dish") else "")
        + (
            " 메밀·찹쌀 부침가루를 원하시면 '메밀 부침가루'처럼 말씀해 주세요."
            if groups["other"].get("variant")
            else ""
        )
    )


# ── 조리용 오징어 (2026-12-10 사용자 PDF '해물파전 → 오징어만 넣을래' · GPT 검토) ───────────────────────────
# 요리에 넣을 오징어를 찾는데 마른오징어 스틱·숏바디 같은 건조·조미 간식이 섞였다 → 조리용 후보에서 빼고 수만 밝힘.
# 냉동은 다른 용도가 아니다(급냉·냉동 손질 오징어도 조리용). 상품명이 모호하면 그대로 두되 판정은 상품명 기준.
SQUID_ASK = re.compile(r"오징어|한치|갑오징어|주꾸미|쭈꾸미|낙지")
_SNACK_ASKED = re.compile(r"마른|건\s*오징어|건조|진미|숏\s*다리|숏\s*바디|간식|안주|버터\s*구이|조미|쥐포|스낵|과자")
_SQUID_SNACK = re.compile(
    r"쫄쫄이|피데기|반\s*건|마른\s*오징어|건\s*오징어|반\s*건조|건조|진미|숏\s*다리|숏\s*바디|오징어\s*스틱|스틱|버터\s*구이|"
    r"조미|구운\s*오징어|오징어\s*구이|쥐포|땅콩|칩|스낵|과자|맥반석|훈제|오징어\s*집|몸통\s*포|오징어\s*포|"
    # 2026-12-13 GPT 검토: '리프레쉬 바베큐 페스츄리 오징어 BBQ 갈비오징어'(조미 간식)가 조리용 후보에 들어왔다
    r"바베큐|바비큐|(?i:bbq)|페스츄리|페이스트리|갈비\s*오징어|오징어\s*채|진미\s*채|오다리|군\s*오징어"
)


def squid_cooking_request(text: str | None) -> bool:
    return bool(text and SQUID_ASK.search(text) and not _SNACK_ASKED.search(text))


_SQUID_OTHER = re.compile(r"갑\s*오징어|무늬\s*오징어|한치|주꾸미|쭈꾸미|낙지|꼴뚜기|문어")


def split_squid(cards: list[dict], asked: str = "오징어") -> dict:
    """keep(조리용 오징어) · snack(건조·조미 간식) · other(갑오징어·한치 등 다른 종류 — 손님이 그 종류를 말하지 않았을 때)."""
    keep, snack, other = [], [], []
    for c in cards or []:
        t = c.get("title") or ""
        if _SQUID_SNACK.search(t):
            snack.append(c)
        elif _SQUID_OTHER.search(t) and not _SQUID_OTHER.search(asked or ""):
            other.append(c)
        else:
            keep.append(c)
    return {"keep": keep, "snack": snack, "other": other}


def note_squid(groups: dict) -> str | None:
    n = len(groups["snack"])
    other = groups.get("other") or []
    if not n and not other:
        return None
    if not n:
        return (
            f"요리에 넣을 **조리용** 오징어로 견줬어요 — 갑오징어·한치 등 **다른 종류** {len(other)}개는 따로 뺐어요 "
            "(대신 쓸 수는 있지만 같은 오징어가 아니에요 · 원하시면 '갑오징어'처럼 말씀해 주세요)."
        )
    return (
        f"요리에 넣을 **조리용** 오징어만 견줬어요 — 마른오징어·조미 간식 등 {n}개는 조리용 후보에서 뺐어요 "
        "(상품명 기준). 냉동 손질 오징어도 조리용이라 함께 견줬어요."
        + (
            f" 갑오징어·한치 등 다른 종류 {len(other)}개도 따로 뺐어요 — 원하시면 '갑오징어'처럼 말씀해 주세요."
            if other
            else ""
        )
    )
