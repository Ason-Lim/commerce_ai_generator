"""구매 상황 유형 (2026-12-03 외부 검토 반영 — claude/trend_post_purchase_types_2026-12-03.md).

지금까지 글 유형 6종은 '관심이 어떻게 변했나'(트렌드 관점)에 맞춰져 있었다. 여기에 고객의 구매 질문
('얼마나 살까 · 누구에게 줄까 · 어떻게 먹을까')에 답하는 유형을 더한다. 트렌드는 소재를 찾는 데 쓰고, 본문은 선택을 돕는다.

* 확인할 수 있는 사실만 쓴다 — 상품명 표기(중량·수량·포장 말), 확인 시각의 가격, 출처 있는 레시피.
  맛·향·적정 인분·조리 시간·보관 기간은 상품명으로 채우지 않는다(검증된 자료가 생길 때 유형을 더한다).
* 평가어 없음(추천·가성비·최고 X). '맞는 이유' 대신 '상품명·가격으로 확인되는 사실'만.

| 유형 | 조건 | 본문 머리 |
|---|---|---|
| size  소량·대용량 판단형 | 살아 있는 가격 + 총중량 있는 상품 2개 이상, 가장 큰 구성이 가장 작은 구성의 2배 이상 | 작은 구성과 큰 구성, 이렇게 달라요 |
| gift  선물 맞춤형       | 상품명에 선물·세트·개별포장·쇼핑백 표기 상품 2개 이상 (주제에 선물 말이 있으면 1개) | 나눠 주거나 선물할 때 볼 것 |
| scene 먹는 장면형       | 출처 있는 레시피가 있을 때 | 이렇게 먹어요 — {레시피} |
"""
from __future__ import annotations

import re
from datetime import datetime

from app.services.trend_posts import frame, policy
from app.services.trend_posts.model import PostProduct, PostRecipe, PostSection

TYPES = {"size": "소량·대용량 판단형", "gift": "선물 맞춤형", "scene": "먹는 장면형"}
TITLES = {
    "size": ["{k}, 작은 구성과 큰 구성 — 100g당 값과 총액으로 보기", "{k} 처음 사 본다면, 한 팩과 묶음부터 비교해요"],
    "gift": ["{k} 선물, 상품명에 적힌 구성·포장부터 보기", "나눠 줄 {k}, 세트·포장 구성 살펴보기"],
    "scene": ["{r} 만들 때 필요한 {k}, 재료와 상품 구성", "{k}{ro} {r} 만들기 — 재료부터 확인해요"],
}
HEADS = {"size": "작은 구성과 큰 구성, 이렇게 달라요", "gift": "나눠 주거나 선물할 때 볼 것", "scene": "이렇게 먹어요"}
SIZE_RATIO = 2.0
GIFT = re.compile(r"선물\s*세트|선물용|선물|세트|개별\s*포장|낱개\s*포장|쇼핑백|보자기|답례|명절")
_GIFT_TOPIC = re.compile(r"선물|세트|답례")


def _short(title: str, n: int = 30) -> str:
    t = re.sub(r"^\[[^\]]*\]\s*", "", (title or "").split(",")[0]).strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _live(products: list[PostProduct], now: datetime | None) -> list[tuple[int, PostProduct, float]]:
    """(표 번호, 상품, 총중량 g) — 총중량과 살아 있는 가격이 둘 다 있는 상품만."""
    return [(n, p, g) for n, p in enumerate(products, start=1)
            if (g := frame.grams_total(p.title)) and p.price_krw and not policy.is_stale(p.price_checked_at, now)]


def size_section(products: list[PostProduct], now: datetime | None = None) -> PostSection | None:
    """가격 숫자는 문장에 쓰지 않는다(정책 numbers — 가격은 확인 시각과 함께 상품 표에만). 표 번호와 100g당 차이 % 로."""
    rows = _live(products, now)
    if len(rows) < 2:
        return None
    ns, ps, gs = min(rows, key=lambda x: (x[2], x[1].price_krw))
    nb, pb, gb = max(rows, key=lambda x: (x[2], -x[1].price_krw))
    if gb < gs * SIZE_RATIO:
        return None
    us, ub = ps.price_krw / gs, pb.price_krw / gb
    diff = round(abs(ub - us) * 100 / us)
    cmp = (f"큰 구성이 약 {diff}% 낮아요" if ub < us else f"큰 구성이 약 {diff}% 높아요" if ub > us else "거의 같아요")
    bundle = frame.weight_count(pb.title)
    many = f", {bundle['count']}개 묶음" if bundle["basis"] in ("option", "times") and (bundle["count"] or 1) > 1 else ""
    return PostSection(heading=HEADS["size"], items=[
        f"처음 조금 먹어 보려면 — 아래 표 {ns}번 {_short(ps.title)} (총 {frame._fmt_g(gs)})",
        f"여러 번 나눠 먹으려면 — 아래 표 {nb}번 {_short(pb.title)} (총 {frame._fmt_g(gb)}{many})",
        f"100g당 값은 {cmp}. 총액은 작은 구성이 적어요 (표의 가격 확인 시각 기준 · 배송비 별도).",
        "큰 구성은 보관 방법(냉동·냉장)과 보관할 자리를 판매 페이지에서 먼저 확인해 주세요.",
    ])


def gift_section(topic: str, products: list[PostProduct]) -> PostSection | None:
    hits = [(p, sorted({m.group(0).replace(" ", "") for m in GIFT.finditer(p.title)})) for p in products]
    hits = [(p, w) for p, w in hits if w]
    if len(hits) < (1 if _GIFT_TOPIC.search(topic or "") else 2):
        return None
    lines = [f"{_short(p.title)} — 상품명 표기: {'·'.join(w)}" + (f" · {frame.amount_label(p.title)}" if frame.amounts(p.title) else "")
             for p, w in hits[:4]]
    lines.append("쇼핑백·포장 포함 여부와 받는 날짜는 상품명만으로 알 수 없어요 — 판매 페이지 옵션에서 확인해 주세요.")
    return PostSection(heading=HEADS["gift"], items=lines)


def scene_section(recipe: PostRecipe | None) -> PostSection | None:
    if not recipe or not recipe.name:
        return None
    lines = [f"{recipe.name} — 출처: {recipe.source_label}" + (f" · 조리 {recipe.step_count}단계" if recipe.step_count else "")]
    if recipe.ingredients:
        lines.append("필요한 재료: " + ", ".join(recipe.ingredients[:10]) + (" 등" if len(recipe.ingredients) > 10 else "")
                     + " (레시피 원문 기준)")
    lines.append("집에 있는 재료부터 확인하고, 없는 것만 아래 상품에서 보세요. 자세한 순서는 원문에서 확인해 주세요.")
    return PostSection(heading=f"{HEADS['scene']} — {recipe.name}", items=lines)


def qualifying(topic: str, products: list[PostProduct], recipe: PostRecipe | None, now: datetime | None = None) -> list[str]:
    out = []
    if size_section(products, now):
        out.append("size")
    if gift_section(topic, products):
        out.append("gift")
    if scene_section(recipe):
        out.append("scene")
    return out


def section(ptype: str | None, topic: str, products: list[PostProduct], recipe: PostRecipe | None,
            now: datetime | None = None) -> PostSection | None:
    if ptype == "size":
        return size_section(products, now)
    if ptype == "gift":
        return gift_section(topic, products)
    if ptype == "scene":
        return scene_section(recipe)
    return None


def _ro(word: str) -> str:
    """'로'/'으로' — 받침이 있으면(ㄹ 받침 빼고) '으로'."""
    c = (word or " ")[-1]
    if not "가" <= c <= "힣":
        return "로"
    jong = (ord(c) - 0xAC00) % 28
    return "으로" if jong and jong != 8 else "로"


def title(ptype: str, topic: str, recipe: PostRecipe | None) -> str | None:
    bank = TITLES.get(ptype)
    if not bank or (ptype == "scene" and not (recipe and recipe.name)):
        return None
    return frame.pick(bank, topic, "rbuy").format(k=topic, r=getattr(recipe, "name", "") or topic, ro=_ro(topic))
