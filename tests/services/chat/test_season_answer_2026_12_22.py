"""제철 질문은 결론 먼저, 조건 바꾸는 칸은 상품 위로 (2026-12-22 UI/UX 의견 반영)."""

from __future__ import annotations

import pytest

from app.services.chat import blocks as B
from app.services.chat import season_answer as sa


@pytest.mark.parametrize(
    "line, want",
    [
        ("보통 5월부터 8월까지가 제철이에요", [5, 6, 7, 8]),
        ("11월~이듬해 2월", [1, 2, 11, 12]),
        ("3~5월, 9~11월에 맛있어요", [3, 4, 5, 9, 10, 11]),
        ("4월과 9월", [4, 9]),
        ("연중 나와요", []),
        ("겨울이 제철이에요", []),
        ("9~10월에 거두고 저장해 이듬해 봄까지 팔아요", []),
        ("7월은 금어기라 9월부터 11월", []),
    ],
)
def test_months(line, want):
    assert sa.months(line) == want


def test_conclusion_only_compares_month():
    off = sa.conclusion("보통 5월부터 8월까지", 12)
    assert off["in_season"] is False and "지금(12월)" in off["md"] and "5~8월" in off["md"]
    on = sa.conclusion("11월~이듬해 2월", 12)
    assert on["in_season"] is True and "제철로 꼽는 때" in on["md"]
    assert sa.conclusion("연중 나와요", 12) is None
    for word in ("많이 찾", "인기", "1년 내내"):  # 확인한 자료가 없는 말은 만들지 않는다
        assert word not in off["md"] + on["md"]


def test_arrange_moves_only_refine_blocks():
    a, b = {"type": "product_list", "data": {"items": [1]}}, {"type": "product_list", "data": {"items": [2]}}
    chips, tail = B.refine(B.chips(["로켓배송만"])), B.notice("확인")
    season = B.season(sa.conclusion("5월~8월", 12))
    got = sa.arrange([season, a, b, chips, tail])
    assert [x["type"] for x in got] == ["season", "chips", "product_list", "product_list", "notice"]
    assert got[2] is a and got[3] is b  # 상품 순서는 그대로
    assert "찾은 상품은 아래에" in got[0]["data"]["md"]
    assert sa.arrange(got) == got  # 두 번 불러도 같다
    alone = [season, tail]
    assert sa.arrange(alone) == alone  # 상품이 없으면 '아래에 있어요'를 붙이지 않는다
