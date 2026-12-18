"""보여 준 목록을 가리키며 묻는 입말 (2026-12-18 대화 평가 보류 세트 L01·M01·N06).

'마지막 거는 어떻게 보관해?' · '끝에 있는 건 어디다 두고 먹어야 해' · '꼴찌로 보여준 건 포장이 어떤데' ·
'셋 중 제일 만만한 가격은 뭐야' · '저것들 중 지갑 사정에 제일 맞는 놈으로 딱 골라주라' 가
'알아듣지 못했어요'나 '식품만 도와드려요'로 갔다.

공통 규칙
- 가리키는 말: 첫/두/세 번째 · ①② · 마지막·끝·맨 뒤·꼴찌 · (셋|이것들|저것들|그중|이 중) 중
- 묻는 것: 보관 · 포장 · 가장 싼 것(하나 고르기)
- 답의 근거는 **보여 준 카드의 상품명 표기와 표시 가격**뿐이다. 표기가 없으면 없다고 말하고 판매처 상세를 가리킨다.
  보관 방법을 짐작해서 말하지 않는다 (식품 안전). 새로 검색하지 않는다. AI 호출 없음.
"""

from __future__ import annotations

import re

_KO = {"첫": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
_NTH = re.compile(
    r"(?P<ko>첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:번\s*)?째|(?P<num>\d{1,2})\s*번(?:\s*째)?|(?P<c>[①-⑩])"
)
_LAST = re.compile(
    r"마지막|맨\s*(?:끝|뒤|아래|밑)|끝에\s*(?:있는|나온|보여\s*준)|끝\s*(?:거|것|건|놈)|꼴찌|제일\s*(?:뒤|아래)|가장\s*(?:뒤|아래)"
)
_AMONG = re.compile(
    r"(?:셋|둘|넷|다섯|세\s*개|두\s*개|네\s*개|이것들|저것들|그것들|이거|저거|그거|이|그|저|위)\s*(?:중|중에|중에서|가운데)"
)

_STORE = re.compile(
    r"보관|어디(?:다|에)?\s*두(?:고|면|어야|나)|냉장|냉동|실온|상온|유통\s*기한|소비\s*기한|얼마나\s*(?:가|두)"
)
_PACK = re.compile(r"포장|박스|상자|쇼핑백|케이스|선물\s*(?:하기|용으로)\s*(?:괜찮|어때|돼)")
_CHEAP = re.compile(
    r"(?:제일|가장|젤)\s*(?:싼|저렴|만만한\s*(?:가격|값|거|것)|값이\s*(?:낮|싼)|가격이\s*(?:낮|싼))|지갑\s*사정|주머니\s*사정|(?:최저가|싼\s*거|저렴한\s*거)\s*(?:하나|골라)"
)
_NEW_SEARCH = re.compile(r"찾아\s*줘|추천\s*해\s*줘|보여\s*줘\s*$")


def _nth(t: str) -> int | str | None:
    if _LAST.search(t):
        return "last"
    m = _NTH.search(t)
    if not m:
        return None
    if m["c"]:
        return _CIRCLED.index(m["c"]) + 1
    return _KO.get(m["ko"] or "") or (int(m["num"]) if m["num"] else None)


def read(text: str) -> dict | None:
    """{'kind': 'store'|'pack'|'cheapest', 'n': 1·2…·'last'·None} 또는 None. 가리키는 말이 있을 때만."""
    t = " ".join((text or "").split())
    if not t or len(t) > 45:
        return None
    n = _nth(t)
    among = bool(_AMONG.search(t))
    if _CHEAP.search(t) and (among or re.search(r"지갑|주머니|만만한", t)) and not _NEW_SEARCH.search(t):
        return {"kind": "cheapest", "n": None, "pick": bool(re.search(r"골라|찍어|정해|하나|딱", t))}
    if n != "last":
        return None  # '두 번째 거 포장 어때?'처럼 번호로 짚은 말은 원래 카드 질문(shown_ask)이 받는다
    if _STORE.search(t):
        return {"kind": "store", "n": n}
    if _PACK.search(t):
        return {"kind": "pack", "n": n}
    return None


def target(cards: list[dict], n) -> tuple[int, dict] | None:
    if not cards:
        return None
    i = len(cards) - 1 if n == "last" else (n - 1 if isinstance(n, int) else None)
    if i is None or not 0 <= i < len(cards):
        return None
    return i, cards[i]


def mark(i: int) -> str:
    return _CIRCLED[i] if 0 <= i < len(_CIRCLED) else f"{i + 1}번"


_STORE_WORDS = (
    (re.compile(r"냉동"), "냉동"),
    (re.compile(r"냉장"), "냉장"),
    (re.compile(r"실온|상온"), "실온"),
)


def store_md(i: int, card: dict) -> str:
    title = card.get("title") or ""
    hit = next((w for rx, w in _STORE_WORDS if rx.search(title)), None)
    head = f"{mark(i)} **{title}**"
    if hit:
        return (
            f"{head} — 상품명에 **{hit}** 표기가 있어요. 정확한 보관 온도와 개봉 뒤 보관 기간은 "
            "받으신 포장의 보관 방법 표시를 따라 주세요."
        )
    return (
        f"{head} — 상품명에 보관 방법 표기가 없어서 **보관 방법은 확인하지 못했어요.** 같은 품목이라도 제품마다 "
        "냉장·실온이 달라서 짐작해서 말씀드리지 않을게요. 판매처 상세의 보관 방법이나 받으신 포장 표시를 봐 주세요."
    )


_PACK_WORDS = (
    (re.compile(r"쇼핑백"), "쇼핑백 포함"),
    (re.compile(r"선물\s*세트|선물세트|선물용"), "선물세트"),
    (re.compile(r"개별\s*포장|낱개\s*포장"), "개별 포장"),
    (re.compile(r"박스|상자|케이스|틴"), "상자(케이스) 포장"),
    (re.compile(r"보자기"), "보자기 포장"),
)


def pack_md(i: int, card: dict) -> str:
    title = card.get("title") or ""
    hits = [w for rx, w in _PACK_WORDS if rx.search(title)]
    head = f"{mark(i)} **{title}**"
    if hits:
        return (
            f"{head} — 상품명에 **{' · '.join(hits)}** 표기가 있어요. 실제 포장 모양과 쇼핑백·메시지 카드 포함 여부는 "
            "판매처 상세 사진으로 확인해 주세요."
        )
    return (
        f"{head} — 상품명에 포장 표기가 없어서 **포장은 확인하지 못했어요.** 선물로 드리실 거면 판매처 상세에서 "
        "포장 사진과 쇼핑백 포함 여부를 봐 주세요."
    )


def cheapest(cards: list[dict]) -> tuple[int, dict] | None:
    priced = [(i, c) for i, c in enumerate(cards) if c.get("price")]
    return min(priced, key=lambda x: x[1]["price"]) if priced else None


def cheapest_md(i: int, card: dict, count: int) -> str:
    ship = (
        "무료배송 표시가 있어요"
        if card.get("shipping_status") == "free_label" or card.get("free_shipping")
        else "배송비는 판매처에서 확인해 주세요"
    )
    return (
        f"보여 드린 {count}개 중 **표시 가격이 가장 낮은 것**은 {mark(i)} **{card.get('title')}** — "
        f"{card['price']:,}원, {ship}. 상품마다 양이 달라서 같은 양으로 견주면 순서가 달라질 수 있어요."
    )
