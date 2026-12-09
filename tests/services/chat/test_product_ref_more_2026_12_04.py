"""상품 지칭('두 번째 거 살래')·목록별 '더 보기' 버튼 (2026-12-04 사용자 결정)."""

import pytest

from app.services.chat import followup as fu
from app.services.chat import ref_intent, scope_intent


@pytest.mark.parametrize("text, n, buy", [
    ("두 번째 거 살래", 2, True), ("2번 상품 링크 줘", 2, True), ("세번째 거 보여줘", 3, False),
    ("첫 번째", 1, False), ("다섯 번째 상품으로 할게요", 5, True), ("둘째 거 어디서 사?", 2, True),
])
def test_nth_reference(text, n, buy):
    assert ref_intent.parse(text) == {"n": n, "buy": buy}


@pytest.mark.parametrize("text", ["3번", "두 번째 사과 2kg 찾아줘", "이거 살래", "사과 추천해줘", ""])
def test_not_a_reference(text):
    assert ref_intent.parse(text) is None


def test_circled():
    assert ref_intent.circled(2) == "②" and ref_intent.circled(25) == "25번"


def test_more_button_label_names_the_item_and_parses_back():
    assert fu.more_label("귤") == "귤 상품 더 보기"
    assert fu.more_label("아주 긴 검색어가 들어간 상품 이름") == "상품 더 보기"
    assert fu.parse("귤 상품 더 보기") == {"kind": "more", "item": "귤"}
    assert fu.parse("상품 더 보기") == {"kind": "more"}
    assert fu.parse("더 찾아보기") == {"kind": "more"}
    assert fu.is_more("귤 상품 더 보기") and not fu.is_more("로켓배송만")


def test_chips_after_uses_item_label():
    chips = fu.chips_after([], more_left=True, changed=False, item="귤")
    assert chips[-1] == "귤 상품 더 보기"


def test_hot_more_button_is_separate_from_product_more():
    hot = {"turns": [{"stage": "shopping_hot"}]}
    assert scope_intent.asks_more_hot(scope_intent.HOT_MORE_CHIP, hot)
    assert fu.parse(scope_intent.HOT_MORE_CHIP) is None
