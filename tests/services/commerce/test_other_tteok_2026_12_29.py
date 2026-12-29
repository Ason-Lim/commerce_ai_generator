"""'조랭이떡'의 추가 후보에 꿀떡이 섞이던 것 (2026-12-29 사이트 확인)."""

from __future__ import annotations

import pytest

from app.services.commerce import as_asked
from app.services.commerce.search import search_more


def card(title: str) -> dict:
    return {"key": title, "title": title, "category": "식품"}


def test_more_candidates_leave_out_other_tteok():
    found = [card("우리쌀 꿀떡 1kg"), card("맛있는 조랭이떡 1kg"), card("떡볶이떡 쌀떡 1kg")]
    got, _ = search_more("조랭이떡", None, ["떡"], lambda _q: found, set(), text="조랭이떡 찾아줘")
    assert [c["title"] for c in got] == ["맛있는 조랭이떡 1kg", "떡볶이떡 쌀떡 1kg"]


@pytest.mark.parametrize("query", ["조랭이떡", "떡국 떡", "떡볶이 떡", "가래떡"])
def test_snack_tteok_goes_behind(query):
    look = as_asked.reader(query, f"{query} 찾아줘")
    assert "다른 떡" in as_asked.other_tteok(query, "우리쌀 꿀떡 1kg") and look("우리쌀 꿀떡 1kg")
    assert not as_asked.other_tteok(query, "꿀떡 가래떡 세트") and not look(f"국산 {query} 1kg")


@pytest.mark.parametrize(
    "query,said",
    [
        ("꿀떡", "꿀떡 찾아줘"),
        ("떡", "떡 추천해줘"),
        ("조랭이떡", "조랭이떡이랑 꿀떡 찾아줘"),
        ("찹쌀떡", "찹쌀떡 찾아줘"),
    ],
)
def test_other_searches_are_left_alone(query, said):
    assert as_asked.other_tteok(query, "우리쌀 꿀떡 1kg", said) is None
