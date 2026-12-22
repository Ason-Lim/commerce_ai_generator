"""'○○ 쪽으로 2개만 골라서 100g당 가격 비교해 줘. 설탕 없는 걸로만' (2026-12-22, 세 묶음 측정 COMP-12).

전에는 보던 목록 전체(달콤한 것·업소용 3kg까지)를 그대로 100g당 가격으로 늘어놓았다. 여기서는 말한 식품 · 표기 조건 · 개수를 지킨다.
원칙: 판정은 상품명 표기로만. 표기가 없으면 '확인 필요'이고 조건에 맞는 것으로 세지 않는다. 모자라면 모자라다고 말한다. AI 호출 없음.
"""

from __future__ import annotations

import re

_UNIT = re.compile(r"(?:100\s*g|그램|g)\s*(?:당|에)\s*(?:얼마|가격|값|단가)|단위\s*가격")
_ASK = re.compile(r"비교|견줘|골라")
_COUNT = re.compile(r"(?P<n>[2-5]|두|세|네|둘|셋)\s*(?:개|가지)?\s*만")
_N = {"두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4}
# 말한 조건 → (이름, 문장에서 읽는 말, 상품명 표기)
CONDS = (
    (
        "설탕 없음",
        r"설탕\S{0,2}\s*(?:없|안\s*들|안\s*넣)|무설탕|무가당|설탕\s*무첨가",
        r"무설탕|무가당|설탕\s*무첨가|슈가\s*프리",
    ),
    ("100%", r"100\s*%|백\s*퍼센트|만\s*들어간|으로만(?=\s*$|[.!])", r"100\s*%"),
    ("유기농", r"유기농", r"유기농"),
    ("무염", r"무염|소금\s*(?:없|안\s*들)", r"무염"),
)
_BIG = re.compile(r"업소용|대용량|벌크")


def read(text: str) -> dict | None:
    """{'food','n','conds'} — 식품 이름과 100g당 비교를 함께 말한 것. 조건도 개수도 없으면 예전 비교가 받는다."""
    from app.services.chat import food_compare, search_gate

    t = " ".join((text or "").split())
    if not _UNIT.search(t) or not _ASK.search(t) or len(t) > 100:
        return None
    foods = food_compare.concepts_in(t) or ([w] if (w := search_gate.new_food(t, None)) else [])
    m = _COUNT.search(t)
    conds = [c for c in CONDS if re.search(c[1], t)]
    if len(foods) != 1 or not (m or conds):
        return None
    n = (_N.get(m["n"]) or int(m["n"])) if m else 3
    return {"food": foods[0], "n": n, "conds": conds, "big": bool(_BIG.search(t))}


def has_food(cards: list[dict], food: str) -> bool:
    return any(food in re.sub(r"\s+", "", c.get("title") or "") for c in cards)


def pick(got: dict, cards: list[dict]) -> tuple[list[dict], list[str]]:
    """(고른 상품, 뺀 까닭). 표기 조건을 모두 갖추고 100g당 가격을 아는 것만, 낮은 순으로."""
    ok, out = [], []
    for c in cards:
        title = c.get("title") or ""
        name = title[:26]
        if got["food"] not in re.sub(r"\s+", "", title):
            continue
        lack = [label for label, _say, mark in got["conds"] if not re.search(mark, title)]
        if lack:
            out.append(f"{name} — 상품명에 {'·'.join(lack)} 표기 없음")
        elif _BIG.search(title) and not got["big"]:
            out.append(f"{name} — 업소용·대용량")
        elif not c.get("per100g"):
            out.append(f"{name} — 용량을 몰라 100g당 가격을 셈할 수 없음")
        else:
            ok.append(c)
    ok.sort(key=lambda c: c["per100g"])
    return ok[: got["n"]], out


def answer(got: dict, picks: list[dict], out: list[str], full: bool = False) -> str:
    label = "·".join(c[0] for c in got["conds"])
    cond = f"상품명에 **{label}** 표기가 있는 " if label else ""
    if not picks:
        md = f"{cond}**{got['food']}** 중 100g당 가격까지 확인된 상품을 찾지 못했어요. 조건을 풀어 억지로 고르지 않았어요."
    else:
        md = f"{cond}**{got['food']}** {len(picks)}개를 100g당 가격으로 견줬어요."
        if len(picks) < got["n"]:
            md += f" {got['n']}개를 말씀하셨는데 확인된 것은 {len(picks)}개뿐이에요."
        md += "\n" + "\n".join(
            f"- {c.get('title') or ''} — 100g당 **{c['per100g']:,}원** (상품가 {c.get('price') or 0:,}원)"
            for c in picks
        )
    if out:
        md += "\n\n**뺀 것**\n" + "\n".join(f"- {x}" for x in out[:4])
    md += "\n\n원재료는 상품명 표기로만 봤어요. 실제 함량은 판매처의 원재료·영양정보에서 확인해 주세요."
    return md + (" 어느 것이 더 든든한지는 확인할 자료가 없어요." if full else "")
