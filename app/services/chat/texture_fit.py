"""'쫀득한 떡'·'부드러운 소고기' — 식감을 말하면 그 식감을 내는 재료나 종류의 상품을 앞에 둔다 (2026-12-30 사용자).

'쫀득한 떡을 추천할 때는 쫀득한에 맞는 성분이 있는 떡을 추천해야 할 것 같아요. 다른 상품도 …'
전에는 '졸깃한 떡국 떡'에 일반 떡국 떡 넷을 값 순서로 보여 주고 식감 이야기는 하지 않았다.

- 표: data/texture_foods.yaml (식품 × 식감 → 재료·종류, 상품명 표기, 까닭). 식품을 더할 때 코드는 고치지 않는다.
- 상품 정보에는 성분표가 없다. 상품명에 적힌 것만 보고, 표기가 없으면 확인하지 못했다고 말한다.
- 표에 없는 식품은 상품명에 그 식감이 적힌 것만 앞에 둔다. 까닭은 지어내지 않는다.
- 맞는 상품이 하나도 없으면 순서를 바꾸지 않고 그렇다고 말한다. AI 호출 없음.
"""

from __future__ import annotations

import contextvars
import functools
import re
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parents[3] / "data" / "texture_foods.yaml"
ENOUGH = 3  # 맞는 상품이 이보다 적으면 맞는 종류로 한 번 더 찾는다
MORE = 5  # 더 찾은 것에서 붙일 수
# 첫 문장 읽기(AI)가 적어 둔 조건 — 찾을 말에서는 '졸깃한'이 빠져 있다 (first_traits.ready 가 적는다)
KEPT: contextvars.ContextVar[str] = contextvars.ContextVar("texture_kept", default="")

_NOT_AFTER = r"\s*(?:거|것|건|게|걸)?\S{0,2}\s*(?:말고|빼|싫|아닌|별로)"
_NOT_BEFORE = r"(?:안|덜|너무)\s*$"


@functools.lru_cache(maxsize=1)
def table() -> dict:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def _t(text: str | None) -> str:
    return " ".join((text or "").split())


@functools.lru_cache(maxsize=16)
def _said(name: str) -> str:
    """그 식감을 말하는 꼴 — '쫀득한·쫀득쫀득하고'. '쫀득쿠키'는 상품 이름이라 받지 않는다."""
    f = table()["feels"][name]
    word = f"|(?:{f['word']})" if f["word"] else ""
    return rf"(?:(?:{f['stem']}){{1,2}}(?:한|하고|하게|하면서|함|했으면){word})(?![가-힣])"


def heard(text: str | None) -> tuple[str, str] | None:
    """(바란다고 한 식감, 손님이 쓴 말). '바삭하지 않은'·'쫀득한 거 말고'는 바란 것이 아니다."""
    t = _t(text)
    for name in table()["feels"]:
        for m in re.finditer(_said(name), t):
            if not re.match(_NOT_AFTER, t[m.end() :]) and not re.search(_NOT_BEFORE, t[: m.start()]):
                word = re.sub(r"(?:하고|하게|하면서|함|했으면)$", "한", m[0]).replace("부드럽고", "부드러운")
                return name, word.replace("졸깃", "쫄깃").replace("존득", "쫀득")
    return None


def bare(text: str | None) -> str:
    """식감 말을 뗀 나머지 — '쫀득한 떡국떡' → '떡국떡'."""
    return _t(re.sub(rf"(?<![가-힣])(?:{'|'.join(map(_said, table()['feels']))})", " ", _t(text)))


def rule(food: str | None, name: str | None) -> dict | None:
    """그 식품에서 그 식감을 내는 재료나 종류. 표에 없으면 상품명의 식감 표기만 보는 규칙."""
    if not name:
        return None
    food = bare(food)
    if hit := next((r for r in table()["rules"] if r["feel"] == name and re.search(r["food"], food)), None):
        return dict(hit, food_name=food)
    return {"feel": name, "food_name": food, "mark": table()["feels"][name]["title"]} if food else None


def want(query: str | None, text: str | None) -> dict | None:
    """이번 검색에서 볼 규칙. 찾을 말에 없으면 앞에서 적어 둔 조건과 손님 문장에서 읽는다."""
    from app.services.chat import first_read

    name, word = heard(text) or heard(KEPT.get()) or heard(first_read.SAID.get()) or (None, None)
    food = bare(query)
    if not name or any(r["feel"] == name and re.search(r["mark"], food) for r in table()["rules"]):
        return None  # '조랭이떡'·'안심'처럼 이미 그 종류를 찾았다
    got = rule(food, name)
    return dict(got, word=word) if got else None


def fits(title: str | None, got: dict) -> bool:
    from app.services.commerce import raw_facts

    t = title or ""
    if got.get("not") and re.search(got["not"], t):
        return False
    return bool(re.search(got["mark"], t)) or bool(got.get("raw") and (r := raw_facts.has(t, got["raw"])) and r["has"])


def mark(cards: list[dict], got: dict) -> tuple[list[dict], int]:
    """(맞지 않는 상품에 까닭을 붙인 카드, 맞는 상품 수). 맞는 상품이 없으면 그대로."""
    good = [fits(c.get("title"), got) and not c.get("off_ask") for c in cards]
    if any(good):
        why = f"상품명만으로는 {got.get('name') or got['feel'] + ' 식감'}인지 알 수 없어요"
        cards = [c if ok or c.get("off_ask") else dict(c, off_ask=why) for c, ok in zip(cards, good, strict=True)]
    return cards, sum(good)


CHECK = "상품 정보에는 성분표가 없으니 원재료명은 판매처에서 확인해 주세요."
CHECK_KIND = "상품명에 적힌 것만 보았으니 자세한 표시는 판매처에서 확인해 주세요."


def note(got: dict | None) -> str | None:
    """추천 위에 적을 말 — 무엇을 보고 앞에 두었는지, 못 찾았으면 못 찾았다고."""
    if not got:
        return None
    word = got.get("word") or got["feel"]
    if name := got.get("name"):
        check = CHECK if "떡" in got["food_name"] else CHECK_KIND
        where = "상품명이나 제조사가 신고한 원재료" if got.get("raw") else "상품명"
        if got["hits"]:
            return f"{got['why']} 그래서 **{word}** 쪽으로 {where}에 **{name}** 표기가 있는 것을 앞에 두었어요. {check}"
        return f"{got['why']} 이번 검색에서는 {where}에 **{name}** 표기가 있는 것을 찾지 못해, 아래 상품이 **{word}** 쪽인지 확인하지 못했어요. {check}"
    if got["hits"]:
        return f"상품명에 **{word}** 식감이 적힌 상품을 앞에 두었어요. 판매자가 적은 말이라 실제 식감은 후기에서 확인해 주세요."
    return None  # '…은 상품명만으로 확인하지 못해요'라는 예전 안내가 그대로 나온다


def stuff(food: str | None, ingredient: str) -> str | None:
    """그 식품에 그 재료가 드는지 — 표에 적힌 사실만."""
    return next(
        (s["text"] for s in table()["stuff"] if re.search(s["food"], food or "") and re.search(s["say"], ingredient)),
        None,
    )
