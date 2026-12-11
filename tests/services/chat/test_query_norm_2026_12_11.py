"""2026-12-11 사용자: '오렌지 셀러드 안주용'은 못 찾고 '안주용 오렌지 셀러드'는 답함 — 순서·오타가 달라도 같은 길로."""

from __future__ import annotations

import json

import pytest

from app.services.chat.query_norm import normalize as N


@pytest.mark.parametrize(
    "a,b",
    [
        ("오렌지 셀러드 안주용", "안주용 오렌지 샐러드"),
        ("안주용 오렌지 셀러드", "안주용 오렌지 샐러드"),
        ("셀러드 오렌지", "오렌지 샐러드"),
        ("샐러드 오렌지", "오렌지 샐러드"),
        ("해산물 셀러드 안주용", "안주용 해산물 샐러드"),
        ("샐러드 안주용 해산물", "안주용 해산물 샐러드"),
        ("오렌지 샐러드 안주용 추천해줘", "안주용 오렌지 샐러드 추천해줘"),
        ("오렌지 샐러드 술 안주 용", "술안주용 오렌지 샐러드"),
        ("무침 오이 레시피", "오이 무침 레시피"),
    ],
)
def test_same_meaning_same_shape(a, b):
    assert N(a) == b


@pytest.mark.parametrize(
    "t", ["샐러드 드레싱", "셀러리 추천", "사과 추천해 줘", "집에서 해물파전 만들려고 해. 부침가루 추천해 줘."]
)
def test_left_alone(t):
    assert N(t) == t


@pytest.mark.parametrize("q,core", [("치즈 안주용", "치즈"), ("안주용 치즈", "치즈"), ("육포 술안주용", "육포")])
def test_both_orders_search_the_same(make_service, shopping, q, core):
    """쓰임 말은 순서와 상관없이 검색어에서 빼고 따로 알린다 (조합 제안이 없는 상품)."""
    shopping.items = [
        {
            "product_name": f"{core} 1팩",
            "price": 6950,
            "product_url": "https://www.coupang.com/vp/products/1",
            "platform_name": "coupang",
        }
    ]
    r = make_service().handle(None, message=q)
    s = json.dumps(r["blocks"], ensure_ascii=False)
    assert [c[0] for c in shopping.calls] == [core]
    assert "찾으셨어요" in s and f"**{core}**" in s


def test_recipe_question_keeps_occasion(make_service, shopping):
    from app.services.chat.query_norm import split_occasion

    assert split_occasion("오렌지 셀러드 안주용 만드는 법") == ("안주용 오렌지 샐러드 만드는 법", None, False)
