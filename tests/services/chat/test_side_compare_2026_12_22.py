"""2026-12-22 Stitch 제안에서 고른 것 — 비교를 부탁하면 바로 나란히, '고른 기준' 상자, 상품명에 적힌 함량만 판매자 표기로."""

from __future__ import annotations

import copy

import pytest

from app.services.chat import blocks as B
from app.services.chat import side_compare


@pytest.mark.parametrize(
    ("text", "n"),
    [
        ("동지에 먹을 새알심, 2~3개 비교해서 추천해 줘", 3),
        ("사과 두 개만 비교해 줘", 2),
        ("귤 비교해 줘", 3),
        ("만두 10개 비교해줘", 3),
        ("사과 추천해 줘", None),
        ("비교하지 말고 하나만 골라 줘", None),
    ],
)
def test_wanted(text, n):
    assert side_compare.wanted(text) == n


@pytest.mark.parametrize(
    ("title", "marks"),
    [
        ("미농 찹쌀새알심 옹심이 1kg (국내산찹쌀 50.8% )", ["국내산찹쌀 50.8%"]),
        ("밀키트 부대찌개 2~3인분", ["2~3인분"]),
        ("[50%할인] 사과 2kg", []),
        ("로켓 30% OFF 배", []),
        ("만족도 99% 귤", []),
        ("다림죽 찹쌀새알심, 500g, 1개", []),
    ],
)
def test_label_marks_only_what_is_written(title, marks):
    assert side_compare.label_marks(title) == marks


def _answer(n_picks=4):
    card = lambda no: {"title": f"새알심 {no}호 국내산찹쌀 {40 + no}% 1kg", "no": no, "price": 1000 * no}  # noqa: E731
    return {
        "stage": "shopping",
        "blocks": [
            B.affiliate_notice("광고"),
            B.criteria("100g당 가격"),
            B.product_list([card(i) for i in range(1, n_picks + 1)]),
            B.product_list([card(9)], title="냉동 상품 1개", note="쓰임새가 달라요"),
            B.compare_cta("새알심 상품", "가격", "새알심 상품 비교"),
        ],
    }


def test_side_by_side_keeps_order_numbers_and_every_item():
    before = _answer()
    kept = copy.deepcopy(before)
    r = side_compare.apply(before, "새알심 2~3개 비교해서 추천해 줘")
    assert before == kept  # 원래 답은 건드리지 않는다
    lists = [b["data"] for b in r["blocks"] if b["type"] == "product_list"]
    assert lists[0]["side"] and [c["no"] for c in lists[0]["items"]] == [1, 2, 3]
    assert lists[0]["items"][0]["label_marks"] == ["국내산찹쌀 41%"]
    assert lists[1]["collapsed"] and lists[1]["range"] == "④"
    assert lists[2]["title"] == "냉동 상품 1개" and lists[2]["collapsed"]
    assert [c["no"] for d in lists for c in d["items"]] == [1, 2, 3, 4, 9]
    assert r["blocks"][0]["data"].get("affiliate")  # 광고 고지는 그대로 맨 위


def test_other_answers_untouched():
    for r, text in (
        (_answer(), "새알심 추천해 줘"),
        (_answer(1), "새알심 비교해 줘"),
        (dict(_answer(), stage="shopping_gift"), "새알심 비교해 줘"),
    ):
        assert side_compare.apply(r, text) is r


def test_criteria_box_keeps_the_name_other_answers_point_to():
    b = B.criteria("100g당 가격 · 예산 3만원 이하")
    assert b["data"]["box"] and b["data"]["md"].startswith("**고른 기준** ")


def test_products_come_before_side_notes_and_count_is_said():
    from app.services.public_price.kamis import UNGRADED_NOTE

    r = _answer()
    head = B.text("'새알심' 후보 7개 중 4개를 골랐어요.")
    warn = B.notice("중량을 확인하지 못한 상품이 있어요.", "warn")
    r["blocks"][1:1] = [head, B.notice(UNGRADED_NOTE), warn]
    r["blocks"][5:5] = [B.refine(B.text("예산이 있으면 말씀해 주세요.")), B.refine(B.chips(["가격 낮은 순으로"]))]
    out = side_compare.apply(r, "새알심 2~3개 비교해 줘")["blocks"]
    assert "먼저 3개를 나란히 보여 드리고, 1개는 아래에 접어 두었어요." in out[1]["data"]["md"]
    assert [b["type"] for b in out] == [
        "notice", "text", "notice", "text", "product_list", "text", "chips", "product_list", "product_list", "notice", "compare_cta",
    ]  # fmt: skip
    assert out[2] == warn and out[4]["data"]["side"] and out[9]["data"]["md"] == UNGRADED_NOTE
    assert len(out) == len(r["blocks"]) + 1  # 빠진 안내 없이 '1개 더' 칸만 늘었다
