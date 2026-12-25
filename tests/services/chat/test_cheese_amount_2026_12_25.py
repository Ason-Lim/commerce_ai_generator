"""2026-12-25 사용자 — '모짜렐라 치즈 찾아줘'의 1번이 2.5kg 대용량 피자치즈였다.

치즈는 2kg 을 넘으면 대용량으로 따로 두고, 1번은 1kg 안에서 고른다. 치즈가 들어간 다른 음식은 원래 기준 그대로.
"""

import pytest

from app.services.chat import explain


def _card(title, price):
    return explain.enrich({"title": title, "price": price, "mall": "쿠팡", "shipping_fee": None, "total": None}, {})


def _cheeses():
    return [
        _card("동원 덴마크 모짜렐라 피자치즈 2.5kg 자연치즈99%", 23550),
        _card("[로켓프레시] 국산 원유로 만든 모짜렐라 치즈, 300g, 1개", 9790),
        _card("슈레드 리치골드 피자 모짜렐라 치즈, 1kg, 1개", 12760),
    ]


@pytest.mark.parametrize(
    "ask", ["모짜렐라 치즈 찾아줘", "모짜렐라 찾아줘", "피자치즈 추천해줘", "치즈 추천해줘", "모임에 쓸 모짜렐라 치즈"]
)
def test_home_size_cheese_comes_first(ask):
    got = explain.choose(_cheeses(), ask=ask)
    assert "1kg" in got["picks"][0]["title"]
    assert all("2.5kg" not in p["title"] for p in got["picks"])
    assert got["bulk_held"] == 1
    assert next(c for c in got["others"] if "2.5kg" in c["title"])["bulk"]


@pytest.mark.parametrize("ask", ["모짜렐라 치즈 대용량", "모짜렐라 치즈 2.5kg 찾아줘", "식당에서 쓸 모짜렐라 치즈"])
def test_big_pack_comes_back_when_asked(ask):
    got = explain.choose(_cheeses(), ask=ask)
    assert got["bulk_held"] == 0
    assert any("2.5kg" in p["title"] for p in got["picks"])


def test_two_kilos_is_compared_but_not_first():
    cards = [_card("모짜렐라 치즈 1kg 2개", 18000), *_cheeses()[1:]]
    got = explain.choose(cards, ask="모짜렐라 치즈 찾아줘")
    assert got["bulk_held"] == 0
    assert got["picks"][0]["weight_g"] == 1000


def test_only_big_packs_are_still_shown():
    cards = [_card("모짜렐라 피자치즈 2.5kg", 23550), _card("모짜렐라 치즈 3kg", 30000)]
    got = explain.choose(cards, ask="모짜렐라 치즈 찾아줘")
    assert len(got["picks"]) == 2 and got["bulk_held"] == 0


@pytest.mark.parametrize(
    "ask",
    [
        "치즈돈까스 찾아줘",
        "모짜렐라 치즈 돈까스",
        "치즈볼 추천",
        "체다치즈 팝콘",
        "치즈 넣은 만두",
        "치즈 듬뿍 올린 닭갈비",
        "만두 찾아줘",
    ],
)
def test_foods_with_cheese_in_them_keep_the_old_limit(ask):
    assert explain.bulk_size(_card("모짜렐라 치즈 듬뿍 2.5kg", 25000), ask) is None
    assert explain._house_limits(ask, "모짜렐라 치즈 2.5kg")[0] == explain.HOUSE_G
