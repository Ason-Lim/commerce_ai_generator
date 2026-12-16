"""손님이 말한 브랜드 (2026-12-09 사용자: '퓨도토 올리브유'를 물었는데 해표 압착을 '조건에 맞는 후보 하나'로 보여 줬다).

브랜드를 말했는데 그 브랜드 상품이 결과에 없으면 다른 브랜드로 조용히 바꾸지 않는다 — '쿠팡 검색에서 찾지 못했어요'를 먼저 말하고
검색 링크(쿠팡·네이버)와, Shopify 에 그 브랜드가 있을 때만 해외 직구 상품을 보인다.
브랜드 이름은 사람이 검토하는 표(data/dish_rules.yaml `_brands`)에 있는 것만 쓴다 — 표에 없는 말을 브랜드로 짐작하지 않는다.
"""

from __future__ import annotations

import re


def _flat(s: str | None) -> str:
    return re.sub(r"[\s\-·'’]+", "", (s or "")).lower()


def table() -> dict[str, list[str]]:
    """{표시 이름: 별칭들} — 재료별 표를 합친 것."""
    from app.services.chat import prep_plan

    out: dict[str, list[str]] = {}
    for _ingredient, brands in ((prep_plan.rules().get("_brands") or {}).items()):
        for name, aliases in (brands or {}).items():
            out[name] = list(dict.fromkeys(out.get(name, []) + [name] + list(aliases or [])))
    return out


def find(text: str | None) -> dict | None:
    """문장에서 표에 있는 브랜드 — {'name', 'aliases', 'en'} (가장 긴 별칭이 맞는 것). 없으면 None."""
    flat = _flat(text)
    if not flat:
        return None
    best = None
    for name, aliases in table().items():
        for a in aliases:
            if len(_flat(a)) >= 2 and _flat(a) in flat and (best is None or len(_flat(a)) > best[0]):
                best = (len(_flat(a)), name, aliases)
    if best is None:
        return None
    _n, name, aliases = best
    en = next((a for a in aliases if re.fullmatch(r"[A-Za-z][A-Za-z .']+", a)), None)
    return {"name": name, "aliases": aliases, "en": en}


def in_title(brand: dict, title: str | None) -> bool:
    flat = _flat(title)
    return any(len(_flat(a)) >= 2 and _flat(a) in flat for a in brand.get("aliases") or [])


def without(brand: dict, text: str | None) -> str:
    """문장에서 브랜드 별칭을 뺀 나머지 ('파스키에 팬케이크 추천해 줘' → '팬케이크 추천해 줘'). 긴 별칭부터."""
    out = text or ""
    for a in sorted(brand.get("aliases") or [], key=len, reverse=True):
        out = re.sub(re.escape(a) + r"(?:의|에서|은|는|이|가|를|을)?(?=\s|$)", " ", out, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", out).strip()
