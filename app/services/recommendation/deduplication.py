from __future__ import annotations

import re
from difflib import SequenceMatcher
from urllib.parse import parse_qs, urlparse


REMOVE_PATTERNS = (
    r"\[.*?\]",
    r"\+\d+%쿠폰",
    r"\d+%쿠폰",
    r"쿠폰",
    r"특가",
    r"한정",
    r"무료배송",
    r"당일출고",
    r"오늘출발",
    r"샛별배송",
    r"새벽배송",
    r"프리미엄",
    r"명품",
    r"베스트",
    r"재구매\d*위",
    r"\d+박스한정",
    r"마지막최저가",
    r"단하루특가",
    r"파격초특가",
)


def normalize_name(name: str) -> str:
    text = (name or "").lower()

    for pattern in REMOVE_PATTERNS:
        text = re.sub(
            pattern,
            " ",
            text,
            flags=re.IGNORECASE,
        )

    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[^가-힣a-z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(
        None,
        normalize_name(a),
        normalize_name(b),
    ).ratio()


def _safe_float(
    value: object,
    default: float = 0.0,
) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def extract_url_identity(url: str) -> dict[str, str]:
    if not url:
        return {}

    try:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)

        return {
            "pageKey": (
                query.get("pageKey") or [""]
            )[0],
            "itemId": (
                query.get("itemId") or [""]
            )[0],
            "vendorItemId": (
                query.get("vendorItemId") or [""]
            )[0],
        }
    except (TypeError, ValueError):
        return {}


def build_identity_key(item: dict) -> str:
    explicit_identity = item.get(
        "product_identity_key"
    )

    if explicit_identity:
        return f"identity:{explicit_identity}"

    url = (
        item.get("product_url")
        or item.get("raw_link")
        or ""
    )
    url_ids = extract_url_identity(str(url))

    if (
        url_ids.get("pageKey")
        and url_ids.get("itemId")
    ):
        return (
            "coupang:"
            f"{url_ids['pageKey']}:"
            f"{url_ids['itemId']}"
        )

    platform = item.get("platform") or ""
    mall = (
        item.get("mall_name")
        or item.get("seller_name")
        or ""
    )
    name = normalize_name(
        item.get("product_name")
        or item.get("name")
        or ""
    )

    return f"{platform}:{mall}:{name}"


def choose_representative(
    item1: dict,
    item2: dict,
) -> dict:
    """
    Select a deterministic representative without
    performing recommendation ranking.

    Lower valid price wins. If neither candidate has
    a strictly lower valid price, preserve the first
    candidate.
    """
    price1 = _safe_float(item1.get("price"), 0.0)
    price2 = _safe_float(item2.get("price"), 0.0)

    valid1 = price1 > 0
    valid2 = price2 > 0

    if valid1 and valid2:
        return item2 if price2 < price1 else item1

    if valid2 and not valid1:
        return item2

    return item1


# 2026-12-08 같은 이름 상품 묶기 검토: 쿠팡 결과는 상품 페이지(pageKey)가 다르면 서로 다른 상품이다.
#   이름이 비슷하다고 합치면 '팥앙금↔빙수팥', '홍찰↔백찰옥수수', '통밀↔호밀통밀' 포켓 브레드가 말없이 사라졌다.
#   → 쿠팡 링크 상품은 같은 pageKey + 옵션 꼬리를 뗀 같은 이름일 때만 한 장으로 묶는다. pageKey 를 못 읽으면 묶지 않는다.
#   (이름 유사도 합치기는 쿠팡 밖 상품에만 남긴다.)
_OPTION_PART = re.compile(r"^\s*\d[\d.,]*\s*[가-힣A-Za-z]{0,3}(?:\s*(?:내외|이상|전후))?\s*$")


def option_tail(name: str) -> tuple[str, str | None]:
    """'투파얀 통밀 피타브레드 6개입 (냉동), 340g, 2개' → ('투파얀 통밀 피타브레드 6개입 (냉동)', '340g, 2개').
    쿠팡이 옵션별 항목을 돌려줄 때 상품명 끝에 붙이는 ', 수량, 중량' 꼬리 — 꼬리 조각이 모두 수량·중량 모양일 때만 뗀다."""
    parts = re.split(r"(?<=\D),|,(?!\d{3}(?!\d))", name or "")   # 천 단위 쉼표(1,000g)는 나누지 않는다
    k = len(parts)
    while k > 1 and _OPTION_PART.match(parts[k - 1]):
        k -= 1
    if k == len(parts):
        return name or "", None
    return ",".join(parts[:k]).strip(), ", ".join(x.strip() for x in parts[k:])


def coupang_page_key(item: dict) -> str | None:
    return extract_url_identity(str(item.get("product_url") or item.get("raw_link") or "")).get("pageKey") or None


def _base_name(item: dict) -> str:
    return normalize_name(option_tail(str(item.get("product_name") or item.get("name") or ""))[0])


def is_same_product(
    item1: dict,
    item2: dict,
) -> bool:
    key1 = build_identity_key(item1)
    key2 = build_identity_key(item2)

    if key1 and key2 and key1 == key2:
        return True

    # 2026-12-08: 쿠팡 상품 링크가 하나라도 있으면 같은 상품 페이지 + 같은 이름만 (한쪽 pageKey 를 못 읽으면 합치지 않음).
    #   링크 없는 항목끼리(예전 계약: 플랫폼 간 같은 이름)는 아래 이름 비교를 그대로 쓴다.
    if coupang_page_key(item1) or coupang_page_key(item2):
        page1, page2 = coupang_page_key(item1), coupang_page_key(item2)
        return bool(page1 and page1 == page2 and _base_name(item1) and _base_name(item1) == _base_name(item2))

    name1 = (
        item1.get("product_name")
        or item1.get("name")
        or ""
    )
    name2 = (
        item2.get("product_name")
        or item2.get("name")
        or ""
    )

    normalized1 = normalize_name(str(name1))
    normalized2 = normalize_name(str(name2))

    if (
        normalized1
        and normalized1 == normalized2
    ):
        return True

    score = similarity(
        str(name1),
        str(name2),
    )

    if score < 0.80:
        return False

    price1 = _safe_float(
        item1.get("price"),
        0.0,
    )
    price2 = _safe_float(
        item2.get("price"),
        0.0,
    )

    if price1 <= 0 or price2 <= 0:
        return score >= 0.93

    price_diff_ratio = (
        abs(price1 - price2)
        / max(price1, price2)
    )

    return price_diff_ratio <= 0.35


def _coupang_item_id(item: dict) -> str | None:
    ids = extract_url_identity(str(item.get("product_url") or item.get("raw_link") or ""))
    return ids.get("itemId") or None


def deduplicate_market_items(
    items: list[dict],
) -> list[dict]:
    unique: list[dict] = []
    key_index: dict[str, int] = {}
    # 2026-11-21: 상품명이 똑같은데 쿠팡 itemId 가 다른 상품('해표 압착 올리브유' 250ml·500ml·900ml…)은 대표 하나로 합친다.
    # 2026-12-08: 묶는 근거는 같은 상품 페이지(pageKey)다. 묶인 항목은 버리지 않고 가격·옵션 꼬리·링크를 항목별로 남긴다
    #   (대표 카드의 가격·중량은 대표 항목 자신의 것만 쓴다 — 다른 항목의 중량과 섞지 않는다).
    members: dict[int, dict[str, dict]] = {}

    def note_option(idx: int, item: dict) -> None:
        item_id = _coupang_item_id(item)
        if not item_id:
            return
        price = _safe_float(item.get("price"), 0.0)
        name = str(item.get("product_name") or item.get("name") or "")
        members.setdefault(idx, {}).setdefault(item_id, {
            "item_id": item_id, "price": int(price) if price > 0 else None, "option": option_tail(name)[1],
            "url": item.get("product_url") or item.get("raw_link") or ""})

    for item in items:
        if not isinstance(item, dict):
            continue

        key = build_identity_key(item)

        if key in key_index:
            idx = key_index[key]
            unique[idx] = choose_representative(
                unique[idx],
                item,
            )
            continue

        merged = False

        for idx, existing in enumerate(unique):
            if is_same_product(item, existing):
                if coupang_page_key(item):
                    if idx not in members:
                        note_option(idx, existing)
                    note_option(idx, item)
                unique[idx] = choose_representative(
                    existing,
                    item,
                )
                key_index[key] = idx
                merged = True
                break

        if not merged:
            key_index[key] = len(unique)
            unique.append(item)

    for idx, by_id in members.items():
        rows = list(by_id.values())
        prices = [r["price"] for r in rows if r["price"]]
        if len(rows) < 2 or len(prices) < 2:
            continue
        rep_id = _coupang_item_id(unique[idx])
        rows.sort(key=lambda r: (r["price"] or 0))
        unique[idx] = dict(unique[idx], same_name_options={
            "count": len(rows), "price_min": int(min(prices)), "price_max": int(max(prices)),
            "basis": "page",                       # 같은 상품 페이지에서 확인된 항목 (옵션 관계·판매자는 미확인)
            "rep_option": by_id.get(rep_id, {}).get("option") if rep_id else None,
            "rep_item_id": rep_id if rep_id in by_id else None,   # 2026-12-08: 화면 접힌 목록에서 '지금 카드' 표시
            "items": rows})

    return unique
