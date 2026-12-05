"""2026-12-04 사용자 확인: 장어캔 카드 — '손질부터' 문구, 레시피 '장어 통조림'에 '장어캔' 상품이 모두 빠짐."""
from app.services.recipe_chat.pack_fit import same_ingredient


def test_canned_ingredient_matches_can_titles():
    assert same_ingredient("장어 통조림", "동원 장어캔 구이 100g, 3개")[0]
    assert same_ingredient("장어 통조림", "민물장어 CAN 200g")[0]
    assert same_ingredient("장어 통조림", "장어 통조림 양념구이 150g")[0]
    assert not same_ingredient("장어 통조림", "고등어 통조림 400g")[0]
    assert not same_ingredient("장어 통조림", "장어 소스 300g")[0]


def test_steps_card_does_not_say_trimming():
    text = open("app/services/trends/card_plan.py", encoding="utf-8").read()
    assert "손질부터 순서대로" not in text and "재료 준비부터 순서대로" in text
