"""넓은 첫 말·보던 상품에 이어지는 말·집에 있는 재료 — 측정에 없던 말로 본다 (2026-12-22)."""

from __future__ import annotations

import pytest

from app.services.chat import group_say, own_cook, pick_say, wide_say

CARDS = [
    {"rank": 1, "key": "a", "title": "냉장 닭가슴살 1kg", "price": 9900},
    {"rank": 2, "key": "b", "title": "촉촉한 수비드 닭가슴살 100g 10개", "price": 18900},
    {"rank": 3, "key": "c", "title": "소프트 닭가슴살 100g 10개", "price": 15900},
]


@pytest.mark.parametrize("text", ["장모님 선물 추천해줘", "선물 뭐가 좋아?", "거래처 선물 추천해줘"])
def test_gift_start(text):
    assert wide_say.start(text) == "gift"


@pytest.mark.parametrize(
    "text",
    [
        "부모님 선물용 사과",
        "지역 특산물 선물 골라줘",
        "선물용 화과자 추천해 줘",
        "과자 선물 추천해줘",
        "닭가슴살 추천해줘",
    ],
)
def test_named_food_is_searched(text):
    assert wide_say.start(text) != "gift"


def test_wish_then_one_then_why():
    got = pick_say.read("안 퍽퍽한 걸로", CARDS, None)
    assert got == {"kind": "wish", "wish": "퍽퍽하지 않은 쪽"}
    _md, show = pick_say.wish_md(CARDS, got["wish"])
    assert [c["key"] for c in show] == ["b", "c"]
    one = pick_say.read("가성비로 하나만 골라줘", CARDS, {"wish": got["wish"]})
    md, best, memo = pick_say.one(CARDS, one, {"wish": got["wish"]})
    assert (
        best["key"] == "c" and memo["other"]["key"] == "b" and "덜 추천한 쪽" in md
    )  # 더 싼 냉장 1kg 은 식감 표기가 없다
    assert pick_say.read("왜 그걸 골랐어?", CARDS, memo)["kind"] == "why"
    assert pick_say.read("덜 추천한 걸로 할게", CARDS, memo) == {"kind": "less"}


def test_no_mark_is_not_made_up():
    md, show = pick_say.wish_md(CARDS[:1], "퍽퍽하지 않은 쪽")
    assert not show and "확인할 수 없어서" in md


@pytest.mark.parametrize("text", ["3천 원 이하로 하나만 골라줘", "연어 추천해줘", "왜 그걸 골랐어?", "하나만 정해줘"])
def test_left_to_others(text):
    assert pick_say.read(text, CARDS, None) is None


def test_muted_takes_only_recheck():
    assert pick_say.read("안 퍽퍽한 걸로", CARDS, None, muted=True) is None
    assert pick_say.read("아까 후보 가격만 확인해줘. 새 상품은 추가하지 말고", CARDS, None, muted=True) == {
        "kind": "recheck"
    }


def test_own_cook_keeps_said_facts():
    o = own_cook.begin("카레 셋이. 돼지고기 300g 있고 당근은 없어")
    assert o == {"dish": "카레", "have": ["돼지고기 300g"], "none": ["당근"], "people": 3}
    got = own_cook.follow("당근은 있어", o)
    assert "당근" in got["o"]["have"] and got["o"]["none"] == []


@pytest.mark.parametrize(
    "text", ["돼지고기 300g 추천해줘", "카레 레시피 알려줘", "스테이크용 고기 450g 찾아줘", "파스타 뭐가 맛있어?"]
)
def test_own_cook_not_for_search(text):
    assert own_cook.begin(text) is None


def test_group_extra_needs_group_and_leaves_food():
    c = {"people": 30}
    assert group_say.extra("주문은 아직 하지 마", None, None) is None
    assert group_say.extra("과자 개별 포장이면 좋겠어", c, c) is None
