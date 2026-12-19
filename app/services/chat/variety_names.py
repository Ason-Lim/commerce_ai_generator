"""품종 이름 표 (data/variety_facts.yaml `_names`) — 2026-12-09 사용자 PDF '강홈 사과를 추천해줘' + 구글 답 2차.

* asked(text)       : 고객이 품종 하나를 물었나 ('감홍 사과 추천') → (식품, 품종)
* mixed(title, food): 상품명에 품종이 둘 이상 적혔나 ('홍로감홍부사') — 감홍만 담긴 상품인지 모른다
* suggest(text)     : 첫 말 오타 제안 ('강홈' → '감홍') — 결과가 없을 때 고쳐 찾지 않고 **물어본다**
* season_note(...)  : 출하 달이 확인된 품종이면, 철이 지난 달에는 저장 물량이라고 짚는다
"""

from __future__ import annotations

import re

from app.services.chat import variety_facts


def table() -> dict[str, list[str]]:
    return {k: list(v or []) for k, v in (variety_facts.table().get("_names") or {}).items()}


def names(food: str | None) -> list[str]:
    return table().get(food or "", [])


def asked(text: str | None) -> tuple[str, str] | None:
    """품종 이름이 정확히 하나 나온 말 — 식품 이름이 같이 있거나 품종 이름만 있을 때."""
    from app.services.chat import name_typo

    words = re.findall(r"[가-힣A-Za-z]+", text or "")
    from app.services.region import engine

    places = name_typo._PLACES | engine.place_names()
    flat = "".join(w for w in words if w not in places and w.rstrip("산") not in places)
    hits = [(food, n) for food, ns in table().items() for n in ns if n in flat]
    # '시나노골드' 안의 짧은 이름이 따로 잡히지 않게 (긴 이름 우선)
    hits = [h for h in hits if not any(h[1] != o[1] and h[1] in o[1] for o in hits)]
    if len(hits) != 1:
        return None
    return hits[0]


def mixed(title: str, food: str) -> list[str] | None:
    from app.services.chat import food_knowledge

    got = food_knowledge.variety_mix(title, names(food))
    return got["detail"].split(" · ") if got else None


_POINTER = re.compile(r"^(?:이|그|저|요)?(?:거|것|걸|게)(?:랑|이랑|하고|와|과|은|는|도|만|를|을|들|로|으로|보다|중|말고|부터)?$")


def suggest(text: str | None) -> tuple[str, str, str] | None:
    """(틀린 말, 품종, 식품) — 표의 품종과 자모 2개 이내·같은 글자 수인 말이 **하나뿐**일 때만."""
    from app.services.chat import name_typo

    flat = text or ""
    # 2026-12-17: '가장 매운 거랑 순한 거'의 '거랑'을 '거봉'으로 고쳐 물었다 — 가리키는 말은 품종 이름이 아니다
    # 2026-12-19 시험 PDF '참고 후보': '디저트를 소량으로 사고 싶어'의 '사고'를 배 품종 '신고'로 물었다 ('살고'·'찾고'·'원하'도 같았다)
    #   → 동사 활용형(…고·…하 + 싶/있/줘 …)은 빼고, **그 품종의 식품 이름이 말에 있을 때만** 제안한다 ('강홈 사과'처럼)
    words = {
        w
        for w in re.findall(r"[가-힣]{2,6}", flat)
        if not _POINTER.match(w) and not re.search(rf"{w}\s*(?:싶|있|줘|주|해|하|봐|보|서|요|도\s*돼|야)", flat)
    }
    hits = set()
    for food, ns in table().items():
        if not _food_in(food, flat):
            continue
        for n in ns:
            if n in flat:
                return None                      # 이미 실제 품종 이름이 있다
            for w in words:
                if len(w) == len(n) and w != n and name_typo._dist(name_typo.jamo(w), name_typo.jamo(n)) <= 2 \
                        and not name_typo._real_name(w):
                    hits.add((w, n, food))
    return next(iter(hits)) if len(hits) == 1 else None


def _food_in(food: str, text: str) -> bool:
    """식품 이름이 말에 있나 — 한 글자 이름('배')은 낱말로 있을 때만 ('배송'·'배달'은 아니다)."""
    if len(food) >= 2:
        return food in text
    return bool(re.search(rf"(?<![가-힣]){food}(?:를|을|가|이|는|은|도|만|로|랑)?(?![가-힣])", text))


def _eun(word: str) -> str:
    code = ord(word[-1]) - 0xAC00
    return word + ("은" if 0 <= code < 11172 and code % 28 else "는")


def season_note(food: str, name: str, month: int) -> str | None:
    fact = (variety_facts.table().get(food) or {}).get(name) or {}
    hm = fact.get("harvest_month")
    parts = []
    if isinstance(hm, int):
        gap = (month - hm) % 12
        if 2 <= gap <= 7:
            parts.append(f"{_eun(name)} {hm}월에 나오는 품종이라(농촌진흥청 자료) 지금({month}월) 파는 것은 수확 뒤 저장해 둔 "
                         "물량이에요 — 입고·보관 상태는 판매처에서 확인해 주세요")
    if fact.get("look"):
        parts.append(fact["look"] + " — 겉모양보다 상품 상태 안내를 보고 고르세요")
    return " · ".join(parts) + "." if parts else None
