"""이름이 맞는 상품만 권하기 — 별명·상표·판매자 이름 (2026-12-24 사용자 PDF '한효주 김'·'지리델피아')."""

from __future__ import annotations

import pytest

from app.services.chat.service import ChatService, relevant
from app.services.recipe_chat.service import RecipeChat
from app.services.trends import hot_names as H
from tests.services.chat.conftest import FakeShopping
from tests.services.chat.test_hot_names_2026_12_24 import GIM, report

GRANDMA = "소문난할머니김 수제 파래 할아버지 곱창김"
# 2026-12-24 실제 쿠팡 결과 7개 (이름, 가격)
PLAIN = [("광천김 이모카세 1호 도시락김 12p, 48g, 1개", 5380), ("소문난삼부자 재래 도시락김", 9820), ("소문난삼부자 재래식탁김, 15g, 12개", 12490),
         ("할아버지 명장 불맛나는 수제 곱창김 소문난 구운 조미 파래 옛날시골 할머니 맥반석 즉석구이 김", 18850),
         ("지도표성경 재래 전장김, 37g, 10개", 23310), ("소문난삼부자 재래 식탁김, 15g, 30개", 26630)]
CHEESE = [("필라델피아 치즈케익 플레인 (냉동)", 22790), ("필라델피아 크림치즈, 190g, 1개입, 2개", 8660)]


def chat(db, found: dict, *rows):
    """found: {검색어: [(상품명, 가격)]} — 없는 검색어는 0건."""
    calls = []

    def shop(_self, q, *_):
        calls.append(q)
        return {"items": [{"product_name": t, "price": p, "platform_name": "쿠팡", "is_coupang": True,
                           "product_url": f"https://www.coupang.com/vp/products/{abs(hash(t))}"} for t, p in found.get(q, [])]}

    svc = ChatService(db, shopping=type("Shop", (FakeShopping,), {"__call__": shop})(),
                      recipe_chat=RecipeChat(statement_factory=str), trend_report=lambda: report(*rows))
    return svc, calls


def lists(res):
    return [([i["title"] for i in b["data"]["items"]], b["data"].get("title") or "", bool(b["data"].get("collapsed")))
            for b in res["blocks"] if b["type"] == "product_list"]


def words(res):
    return "\n".join(b["data"].get("md") or "" for b in res["blocks"])


@pytest.mark.parametrize("ask", ["한효주 김", "한효주김", "한효주김 추천해줘"])
def test_the_named_product_comes_first_and_other_brands_are_kept_apart(sqlite_db, ask):
    svc, calls = chat(sqlite_db, {"한효주 김": [*PLAIN, (GRANDMA, 29900)], "소문난할머니김": [PLAIN[3], (GRANDMA, 29900)]}, *GIM)
    res = svc.handle(None, message=ask)
    first, *rest = lists(res)
    assert first[0] == [GRANDMA]
    assert rest and all("이름이 다른 비슷한 김" in title and folded for _, title, folded in rest)
    assert "같은 제품인지는 확인하지 못했어요" in words(res) and "소문난 할머니김" in words(res)
    assert len(calls) <= 3


def test_no_named_product_means_no_other_brand(sqlite_db):
    svc, _ = chat(sqlite_db, {"한효주 김": PLAIN}, *GIM)
    res = svc.handle(None, message="한효주 김")
    assert not lists(res) and "이름만 비슷한 다른 상품은 보여 드리지 않았어요" in words(res)


def test_a_seller_name_is_not_answered_with_a_lookalike_brand(sqlite_db):
    svc, _ = chat(sqlite_db, {"지리델피아": CHEESE}, ("지리델피아", 32.7))
    res = svc.handle(None, message="지리델피아 추천해줘")
    said = words(res)
    assert not lists(res)
    assert "**지리델피아**는 지리산 농산물을 파는 판매자 이름이에요." in said
    assert "지금은 **지리델피아** 상품을 찾지 못했어요" in said and "이런 상품은 어떠세요" not in said and "모아 봤어요" not in said


def test_a_seller_name_still_finds_its_own_product(sqlite_db):
    svc, _ = chat(sqlite_db, {"지리델피아": [*CHEESE, ("깊은산속 지리델피아 쑥떡 1kg", 20000)]}, ("지리델피아", 32.7))
    [(titles, _, _)] = lists(svc.handle(None, message="지리델피아 추천해줘"))
    assert titles == ["깊은산속 지리델피아 쑥떡 1kg"]


def test_the_card_says_it_is_a_seller():
    assert H.labels("지리델피아", [])["what"] == "지리산 농산물을 파는 판매자 이름이에요."
    assert H.product_names("생크림") is None  # 누구나 아는 식품은 이름으로 거르지 않는다


def test_only_the_tail_of_another_name_is_not_a_match():
    assert not relevant("필라델피아 치즈케익 플레인 (냉동)", ["지리델피아"])
    for title, ask in (("필라델피아 크림치즈 190g", "필라델피아"), ("휘태커스 다크 초콜릿", "휘태커스초콜릿"), ("풀무원콩두부 300g", "국산콩두부"),
                       ("소문난 할아버지김 20봉", "할아버지김")):
        assert relevant(title, [ask]), title


@pytest.mark.parametrize("rows", [GIM, [("팥죽", 38.6)]])
def test_why_is_answered_while_the_budget_question_is_open(sqlite_db, rows):
    svc, calls = chat(sqlite_db, {"한효주 김": [*PLAIN, (GRANDMA, 29900)]}, *rows)
    sid = svc.handle(None, message="한효주 김")["session_id"]
    before = len(calls)
    res = svc.handle(sid, message="한효주 김이 뜨는 이유")
    assert "**한효주김**" in words(res) and "찾을 식품 이름인지" not in words(res)
    assert len(calls) == before and not lists(res)


def test_the_budget_answer_still_works(sqlite_db):
    svc, _ = chat(sqlite_db, {"한효주 김": [*PLAIN, (GRANDMA, 29900)]}, *GIM)
    sid = svc.handle(None, message="한효주 김")["session_id"]
    assert GRANDMA in lists(svc.handle(sid, message="3만원 이하"))[0][0]
