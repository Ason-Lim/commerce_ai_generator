"""'밀푀유나베, 직접 만들까 밀키트로 살까?' — 둘을 나란히 놓고 어느 쪽인지 묻는다 (2026-12-28 카드 계획 2-②).

무엇이 잘못됐나: '밀푀유나베 직접 만들까 밀키트로'를 상품 이름으로 읽어 '값과 양이 맞으면 사셔도 괜찮아요'라고 답했다.
전부터 있던 carry_dish.buy_or_make 는 앞에서 보던 음식이 있을 때만 받는다. 여기서는 음식 이름을 함께 말한 것을 받는다.

원칙
- 사는 쪽은 바로 아래 보여 주는 상품의 이름에 적힌 인분(없으면 중량)과 가격만 말한다. 만드는 쪽의 재료값은 모른다고 말한다 (집에 있는 재료에 따라 다르다).
- 어느 쪽이 낫다고 정하지 않는다. '직접 만들래'는 레시피(carry_dish), '밀키트로 살래'는 인원을 묻고 팩 수를 견준다(kit_first).
음식 이름으로 가르는 코드는 없다. AI 호출은 더하지 않는다.
"""

from __future__ import annotations

import re

from app.services.chat import carry_dish, explain, kit_compare

CHIPS = ["직접 만들래", "밀키트로 살래"]
ASK = "**어느 쪽이 더 끌리세요?**"
_MAKE = re.compile(
    r"(?:직접|집에서)\s*(?:만들|만드|해|하|끓|요리|조리|구워|볶|담)|만들까|만들지|만들어\s*먹|만드는|해\s*먹|끓여\s*먹|끓일까"
)
_BUY = re.compile(r"밀\s*키트|간편식|완제품|사\s*먹|사다\s*먹|사서|사는|살까|살지|구매|시판")
_CHOICE = re.compile(
    r"(?:까|지)(?![가-힣]).*(?:까|지)(?![가-힣])|나을|나아|낫|좋을|좋아\s*\?|어느|뭐가|뭘로|어떤\s*(?:게|쪽)|고민|비교|\bvs\b|차이|저렴|(?:더|쪽이)\s*(?:싸|쌀)",
    re.I,
)
_ONE_SIDE = re.compile(r"말고|대신|추천|찾아|레시피|만드는\s*법|배달|외식|식당")
_LEAD = re.compile(
    r"^(?:(?:오늘|내일|이번|주말|평일|저녁|점심|아침|요즘|혹시|그럼|근데|집들이|손님상)(?:에|에는|은|는|으로)?\s+|주에?\s+|(?:저녁|점심)?\s*메뉴로\s+)+"
)
_COST = re.compile(r"싸|쌀까|저렴|가격|비용|돈|얼마")
_BUY_ANSWER = re.compile(
    r"^(?:음|네|응|그럼|그냥|나는|저는|난|전)?[\s,]*(?:밀\s*키트|간편식|완제품|사는\s*(?:쪽|거|게|것)|사\s*먹)(?:으로|로|을|를|이|가)?\s*"
    r"(?:좀\s*)?(?:살래|살게|살까|할래|할게|하자|사고\s*싶|볼래|좋아|좋을|편해|끌려|선택|먹을래|을래|을게|주세요|줘|요)?\S{0,4}[.!~\s]*$"
)
_ONLY_PART = re.compile(r"소스|양념|육수|다시팩|그릇|냄비|용기")


def dish(text: str | None) -> str | None:
    """직접 만들지 살지를 고르는 말에 든 음식 이름. 그런 말이 아니거나 이름이 없으면 None."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) > 60 or _ONE_SIDE.search(t):
        return None
    make, buy = _MAKE.search(t), _BUY.search(t)
    if not make or not buy or not _CHOICE.search(t):
        return None
    head = _LEAD.sub("", t[: min(make.start(), buy.start())].strip(" ,.?!"))
    name = re.sub(r"(?<=[가-힣]{2})(?:을|를|은|는)$", "", head.strip(" ,.?!"))
    got = carry_dish.dish_of(name) if name and len(name.split()) <= 2 else None
    got = got or carry_dish._named(t)
    return got if got and not carry_dish.raw(got) else None


def named(name: str, cards: list[dict]) -> list[dict]:
    """상품명에 그 음식 이름이 있는 것만 — 된장찌개를 물었는데 밀푀유나베 값을 대지 않게."""
    key = name.replace(" ", "")
    return [c for c in cards if key in re.sub(r"\s", "", c.get("title") or "")]


def main_list(blocks: list[dict]) -> list[dict]:
    """견줘서 고른 상품 칸 — '조건을 넓혀 찾은 추가 후보(추천 아님)' 칸은 아니다."""
    for b in blocks or []:
        if b.get("type") == "product_list" and not (b.get("data") or {}).get("title"):
            return list(b["data"].get("items") or [])
    return []


def from_kits(cards: list[dict]) -> str | None:
    """'2인분 15,900원'. 인분이 적힌 것이 없으면 '700g 10,900원' — 상품명에 양이 적힌 것 가운데 가장 낮은 값."""
    cards = [c for c in cards if c.get("price") and not _ONLY_PART.search(c.get("title") or "")]
    for size in (
        lambda c: kit_compare.serving_text(c["title"]),
        lambda c: explain._wtext(w) if (w := explain.parse_weight(c["title"]).get("weight")) else None,
    ):
        if got := [c for c in cards if size(c)]:
            low = min(got, key=lambda c: c["price"])
            return f"{size(low)} {low['price']:,}원"
    return None


def md(name: str, cards: list[dict], text: str | None = None) -> str:
    low = from_kits(cards)
    found = f" 바로 아래 상품은 **{low}**부터 있어요 (배송비는 따로 확인해 주세요)." if low else ""
    cost = (
        "\n\n집에 있는 재료에 따라 재료값이 달라서, 어느 쪽이 더 싼지는 아직 말씀드릴 수 없어요."
        if _COST.search(text or "")
        else ""
    )
    return (
        f"**{name}**, 이렇게 달라요.\n\n"
        f"- **밀키트로 사면** 손질과 계량이 줄어요.{found}\n"
        "- **직접 만들면** 재료와 간, 양을 원하는 대로 맞출 수 있어요. 양념까지 모두 새로 사면 더 들 수도 있어요."
        f"{cost}\n\n{ASK}"
    )


def buys(text: str | None, state: dict) -> bool:
    """어느 쪽인지 물은 뒤 '밀키트로 살래'."""
    return (state.get("ask1") or {}).get("kind") == "make" and bool(_BUY_ANSWER.match((text or "").strip()))
