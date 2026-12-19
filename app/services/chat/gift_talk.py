"""선물 표기와 실제 포장 확인을 나눠 답한다 (2026-12-19 시험 PDF '도착일 확인된 게 없으면 그렇다고 알려줘').

시험: '상품명에 선물세트라고 적힌 것과 포장이 확인된 건 다른 거야?'에 인증 이야기('인증서·인증번호')로 답했고,
'표기만 있는 것은 확인 필요로 남겨줘'에는 맛·후기·원재료를 모두 확인 못 했다는 일반론으로 답했다.

원칙
- '선물세트'는 판매자가 상품명에 적은 표기다. 상자·쇼핑백이 실제로 들었는지는 받지 않는 자료라 확인하지 못한다.
- 그래서 '포장이 확인된 상품'은 지금 자료로 하나도 없다고 그대로 말하고, 표기가 있는 것은 '포장 확인 필요'로 남긴다.
- 사무실·탕비실·대용량 표기 묶음은 선물용으로는 따로 확인이 필요하다고 짚는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_GIFT_TITLE = re.compile(r"선물\s*세트|선물세트|선물용|명절|보자기|쇼핑백|선물\s*포장|선물\s*박스|기프트")
_SET_ONLY = re.compile(r"세트")
OFFICE = re.compile(r"탕비실|사무실|업소용|벌크|대용량|박스\s*단위")

_KINDS = (
    (
        "label_vs_pack",
        re.compile(
            r"(?:선물\s*세트|선물용|세트|표기|이름|상품명)\S*.{0,24}포장\S*\s*.{0,12}(?:다른|달라|차이|같은|같아|구분|똑같)"
            r"|포장\S*.{0,20}(?:선물\s*세트|표기)\S*\s*.{0,10}(?:다른|달라|차이|같은|같아)"
        ),
    ),
    (
        "mark_label",
        re.compile(
            r"표기(?:만|뿐)\s*(?:있는|된)\s*(?:것|거|건|상품)\S*\s*.{0,8}(?:확인\s*필요|미확인)\S*\s*(?:로|으로)?\s*(?:남겨|두|표시|분류|해|적어)"
            r"|(?:선물\s*세트|선물세트)\S*\s*(?:라고|이라고)?\s*(?:적힌|써\s*있는)\s*(?:것|거)\S*\s*만으로\s*(?:확정|정하)\S*\s*(?:하지\s*마|말아)"
        ),
    ),
    (
        "pack_only",
        re.compile(
            r"(?:예쁘게\s*)?포장(?:이)?\s*(?:된|확인된|돼\s*있는|되어\s*있는)\s*(?:것|거|상품)\S*\s*만"
            r"|포장\s*사진\S*\s*(?:이\s*)?(?:있는|나온)\s*(?:것|거|상품)\S*\s*만"
            r"|선물(?:처럼|같이)\s*보이(?:면|는)|봉지\S*\s*(?:에\s*)?(?:든|담긴)\s*(?:것|거)\S*\s*보다"
        ),
    ),
)


def read(text: str) -> str | None:
    t = " ".join((text or "").split())
    if not t or len(t) > 60 or re.search(r"인증|유기농|HACCP|해썹", t):
        return None
    return next((k for k, rx in _KINDS if rx.search(t)), None)


def label(card: dict) -> str:
    """상품명 표기만으로 나눈 선물 상태 한 줄."""
    t = card.get("title") or ""
    if OFFICE.search(t):
        return "사무실·대용량 표기 — 선물용인지 확인 필요"
    if _GIFT_TITLE.search(t):
        return "상품명에 선물 표기 — **포장 확인 필요**"
    if _SET_ONLY.search(t):
        return "상품명에 '세트'만 — 선물 포장인지 확인 필요"
    return "선물 표기 없음"


def gift_first(cards: list[dict]) -> list[dict]:
    """선물 표기가 있는 것 → 세트만 → 표기 없음 → 사무실·대용량 순 (같은 칸 안은 원래 순서)."""

    def rank(c: dict) -> int:
        t = c.get("title") or ""
        return 3 if OFFICE.search(t) else 0 if _GIFT_TITLE.search(t) else 1 if _SET_ONLY.search(t) else 2

    return sorted(cards, key=rank)


def remember(kind: str, conds: dict) -> dict:
    c = dict(conds or {})
    if kind in ("mark_label", "pack_only"):
        c["gift_wrap_check"] = True
    if kind == "pack_only":
        c["gift_wrap"] = True
    return c


def answer(kind: str, cards: list[dict], marks: list[str]) -> str:
    rows = "\n".join(f"- {m} {(c.get('title') or '')[:30]} — {label(c)}" for m, c in zip(marks, cards))
    if kind == "label_vs_pack":
        head = (
            "**네, 달라요.** '선물세트'는 판매자가 상품명에 적은 표기이고, 선물 상자나 쇼핑백이 실제로 들어 있는지는 따로 확인해야 해요. "
            "저희는 상품명·가격·배송 표시만 받아서 **포장을 직접 확인한 상품은 없어요.**"
        )
        return (
            head
            + ("\n\n" + rows if rows else "")
            + "\n\n포장 구성은 판매처 상세 페이지의 사진과 구성품 설명에서 확인해 주세요."
        )
    if kind == "mark_label":
        return (
            "네, 상품명 표기만 있는 상품은 **'포장 확인 필요'**로 남길게요. 포장이 확인된 상품과 섞어서 말하지 않을게요."
            + ("\n\n" + rows if rows else "")
        )
    # pack_only
    return (
        "포장이 확인된 상품만 남기면 **지금은 남는 상품이 없어요** — 포장 사진이나 구성품은 저희가 받지 못하는 자료라서요. "
        "대신 상품명에 선물 표기가 있는 것을 앞에 두고, 모두 '포장 확인 필요'로 표시할게요."
        + ("\n\n" + rows if rows else "")
    )
