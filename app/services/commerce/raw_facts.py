"""떡 상품의 원재료 — 제조사가 식품안전나라에 신고한 것 (2026-12-30 사용자: '식품 안전나라 api에서 확인이 어렵나요?').

자료: var/nutrition/ingredients.csv (scripts/fetch_food_ingredients.py · C002 품목제조보고 원재료). 떡은 `--tteok` 으로 받는다.
12-30 에 쿠팡 떡 상품과 견줘 보니 바코드가 없고, 이름까지 똑같은 것은 드물다. 그래서
- **같은 회사가 신고한 같은 종류(떡국떡·조랭이떡 …)** 를 모아, 그 신고가 모두 같을 때만 '있다·없다'를 말한다. 하나라도 다르면 모른다.
- 상품명에 쑥·현미처럼 다른 재료가 적혀 있으면 그 재료가 든 신고끼리만 본다.
- 이 자료의 원재료 순서는 많이 든 순서가 아니고 함량도 없다. 비율이나 순위를 말하지 않는다.
"""

from __future__ import annotations

import re
from functools import lru_cache

from app.services.commerce import ingredients

SINCE = "2016"  # 더 오래된 신고는 배합이 바뀌었을 수 있다
KINDS = (
    ("조랭이떡", r"조랭이"),
    ("떡국떡", r"떡국"),
    ("떡볶이떡", r"떡볶이"),
    ("가래떡", r"가래떡"),
    ("찹쌀떡", r"찹쌀떡|모찌"),
    ("인절미", r"인절미"),
)
_CORP = re.compile(
    r"\(?(?:주식회사|유한회사|농업회사법인|영농조합법인|농업법인|합자회사)\)?|\((?:주|유|합)\)|㈜|\([^)]*\)|제?\s*\d\s*공장|[가-힣]{2}공장"
)
_SUFFIX = re.compile(r"(?:종합식품|식품산업|식품|농산|푸드|에프앤비|제과|유통)$")
# 배합이 달라지는 말 — 상품명과 신고한 이름에 똑같이 있어야 같은 종류다
_OTHER = (
    "쑥",
    "현미",
    "흑미",
    "오색",
    "삼색",
    "단호박",
    "호박",
    "고구마",
    "치즈",
    "곤약",
    "귀리",
    "보리",
    "밀",
    "누들",
    "콩",
    "흑임자",
    "꽃",
)
_SAY = {
    "찹쌀": r"찹쌀|찰쌀",
    "쌀": r"(?<!찹)쌀|멥쌀",
    "멥쌀": r"(?<!찹)쌀|멥쌀",
    "밀가루": r"밀가루|소맥|밀전분",
    "밀": r"밀가루|소맥|밀전분",
}


def _flat(s: str | None) -> str:
    return re.sub(r"[\s,.·()\[\]'\"_\-~:!|/]+", "", s or "")


def _kind(name: str) -> str | None:
    return next((k for k, rx in KINDS if re.search(rx, name)), None)


def _others(name: str) -> frozenset[str]:
    return frozenset(w for w in _OTHER if w in name)


@lru_cache(maxsize=2)
def _index(_size: int) -> dict[tuple[str, str], list[dict]]:
    out: dict[tuple[str, str], list[dict]] = {}
    for r in ingredients.table().values():
        name = _flat(r.get("name"))
        if not (kind := _kind(name)) or (r.get("permit") or "")[:4] < SINCE:
            continue
        core = _flat(_CORP.sub("", r.get("maker") or ""))
        if len(core) >= 2:
            out.setdefault((core, kind), []).append(dict(r, flat=name))
    return out


def _maker(title: str, core: str) -> bool:
    """상품명에 그 회사가 적혀 있나. 두 글자 이름과 '식품'·'농산'을 뗀 이름은 맨 앞에 적힌 때만 — '별가'가 다른 말에 끼지 않게."""
    flat, short = _flat(title), _SUFFIX.sub("", core)
    return len(core) >= 3 and core in flat or len(short) >= 2 and flat.startswith(short)


def has(title: str | None, ingredient: str) -> dict | None:
    """{'has': 신고한 원재료에 있나, 'maker', 'kind', 'raw': [...], 'n': 신고 수} 또는 모르면 None."""
    title = title or ""
    if not (kind := _kind(_flat(title))) or not ingredient:
        return None
    index = _index(len(ingredients.table()))
    rx = re.compile(_SAY.get(ingredient) or re.escape(ingredient))
    cores = {c for c, k in index if k == kind and _maker(title, c)}
    if len(cores) != 1:  # 회사를 모르거나 둘 이상으로 읽힌다
        return None
    core = cores.pop()
    rows = [r for r in index[core, kind] if _others(r["flat"]) == _others(_flat(title).replace(core, ""))]
    found = {bool(rx.search(r["raw"])) for r in rows}
    if len(found) != 1:
        return None
    new = max(rows, key=lambda r: r.get("permit") or "")
    lists = [ingredients.items(r["raw"]) for r in rows]
    both = [
        x for x in ingredients.items(new["raw"]) if all(x in one for one in lists)
    ]  # 어느 신고가 이 상품인지는 모른다
    return {
        "has": found.pop(),
        "maker": core,
        "kind": kind,
        "raw": both,
        "same": len({frozenset(x) for x in lists}) == 1,
        "n": len(rows),
    }


def line(title: str | None) -> str | None:
    """'원재료 뭐야?'의 답 — 같은 회사, 같은 종류의 신고가 쌀에 대해 모두 같을 때, 가장 새 신고로."""
    got = has(title, "쌀")
    if not got or not got["raw"]:
        return None
    more = "" if got["same"] else f" (신고 {got['n']}건에 모두 적힌 것만, 제품에 따라 다른 재료가 더 있을 수 있어요)"
    return (
        f"제조사가 식품안전나라에 신고한 {got['maker']}의 {got['kind']} 원재료: {', '.join(got['raw'][:8])}{more} "
        "(적힌 순서가 많이 든 순서는 아니에요) · 같은 회사의 같은 종류를 본 것이라 이 상품의 표시는 포장에서 확인해 주세요"
    )


_TTEOK = re.compile(r"조랭이|떡국\s*떡|가래\s*떡|떡볶이\s*떡|쌀\s*떡|밀\s*떡|찹쌀\s*떡|인절미")


def note(query: str | None, cards: list[dict], most: int = 5) -> str | None:
    """떡을 찾아 준 답에 붙이는 말 — 묻지 않아도 신고한 원재료를 함께 적는다 (2026-12-30 사용자가 준 평가: '원재료 정보의 깊이가 부족')."""
    if not _TTEOK.search(query or ""):
        return None
    rows = [
        (c["rank"], got)
        for c in cards[:most]
        if c.get("rank") and (got := has(c.get("title"), "쌀")) and got["raw"] and len(_kinds(c["title"])) == 1
    ]
    if not rows:
        return None
    md = "**제조사가 식품안전나라에 신고한 원재료**를 찾아봤어요.\n" + "\n".join(
        f"- {n}번 {g['maker']}의 {g['kind']}: {', '.join(g['raw'][:8])}{'' if g['same'] else f' (신고 {g["n"]}건에 모두 적힌 것만)'}"
        for n, g in rows
    )
    return md + "\n같은 회사, 같은 종류의 신고를 본 것이라 이 상품의 표시는 포장에서 확인해 주세요."


def _kinds(title: str) -> list[str]:
    return [k for k, rx in KINDS if re.search(rx, _flat(title))]
