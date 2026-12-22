"""음식 이름이 없는 첫 마디와 그 뒤의 조건 (occasion.py) — 읽기와 답의 원칙."""

from __future__ import annotations

import pytest

from app.services.chat import broad_ask, meal_talk, occasion, shop_hold


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("오늘 시험 합격했어! 기분 낼 만한 거 추천해줘", "good"),
        ("성탄절 저녁에 뭐 차리면 좋을까", "christmas"),
        ("추석 음식 뭐부터 준비하지?", "holiday"),
        ("혼밥하기 좋은 걸로 골라줘", "alone"),
        ("몰라 그냥 맛있는 거 추천해줘", "any"),
    ],
)
def test_start(text, kind):
    assert occasion.start(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        "크리스마스 케이크 추천해줘",
        "추석 선물 추천해줘",
        "명절에 한우 추천해줘",
        "떡국 끓이는 법 알려줘 설에 먹게",
        "맛있는 거 추천해줘",
        "오늘 뭐 먹지?",
        "파티에 쓸 치즈 찾아줘",
        "배송 언제 와?",
        "추석에 먹을 송편 추천",
    ],
)
def test_not_start(text):
    """이름을 말했거나 다른 부탁이면 받지 않는다 — 평소 길이 받는다."""
    assert occasion.start(text) is None


def test_facts_keep_and_change():
    o = occasion.merge({"kind": "christmas"}, occasion.facts("우리 셋이고 오븐은 없어"))
    assert o["people"] == 3 and o["no_tools"] == ["오븐"]
    o = occasion.merge(o, occasion.facts("해물은 빼자. 알레르기는 아니야"))
    assert o["avoid"] == ["seafood"] and o["people"] == 3
    md, _chips, names = occasion.answer(o, True, True)
    assert "입맛" in md and "원재료" in md and len(names) <= 3


def test_directions_differ_and_one_question():
    for kind in occasion.SETS:
        md, _c, names = occasion.answer({"kind": kind})
        ways = [occasion.FOODS[n][0] for n in names]
        assert len(ways) == len(set(ways)) <= 3
        assert md.count("?") <= 1


def test_no_question_when_told():
    md, _c, _n = occasion.answer({"kind": "any", "no_ask": True})
    assert "?" not in md


def test_deadline_never_confirms():
    md = occasion.deadline_md({"kind": "christmas", "deadline": "12월 23일"})
    assert "확정이라고 말씀드릴 상품이 없어요" in md


def test_no_alcohol_or_effect_claims():
    for kind in occasion.SETS:
        md = occasion.answer({"kind": kind})[0]
        assert not any(w in md for w in ("와인", "맥주", "건강", "효능", "인기"))


def test_stock_reads_use_not_sales():
    assert broad_ask.read("냉장고에 쟁여 두고 여러 번 쓸 거 추천해줘") == "stock"
    assert broad_ask.read("집에 두고 먹을 간식 추천해줘") != "stock"
    assert "판매량을 본 것은 아니에요" in broad_ask.stock("")[0]


def test_what_eat_needs_a_fact():
    assert meal_talk.start("오늘 뭐 먹지? 집에서 둘이 먹을 거야")
    assert not meal_talk.start("오늘 뭐 먹지?")
    assert not meal_talk.start("집에서 뭐 먹지 치킨 시켜 먹을까")


def test_part_not_bought_is_not_stop():
    assert shop_hold.read("양념은 따로 안 살래") == "no_new"
    assert shop_hold.read("오늘은 안 살래") != "no_new"


def test_kit_keeps_dish_name_when_kit_is_a_ranked_word(monkeypatch):
    """실제 식품 순위 자료가 있으면 '전골 키트'가 '키트'로 줄었다 — 자료가 있든 없든 음식 이름을 지킨다."""
    from app.services.chat import service

    monkeypatch.setattr(service, "_known_food_word", lambda tokens: "키트")
    query, terms = service.shopping_terms("어른 셋 저녁용 만두전골 키트. 칼질 없이 끝내고 싶어")
    assert query == "만두전골 키트" and "만두전골" in terms
