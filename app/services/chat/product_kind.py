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
_OTHER_POWDER = re.compile(r"부침\s*가루|튀김\s*가루|빵\s*가루|전분|감자\s*가루|옥수수\s*가루|메밀|호밀|통밀|아몬드\s*가루")
_FLOUR_WORD = re.compile(r"밀가루|중력분|강력분|박력분|중력\s*밀|강력\s*밀|박력\s*밀|다목적\s*(?:용\s*)?(?:밀|가루)|flour", re.I)
_KINDS = re.compile(r"(강력|중력|박력)")

LABEL = {"equipment": "반죽 기계·도구", "finished": "완제품(찐빵 등)", "rice": "쌀가루", "mix": "배합 믹스",
         "other_powder": "다른 가루(부침·튀김가루 등)"}


def flour_request(text: str | None) -> bool:
    """이번 검색이 밀가루(종류 포함)를 찾는 말인가 — 다른 가루를 직접 말했으면 아님."""
    return bool(text and FLOUR_ASK.search(text) and not _ASKED_OTHER.search(text))


def classify(title: str) -> str:
    """plain_flour · flour_kind_unknown(여러 종류 나열) · rice · mix · other_powder · equipment · finished."""
    t = title or ""
    if _EQUIPMENT.search(t):
        return "equipment"
    if _RICE.search(t):
        return "rice"                  # '쌀가루 (중력분)'도 쌀가루 — '중력분' 한 낱말로 밀가루로 보지 않음
    if _MIX.search(t):
        return "mix"
    if _OTHER_POWDER.search(t) and not re.search(r"밀가루", t):
        return "other_powder"
    if not _FLOUR_WORD.search(t):
        return "finished"              # '우리밀 찐빵 1.3kg' — 가루 표기가 없으면 재료가 아니라 완제품
    if len(set(_KINDS.findall(t))) >= 2:
        return "flour_kind_unknown"    # '강력분…중력분…박력분' 나열 — 어느 옵션인지 상품명으로 모름
    return "plain_flour"


def split(cards: list[dict]) -> dict:
    """{'keep': 견줄 카드(밀가루 · 종류 나열은 확인 필요 표시), 'other': {종류: 수}, 'drop': {종류: 수}}."""
    keep, other, drop = [], {}, {}
    for c in cards or []:
        k = classify(c.get("title") or "")
        if k == "plain_flour":
            keep.append(c)
        elif k == "flour_kind_unknown":
            keep.append(dict(c, why=list(c.get("why") or []) + [
                {"text": "상품명에 강력·중력·박력분이 함께 적혀 있어 어떤 가루인지 옵션에서 확인이 필요해요", "basis": "mall"}]))
        elif k in ("rice", "mix", "other_powder"):
            other[k] = other.get(k, 0) + 1
        else:
            drop[k] = drop.get(k, 0) + 1
    return {"keep": keep, "other": other, "drop": drop}


def note(groups: dict) -> str | None:
    parts = [f"{LABEL[k]} {n}개" for k, n in {**groups["drop"], **groups["other"]}.items()]
    if not parts:
        return None
    return ("밀가루끼리만 견줬어요 — " + " · ".join(parts) + "는 종류가 달라 가격 비교에서 뺐어요."
            + (" 쌀가루·믹스는 밀가루와 같은 양으로 바꿔 쓰지 않아요." if groups["other"] else ""))
