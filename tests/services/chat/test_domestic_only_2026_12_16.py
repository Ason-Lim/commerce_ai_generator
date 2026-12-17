"""2026-12-16 사용자 결정: 고객이 말한 '국내산'은 추천 자격이다 — 추천·비교표·최저가 배지·추가 후보에 같은 기준."""

from __future__ import annotations

import json

import pytest

from app.services.chat.service import ChatService
from app.services.commerce import asked_for as af
from app.services.recipe_chat.service import RecipeChat

HOME1, HOME2 = "국내산 손질 고등어 1kg", "국산 자반 고등어 500g"
NONE, NORWAY = "비비고 순살 고등어구이 1kg", "곰곰 노르웨이 간고등어 1kg"
MADE, BOTH = "국내제조 노르웨이산 고등어 1kg", "국내산 노르웨이산 고등어 모음 1kg"


def _it(title, price, n):
    return {
        "product_name": title,
        "price": price,
        "product_url": f"https://shop.example.com/{n}",
        "platform_name": "coupang",
        "is_coupang": True,
    }


# 미확인·수입산이 더 싸다 — 섞이면 최저가가 바뀐다
ALL = [
    _it(NORWAY, 3000, 1),
    _it(NONE, 4000, 2),
    _it(MADE, 3500, 3),
    _it(BOTH, 3600, 4),
    _it(HOME1, 12000, 5),
    _it(HOME2, 8000, 6),
]
SID = [f"00000000-0000-4000-8000-00000000000{n}" for n in range(6)]


class Shop:
    def __init__(self, table):
        self.table, self.calls = table, []

    def __call__(self, q, priority=None, sid=None):
        self.calls.append(q)
        got = self.table(q) if callable(self.table) else self.table
        return {"items": [dict(i) for i in got]}


def svc(db, table):
    shop = Shop(table)
    return ChatService(db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), keyword_extractor=None), shop


def lists(res, *, unsure=False):
    return [
        i["title"]
        for b in res["blocks"]
        if b["type"] == "product_list" and ("확인 필요" in (b["data"].get("title") or "")) is unsure
        for i in b["data"]["items"]
    ]


def md(res):
    return json.dumps(res["blocks"], ensure_ascii=False)


def chips(res):
    return [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


@pytest.mark.parametrize(
    "title,item,want",
    [
        (HOME1, "고등어", "domestic"),
        (NONE, "고등어", "unknown"),
        (NORWAY, "고등어", "foreign"),
        (MADE, "고등어", "foreign"),
        (BOTH, "고등어", "conflict"),
        ("국내제조 고등어구이", "고등어", "unknown"),
        ("국내산 천일염 간고등어", "고등어", "unknown"),
        ("국내산 마늘 1kg", "마늘", "domestic"),
        ("제주 손질 고등어", "고등어", "unknown"),  # 지역 이름으로 짐작하지 않는다
        ("한우 국거리 500g", "소고기", "domestic"),
        ("남방대구 스테이크용", "대구", "foreign"),
    ],
)
def test_origin_of(title, item, want):
    assert af.origin_of({"title": title}, item)[0] == want


def test_partner_declared_origin():
    assert af.origin_of({"title": "고등어", "origin_declared": "국내산"})[0] == "domestic"
    assert af.origin_of({"title": "국내산 고등어", "origin_declared": "노르웨이"})[0] == "conflict"
    assert af.origin_of({"title": "고등어", "origin_declared": "중국"})[0] == "foreign"


@pytest.mark.parametrize(
    "text,want",
    [
        ("국내산 고등어 추천해 줘", True),
        ("국산 콩 두부", True),
        ("수입산 말고 고등어 추천해 줘", True),
        ("국내산 고등어, 수입산은 빼고", True),
        ("고등어 추천해 줘", False),
        ("국내산 말고 고등어", False),
        ("국내산이든 수입산이든 고등어", False),
        ("국내산 고등어, 수입산도 괜찮아", False),
        ("국내 제조 고등어", False),
    ],
)
def test_wants(text, want):
    assert af.wants_domestic(text) is want


def test_only_domestic_is_recommended_and_compared(sqlite_db):
    s, _ = svc(sqlite_db, ALL)
    r = s.handle(SID[1], message="국내산 고등어 추천해 줘")
    assert sorted(lists(r)) == sorted([HOME1, HOME2])
    assert sorted(lists(r, unsure=True)) == sorted([NONE, BOTH])
    assert NORWAY not in md(r) and MADE not in md(r)
    unsure = next(b for b in r["blocks"] if "확인 필요" in str(b["data"].get("title")))
    assert unsure["data"]["collapsed"] is True
    assert all(not i.get("role") and not i.get("role_label") and "no" not in i for i in unsure["data"]["items"])
    assert "상품명에 국내산 표기가 있는 상품만 골랐어요" in md(r) and "3,000원" not in md(r)
    # 비교표 · 앞에서부터 2~3개 · 예산 · 더 싼 순 — 모두 국내산 표기 상품만
    for ask in ("고등어 상품 비교", "2~3개 비교해 줘", "1만원 이하요", "싼 순으로 보여 줘"):
        out = s.handle(SID[1], message=ask)
        assert not any(t in md(out) for t in (NONE, NORWAY, MADE, BOTH)), ask
    # 이동 링크는 살아 있다
    key = unsure["data"]["items"][0]["key"]
    assert s.seen_card(SID[1], key)["title"] in (NONE, BOTH)


def test_no_domestic_is_not_filled(sqlite_db):
    s, _ = svc(sqlite_db, ALL[:4])
    r = s.handle(SID[2], message="국내산 고등어 추천해 줘")
    assert lists(r) == [] and lists(r, unsure=True) == []
    assert "찾지 못했어요" in md(r) and {"원산지 미확인 상품 보기", "수입산도 보기"} <= set(chips(r))
    show = s.handle(SID[2], message="원산지 미확인 상품 보기")
    assert sorted(lists(show, unsure=True)) == sorted([NONE, BOTH]) and "국내산으로 확인된 상품이 아니라서" in md(show)
    assert NORWAY not in md(show)


def test_relax_only_when_said(sqlite_db):
    s, shop = svc(sqlite_db, ALL)
    s.handle(SID[3], message="국내산 고등어 추천해 줘")
    r = s.handle(SID[3], message="수입산도 괜찮아")
    assert NORWAY in lists(r) and NONE in lists(r) and "국내산 조건을 풀었어요" in md(r)
    assert not shop.calls[-1].startswith("국내산")
    # 푼 뒤에는 이어지는 말에도 다시 붙지 않는다
    assert NORWAY in lists(s.handle(SID[3], message="고등어 추천해 줘"))


def test_condition_is_kept_in_followups(sqlite_db):
    s, _ = svc(sqlite_db, ALL)
    s.handle(SID[4], message="국내산 고등어 추천해 줘")
    for ask in (
        "고등어 추천해 줘",
        "고등어 3만원 이하로 추천해 줘",
        "구이용 고등어 추천해 줘",
        "고등어 최저가",
        "냉동으로",
        "더 찾아보기",
    ):
        assert not {NORWAY, NONE, MADE, BOTH} & set(lists(s.handle(SID[4], message=ask))), ask
    other = [_it("깐 새우 500g", 9000, 9)]
    s.shopping.table = other
    assert lists(s.handle(SID[4], message="새우 추천해 줘")) == ["깐 새우 500g"]  # 다른 품목에는 잇지 않는다


def test_more_search_uses_same_rule(sqlite_db):
    """'국내산'을 붙여 더 찾은 상품도 같은 기준으로 가른다."""
    extra = [_it("국내산 생물 고등어 2마리", 9900, 11), _it("고등어 필렛", 2000, 12)]
    s, shop = svc(sqlite_db, lambda q: extra if q.startswith("국내산") else ALL[:4])
    r = s.handle(None, message="국내산 고등어 추천해 줘")
    assert any(q.startswith("국내산") for q in shop.calls)
    assert lists(r) == ["국내산 생물 고등어 2마리"] and "고등어 필렛" in lists(r, unsure=True)


def test_two_items_and_broad(sqlite_db):
    s, _ = svc(
        sqlite_db,
        lambda q: ALL if "고등어" in q else [_it("국내산 갈치 1kg", 15000, 21), _it("세네갈 갈치 1kg", 7000, 22)],
    )
    r = s.handle(None, message="국내산 고등어랑 갈치 비교해 줘")
    assert set(lists(r)) <= {HOME1, HOME2, "국내산 갈치 1kg"} and lists(r)


def test_state_after_expiry_keeps_no_titles():
    from app.services.chat import card_expiry, saved

    st = {"origin": {"label": "고등어", "unsure": [{"key": "a", "title": "고등어", "url": "u"}]}}
    assert saved.find_seen(st, "a")[0]["query"] == "고등어 (원산지 확인 필요)"  # 관심 상품 비교에서도 다른 묶음
    assert card_expiry.has_cards(st) and card_expiry.strip(st)["origin"]["unsure"] == [{"key": "a", "url": "u"}]


def test_mcp_search_service():
    from app.domain.commerce.requests import SearchRequest
    from app.services.commerce.search import search_products

    def run(items):
        return search_products(
            SearchRequest(text="국내산 고등어", priority="ranking", limit=10),
            shopping=Shop(items),
            annotate_prices=False,
        )

    res = run(ALL)
    assert sorted(i.product.title for i in res.items) == sorted([HOME1, HOME2]) and any(
        "국내산 표기" in w for w in res.warnings
    )
    none = run(ALL[:3])
    assert none.items == [] and any("찾지 못했어요" in w for w in none.warnings)


def test_budget_after_compare_uses_shown_candidates(sqlite_db):
    """비교표를 본 뒤 '1만원 이하요' — '요'를 검색해 국내산 조건이 사라지던 것."""
    s, shop = svc(sqlite_db, ALL)
    s.handle(SID[5], message="국내산 고등어 추천해 줘")
    s.handle(SID[5], message="고등어 상품 비교")
    n = len(shop.calls)
    r = s.handle(SID[5], message="1만원 이하요")
    assert r["stage"] == "shopping_budget" and len(shop.calls) == n and set(lists(r)) <= {HOME1, HOME2}


def test_recipe_products_use_same_rule(sqlite_db):
    s, shop = svc(sqlite_db, ALL)
    token = af.REQUIRED.set(True)
    try:
        blocks, last, _ = s._products(["고등어"], "x", "ranking")
    finally:
        af.REQUIRED.reset(token)
    assert shop.calls == ["국내산 고등어"] and sorted(i["title"] for i in last) == sorted([HOME1, HOME2])


def test_price_word_is_not_searched_and_chips_keep_origin(sqlite_db):
    """실제 서버(12-16 21:55): '고등어 최저가'를 통째로 찾아 국내산 0개 · 넓은 답의 버튼에서 국내산이 빠짐."""
    s, shop = svc(sqlite_db, ALL)
    s.handle(SID[3], message="국내산 고등어 추천해 줘")
    assert sorted(lists(s.handle(SID[3], message="고등어 최저가"))) == sorted([HOME1, HOME2])
    assert not any("최저가" in q for q in shop.calls)
    r = s.handle(None, message="오늘 저녁 가족 반찬, 제철 국내산 식재료로 추천해 줘")
    assert [c for c in chips(r) if c.endswith("추천해 줘")] and all(
        c.startswith("국내산") for c in chips(r) if c.endswith("추천해 줘")
    )
