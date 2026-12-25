"""레시피 카드 아래 안내의 핵심 재료 (2026-12-25 사이트: 닭볶음탕에 '핵심 재료: 양파'만 나오고 닭은 빠졌다)."""

from __future__ import annotations

import pytest

from app.services.recipe_chat.ai_recipe import AiRecipes, consistency, named_in_dish, shown_core


@pytest.mark.parametrize(
    ("name", "dish"),
    [
        ("닭", "닭볶음탕"),
        ("닭고기", "닭볶음탕"),
        ("닭볶음탕용 닭", "매운 닭볶음탕"),
        ("닭", "안동찜닭"),
        ("무", "무생채"),
        ("굴", "굴국밥"),
    ]
    + [("떡", "궁중 떡볶이"), ("콩", "콩국수"), ("쪽파", "쪽파김치"), ("소고기", "소고기 미역국")],
)
def test_an_ingredient_in_the_dish_name(name, dish):
    assert named_in_dish(name, dish)


@pytest.mark.parametrize(
    ("name", "dish"),
    [
        ("무", "오징어무침"),
        ("무", "무침회"),
        ("떡", "떡갈비"),
        ("콩", "콩나물국"),
        ("파", "파스타"),
        ("게", "게맛살 샐러드"),
        ("양파", "닭볶음탕"),
    ],
)
def test_a_letter_that_is_part_of_another_word_is_not_an_ingredient(name, dish):
    assert not named_in_dish(name, dish)


def test_the_main_ingredient_comes_first_even_for_a_stored_recipe():
    basis = {"core": ["양파"], "core_from": "공개 레시피 재료", "guessed": ["닭", "감자", "들기름"]}
    core, guessed, source = shown_core("닭볶음탕", basis, ["닭볶음탕용 닭", "감자", "양파", "대파"])
    assert core == ["닭", "양파"] and guessed == ["감자"] and source == "요리 이름 · 공개 레시피 재료"


def test_nothing_changes_when_the_dish_name_has_no_ingredient():
    basis = {"core": ["마늘"], "core_from": "공개 레시피 재료", "guessed": ["새우"]}
    assert shown_core("감바스", basis, ["손질 새우", "마늘"]) == (["마늘"], ["새우"], "공개 레시피 재료")


def test_a_new_recipe_confirms_the_main_ingredient_from_the_dish_name():
    said = {
        "known": True,
        "what": "닭과 감자를 매콤하게 졸인 요리",
        "core_ingredients": ["닭고기", "감자", "양파"],
        "method": "끓이기",
    }
    made = AiRecipes(None, identifier=lambda text: said, references=lambda dish: [])
    basis = made.identify("닭볶음탕", menu=["양파"])["basis"]
    assert basis["core"] == ["닭고기", "양파"] and basis["unconfirmed"] == ["감자"]
    # '닭고기'라고 확인하고 재료표에 '닭볶음탕용 닭'이라고 써도 빠진 것이 아니다
    record = {
        "ingredients": [{"name": "닭볶음탕용 닭"}, {"name": "양파"}],
        "steps": [{"text": "냄비에 닭과 양파를 넣고 끓여 주세요."}],
        "tools": ["냄비"],
    }
    assert consistency(record, core=basis["core"]) == []
