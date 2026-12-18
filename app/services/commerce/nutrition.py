"""식약처 영양성분 자료와 쿠팡 상품 잇기 (2026-12-17 사용자 승인 · claude/nutrition_api_check_2026-12-17.md).

자료: var/nutrition/snacks.csv (scripts/fetch_food_nutrition.py 로 미리 받음 · 공공데이터). 없으면 모두 '확인하지 못함'.
이름이 비슷한 정도로 이으면 다른 회사 제품의 값을 말하게 된다 (12-17 확인: 41개 중 10개 넘게 틀림). 그래서
- 자료 이름에 표(data/nutrition_brands.csv)의 브랜드가 있고, 그 이름의 말이 상품명에 모두 있어야 한다.
- 상품명에서 자료 이름을 빼고 남는 말은 포장·수량처럼 제품을 바꾸지 않는 말뿐이어야 한다 — 모르는 말이 남으면 잇지 않는다.
- 여러 맛·묶음 상품, 같은 이름인데 값이 서로 다른 자료는 잇지 않는다.
값은 모두 100g(100mL)당이다. 추천 점수에는 쓰지 않는다.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PATH = ROOT / "var/nutrition/snacks.csv"
BRANDS = ROOT / "data/nutrition_brands.csv"
FIELD = {"단백질": ("protein", "g"), "당": ("sugar", "g"), "칼로리": ("kcal", "kcal"), "나트륨": ("sodium", "mg")}
SINCE = "2023-01"  # 더 오래된 자료는 배합이 바뀌었을 수 있어 쓰지 않는다
LOW_SUGAR = 5.0  # 식품 표시 기준의 '당류 낮음' — 100g당 5g 미만

# 한 상품에 여러 제품이 들어 있다는 말
_MANY = re.compile(
    r"\d+\s*(?:종(?!이)|가지)|모음|버라이어티|패키지|골라|혼합|랜덤|믹스\s*\d|[&＆/]|\+(?!\s*\d)|\d\s*\+\s*(?!\d)|세트(?!\s*$)"
)
# 빼도 같은 제품인 말 — 여기에 없는 말이 남으면 잇지 않는다
_PLAIN = re.compile(
    r"\[[^\]]*(?:로켓|무료|당일|배송|블루존)[^\]]*\]|\(?\s*(?:HACCP|해썹|햅썹)\s*인증\s*\)?"
    r"|\d[\d,.]*\s*(?:kg|g|ml|l|리터|그램)(?![a-z])|\d+\s*(?:개입|개월|개|입|봉지|봉|팩|박스|세트|구|판|통|병|묶음|매|p|ea)(?![a-z가-힣])"
    r"|무료\s*배송|냉장\s*배송|냉장|파손\s*보상|국내산|대용량|[x×*]\s*\d+|[\s,.·()\[\]'\"_\-~:!|]+",
    re.I,
)


def _flat(s: str) -> str:
    return re.sub(r"[\s,.·()\[\]'\"_\-~:!|]+", "", s or "").lower()


# 자료에 식품 종류가 따로 적혀 있으면 상품명에 그 말이 더 있어도 같은 제품이다
_KIND = {
    "농후발효유": r"요거트",
    "아이스밀크": r"아이스밀크|아이스크림|냉동",
    "아이스크림": r"아이스크림|냉동",
    "달걀/메추리알": r"대란|촉촉쫄깃",
}


@lru_cache(maxsize=1)
def _brands() -> tuple[tuple[str, str], ...]:
    """(적힌 말, 브랜드) — 긴 것부터."""
    out = []
    with BRANDS.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out += [(_flat(w), _flat(r["brand"])) for w in [r["brand"], *(r["aliases"] or "").split("|")] if w]
    return tuple(sorted(out, key=lambda x: len(x[0]), reverse=True))


def _read(name: str) -> tuple[str | None, str]:
    """(브랜드, 브랜드를 뺀 나머지) — 같은 뜻의 다른 표기를 하나로."""
    flat = _flat(name)
    got = next(((w, b) for w, b in _brands() if flat.startswith(w)), None)
    rest = flat[len(got[0]) :] if got else flat
    for a, b in (("pro단백", "프로단백"), ("초코클래식", "클래식초코"), ("프로테인", "프로틴")):
        rest = rest.replace(a, b)
    return (got[1] if got else None), rest


def _num(v: str | None) -> float | None:
    try:
        return float((v or "").replace(",", ""))
    except ValueError:
        return None


@lru_cache(maxsize=2)
def _load(_mtime: float) -> dict[str, list[dict]]:
    """브랜드 → 자료들. 열량이 성분 합과 크게 어긋난 자료는 쓰지 않는다 (잘못 적힌 값)."""
    out: dict[str, list[dict]] = {}
    with PATH.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            name = re.sub(r"\(\s*\d[^)]*\)|\d[\d,.]*\s*(?:kg|g|ml)\b", " ", r["name"], flags=re.I)
            name = re.sub(r"probiotic", " ", name, flags=re.I)
            if name.startswith("바이오 ") and r["maker"].startswith("매일유업"):  # 자료에는 '매일'이 없다
                name = "매일" + name
            brand, rest = _read(name)
            if not brand or len(rest) < 2 or r["date"] < SINCE:
                continue
            n = {k: _num(r[k]) for k in ("kcal", "protein", "fat", "carb", "sugar", "sodium")}
            if any(n[k] is None for k in ("kcal", "protein", "fat", "carb", "sugar")):
                continue
            if n["sugar"] > n["carb"] + 0.5 or n["protein"] + n["fat"] + n["carb"] > 105:
                continue
            est = n["protein"] * 4 + n["fat"] * 9 + n["carb"] * 4
            if n["kcal"] > 40 and not 0.65 <= n["kcal"] / max(est, 1) <= 1.25:  # 당알코올·식이섬유는 열량이 낮다
                continue
            first = next((w for w, b in _brands() if b == brand and _flat(name).startswith(w)), "")
            words, seen = [], 0  # 브랜드 뒤의 말들 (브랜드와 붙여 쓴 말은 나머지만)
            for w in map(_flat, name.split()):
                cut = max(0, min(len(w), len(first) - seen))
                seen += len(w)
                words += [_read(brand + w[cut:])[1]] if w[cut:] else []
            words.sort(key=len, reverse=True)
            out.setdefault(brand, []).append({**r, **n, "flat": rest, "words": words})
    return out


def table() -> dict[str, list[dict]]:
    try:
        return _load(PATH.stat().st_mtime)
    except OSError:
        return {}


def _same(title: str, row: dict) -> bool:
    left = title
    for w in [row["flat"]] if row["flat"] in title else row["words"]:
        if w not in left:
            return False
        left = left.replace(w, "", 1)
    return not left or bool(re.fullmatch(_KIND.get(row["kind"], r"(?!)"), left))


def find(title: str | None) -> dict | None:
    """이 상품과 같은 제품이라고 볼 수 있는 자료 하나 (가장 새 것). 조금이라도 모르면 None."""
    title = title or ""
    if _MANY.search(re.sub(r"\[[^\]]*\]", " ", title)):
        return None
    brand, flat = _read(_PLAIN.sub(" ", title))
    hits = [r for r in table().get(brand or "", []) if _same(flat, r)]
    hits = [
        r for r in hits if sum(map(len, r["words"])) == len(flat)
    ] or hits  # 이름이 빠짐없이 같은 것이 있으면 그것만
    if not hits:
        return None
    if not _same_form(title, hits):
        return None
    for key, gap in (("protein", 2.5), ("sugar", 1.5)):  # 같은 이름인데 공장·시기마다 값이 다르면 어느 쪽인지 모른다
        got = [r[key] for r in hits]
        if max(got) - min(got) > gap:
            return None
    return max(hits, key=lambda r: r["date"])


def _same_form(title: str, hits: list[dict]) -> bool:
    """제품 라인 표(product_lines.yaml)로 형태가 다른 상품(토핑만·당저감·소스·컵 …)이면, 자료 이름도 같은 형태일 때만 잇는다.
    2026-12-18 GPT 검토: '형태가 다르면 정보를 공유하지 않는다'."""
    from app.services.commerce import product_line

    for line in product_line.table().values():
        if not product_line._alias_in(line, product_line._flat(title)):
            continue
        form = product_line.form_of(line, title)
        if form and not all(any(product_line._flat(w) in product_line._flat(r.get("name")) for w in form["words"]) for r in hits):
            return False
    return True


def value(title: str | None, nut: str) -> float | None:
    got = find(title)
    return got[FIELD[nut][0]] if got and nut in FIELD else None


def line(title: str | None, nuts: list[str]) -> str | None:
    """'100g당 단백질 28g · 당류 20g (식약처 자료, 2025-11)'"""
    got = find(title)
    parts = [
        f"{'당류' if n == '당' else '열량' if n == '칼로리' else n} {got[FIELD[n][0]]:g}{FIELD[n][1]}"
        for n in nuts
        if got and n in FIELD and got[FIELD[n][0]] is not None
    ]
    if not parts:
        return None
    return f"{got['base']}당 {' · '.join(parts)} (식약처 자료, {got['date'][:7]})"
