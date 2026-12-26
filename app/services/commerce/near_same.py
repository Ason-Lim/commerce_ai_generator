"""이름이 거의 같은 상품이 추천 자리를 두 칸 차지하지 않게 (2026-12-26 사용자 PDF '밀푀유나베 2-3인분 1.2kg'·'2인분 1.2kg').

같은 상품이라고 단정하지 않고, 없애거나 합치지도 않는다. 값·양·배송 표시·남은 이름이 **모두** 같고 인분 표기나 홍보 낱말만 다를 때
한쪽을 '다른 후보'에 두고 까닭을 적는다. 고기·맛·과수·개수처럼 다른 낱말이나 숫자가 하나라도 다르면 다른 상품으로 본다.
"""

from __future__ import annotations

import re

from app.services.chat import kit_compare

_FILLER = re.compile(r"캠핑|집들이|무료\s*배송|당일\s*(?:발송|출고)|특가|할인|신상품?|인기|추천")
_WORD = re.compile(r"[가-힣a-z]+|\d+(?:\.\d+)?")


def _words(title: str) -> frozenset[str]:
    return frozenset(_WORD.findall(_FILLER.sub(" ", kit_compare.SERVING.sub(" ", (title or "").lower()))))


def key(card: dict) -> tuple | None:
    """이 값이 같으면 거의 같은 상품. 값이나 이름을 모르면 None."""
    words = _words(card.get("title") or "")
    if not (card.get("price") or 0) > 0 or len(words) < 2 or card.get("partner_note"):
        return None
    amount = (card.get("weight_g"), card.get("volume_ml"))
    # 양을 모르면 인분 표기가 유일한 단서다 — 인분이 다르면 다른 상품으로 둔다
    serving = None if any(amount) else kit_compare.serving_range(card.get("title") or "")
    ship = (card.get("shipping_status") or "unknown", card.get("shipping_fee"), bool(card.get("rocket")))
    return card["price"], amount, card.get("unit_count"), serving, ship, words


def twins(cards: list[dict]) -> dict[str, dict]:
    """{뒤에 둘 상품의 key: 먼저 나온 상품}"""
    first: dict[tuple, dict] = {}
    out: dict[str, dict] = {}
    for c in cards:
        k = key(c)
        if k is None:
            continue
        if k in first and first[k]["key"] != c["key"]:
            out[c["key"]] = first[k]
        else:
            first.setdefault(k, c)
    return out


def why(card: dict, first: dict) -> str:
    mine, other = (kit_compare.serving_text(c.get("title") or "") for c in (card, first))
    diff = (
        f"인분 표기만 달라요 ({other or '표기 없음'} · 이 상품 {mine or '표기 없음'})"
        if mine != other
        else "이름도 거의 같아요"
    )
    return f"먼저 보여 드린 상품과 가격·양이 같고 {diff}. 같은 상품인지는 판매처에서 확인해 주세요"
