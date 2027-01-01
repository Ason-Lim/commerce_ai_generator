"""미리 찾아 페이지와 대조한 상품 원재료 (2026-12-30 사용자: '자주 찾는 상품 100개부터 저장').

자료: data/food_reports/product_ingredients/facts.yaml → DB 표 food_report (넣기: scripts/import_food_report --topic product_ingredients).
찾기: scripts/collect_ingredients.py 가 후보를 모으고, 사람이 페이지와 대조한 것만 facts.yaml 에 적는다.
상품명이 저장한 이름과 같을 때만 쓴다. 다른 말이 남으면('초고추장'과 '고추장') 다른 상품이다.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

TOPIC = "product_ingredients"
_MAKER = re.compile(r"^(?:CJ|씨제이|대상)(?:\s*제일제당)?\s+", re.I)  # 'CJ 비비고'의 CJ는 회사 이름일 뿐이다


def find(title: str | None) -> dict | None:
    """저장한 원재료. '[파이브온] 해태 홈런볼 초코 4번들'처럼 파는 곳 이름과 묶음 수가 붙은 이름은 떼고 한 번 더 찾는다."""
    if got := _find(title):
        return got
    bare = re.sub(r"^\s*\[[^\]]*\]|\d+\s*번들", " ", title or "")
    return _find(bare) if bare != title else None


def _find(title: str | None) -> dict | None:
    """{'product', 'raw', 'url', 'host', 'checked', 'allergy'(적혀 있을 때)} 또는 None."""
    from app.services import food_report
    from app.services.commerce import ingredient_search as web, page_check

    name = web.clean(title)
    if not name:
        return None
    name = _MAKER.sub("", name)
    flat, whole = page_check.flat(name), page_check.flat(title)
    for key, row in food_report.get(TOPIC)["items"].items():
        if row.get("needs") and row["needs"] not in whole or any(w in whole for w in row.get("unless") or ()):
            continue
        for one in (key, *(row.get("also") or ())):
            words = web._words(one)
            if words and all(w in flat for w in words) and page_check._same_name(name, words):
                return {
                    "product": row["product"],
                    "raw": row["raw"],
                    "url": row["url"],
                    "host": (urlsplit(row["url"]).hostname or "").removeprefix("www."),
                    "checked": str(row["checked"]),
                    **({"allergy": row["allergy"]} if row.get("allergy") else {}),
                }
    return None
