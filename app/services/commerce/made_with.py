"""'우유 빼고'·'땅콩 빼고' — 상품명에 없어도, 확인해 둔 원재료에 그 재료가 적힌 상품은 뺀다 (2026-12-30 사용자: '상품에 있는 상세정보를 읽는 건 안되나요?').

사이트에서 '우유는 빼고'라고 했는데 홈런볼이 남았다. 홈런볼의 원재료(혼합분유)는 이미 저장해 두었지만 물을 때만 썼다.

- 보는 것: 페이지와 대조해 저장한 원재료(ingredient_saved) → 푸드QR 표시와 품목제조보고 원재료(ingredients)
  → 포장지 표기 정보(pack_label). 웹 검색은 하지 않는다.
- **있다고 적힌 것**만 쓴다. 자료에 없거나 적혀 있지 않다고 '안 들어 있다'고 말하지 않는다.
"""

from __future__ import annotations

import logging
import re

from app.services.commerce import ingredient_saved, ingredients, pack_label

log = logging.getLogger(__name__)
# 손님이 하는 말 → 알레르기 표시 이름 (ingredients.ALLERGENS). '콩'은 콩밥·콩나물을 말할 때가 많아 넣지 않는다
_NAME = {
    **{n: n for n, _rx in ingredients.ALLERGENS},
    **dict.fromkeys(("흰우유", "유제품", "유당"), "우유"),
    **dict.fromkeys(("계란", "달걀", "난류"), "알류"),
    **dict.fromkeys(("밀가루", "글루텐"), "밀"),
    **dict.fromkeys(("소고기",), "쇠고기"),
    **dict.fromkeys(("꽃게",), "게"),
    **dict.fromkeys(("조개", "굴", "전복", "홍합"), "조개류"),
}
_ALSO = {
    "알류": r"알류|계란|달걀|난류",
    "쇠고기": r"쇠고기|소고기",
    "게": r"(?<![가-힣])게(?![가-힣])",
    "밀": r"(?<![가-힣])밀",
}
_ONLY = {"굴", "전복", "홍합"}  # '굴 빼고'에 바지락이 든 상품까지 빼지는 않는다


def _read(name: str, word: str, listed: str, raw: str | None) -> str | None:
    """그 재료가 적힌 원재료 하나. 알레르기 표시에만 있으면 '알레르기 표시'."""
    hit = ingredients.written(name, raw)
    if hit and (word not in _ONLY or word in hit):
        return hit
    if re.search(re.escape(word) if word in _ONLY else _ALSO.get(name) or re.escape(name), listed or ""):
        return "알레르기 표시"
    return None


def find(title: str | None, word: str) -> dict | None:
    """{'product', 'as': 적힌 원재료, 'from': 출처} — 그 재료가 들었다고 **적혀 있을 때만**. 모르거나 적혀 있지 않으면 None."""
    word = re.sub(r"\s+", "", word or "")
    if not title or not (name := _NAME.get(word)):
        return None
    try:
        if (got := ingredient_saved.find(title)) and (said := _read(name, word, got.get("allergy") or "", got["raw"])):
            return {"product": got["product"], "as": said, "from": got["host"]}
        qr = ingredients.label(title)
        if qr and (said := _read(name, word, "·".join(qr["allergens"]), qr["raw"])):
            return {"product": qr["name"], "as": said, "from": "푸드QR"}
        filed = ingredients.find(title)
        if filed and (said := _read(name, word, "", filed.get("raw"))):
            return {"product": filed.get("name") or title, "as": said, "from": "식약처 품목제조보고"}
        if got := pack_label.find(title, name, None if word in _ONLY else _ALSO.get(name)):
            if word not in _ONLY or word in got["as"]:
                return got
    except Exception:  # noqa: BLE001 — 자료를 못 읽어도 상품명 기준 거르기는 한다
        log.warning("원재료 자료를 읽지 못했습니다", exc_info=True)
    return None


def some(title: str | None, word: str) -> str | None:
    """맛에 따라 그 재료가 들기도 하는 과자 이름 ('홈런볼'은 초코맛에만 땅콩버터) — 어느 맛인지 몰라 빼지 않고 알리기만 한다."""
    name = _NAME.get(re.sub(r"\s+", "", word or ""))
    if not title or not name or word in _ONLY:
        return None
    return pack_label.some(title, name, _ALSO.get(name))
