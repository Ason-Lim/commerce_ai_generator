"""'떡국 떡 찾아줘'를 '떡'으로만 찾던 것 — 요리 이름과 그 재료를 붙여 말하면 둘을 함께 찾는다 (2026-12-29 사용자)."""

from __future__ import annotations

import pytest

from app.services.chat.service import shopping_terms


@pytest.mark.parametrize(
    "say,query,terms",
    [
        ("떡국 떡 찾아줘", "떡국 떡", ["떡"]),
        ("떡국용 떡 추천해줘", "떡국 떡", ["떡"]),
        ("떡국에 넣을 떡 찾아줘", "떡국 떡", ["떡"]),
        ("설날 떡국 떡을 사고 싶어요", "떡국 떡", ["떡"]),
        ("쌀 떡국 떡 추천해줘", "쌀 떡국 떡", ["떡"]),
        ("떡볶이 떡 찾아줘", "떡볶이 떡", ["떡"]),
        ("만두국 만두 찾아줘", "만두국 만두", ["만두"]),
        ("미역국 미역 찾아줘", "미역국 미역", ["미역"]),
        ("김밥 김 찾아줘", "김밥 김", ["김"]),
        ("칼국수 면 찾아줘", "칼국수 면", ["칼국수"]),
    ],
)
def test_dish_and_its_item_stay_together(say, query, terms):
    assert shopping_terms(say) == (query, terms)


@pytest.mark.parametrize(
    "say,query",
    [
        ("떡국 추천해줘", "떡국"),
        ("김밥 추천해줘", "김밥"),
        ("떡국이랑 떡 찾아줘", "떡"),
        ("국거리 소고기 찾아줘", "국거리 소고기"),
        ("냉면 김치 찾아줘", "냉면 김치"),
        ("떡국떡 찾아줘", "떡국떡"),
    ],
)
def test_other_words_are_left_alone(say, query):
    assert shopping_terms(say)[0] == query


def test_refused_pair_is_not_searched():
    assert "떡국 떡" not in shopping_terms("떡국 떡 말고 만두 찾아줘")[0]


def test_titles_that_name_the_dish_come_first():
    from app.services.commerce import as_asked

    look = as_asked.reader("떡국 떡", "떡국 떡 찾아줘")
    assert look("칠갑 쫄깃한 순쌀떡 2Kg") and look("신당동 떡볶이떡 2kg")
    assert look("풀무원 쌀 떡국떡") is None and look("송학식품 떡국 떡 3.75kg") is None
    assert as_asked.reader("떡볶이 떡", "떡볶이 떡 찾아줘")("떡볶이떡 (누들밀떡) 1kg") is None
