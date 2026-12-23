"""종류 고르기 · 완제품만 · 인원에 맞춘 밀키트 계산 (core_say.py, 2026-12-23)."""

from __future__ import annotations

import pytest

from app.services.chat import core_say
from app.services.chat.budget import parse_budget

A = {"title": "소고기 전골 밀키트 2인분", "price": 14900, "shipping_fee": 3000}
B = {"title": "버섯 전골 밀키트 4인분", "price": 28900, "free_shipping": True}
C = {"title": "전골 밀키트 1kg", "price": 19900}


def test_pick_only_right_after_a_list_of_kinds():
    assert core_say.pick("한과로 볼래", "broad_traditional") == "한과"
    assert core_say.pick("그중 유과로 볼게.", "broad_follow") == "유과"
    assert core_say.pick("설명은 됐고 이제 유과 상품만 보여줘.", "broad_diff") == "유과"
    assert core_say.pick("한과로 볼래", "shopping") is None
    assert core_say.pick("김치찌개로 할래", "broad_steady") is None  # 요리 이름은 재료 '김치'가 아니다


def test_tools_stay_when_asked_for():
    items = [{"product_name": "찹쌀 유과 300g"}, {"product_name": "유과 틀 제조 도구"}]
    assert core_say.eaten_only("유과", items) == items[:1]
    assert core_say.eaten_only("유과 틀", items) == items
    assert core_say.eaten_only("떡볶이", items) == items


@pytest.mark.parametrize(
    ("card", "need", "packs", "total"),
    [(A, 4, (2, 2), 32800), (B, 4, (1, 1), 28900), (C, 4, None, None), (A, 5, (3, 3), 47700),
     ({"title": "부대찌개 밀키트 2~3인분", "price": 12900, "free_shipping": True}, 4, (2, 2), 25800),
     ({"title": "샤브 밀키트 3~4인분", "price": 20000, "free_shipping": True}, 4, (1, 2), None),
     ({"title": "전골 밀키트 4인분", "price": 20000}, 4, (1, 1), None)],
)  # fmt: skip
def test_row_counts(card, need, packs, total):
    r = core_say.row(card, need)
    assert (r["packs"], r["total"]) == (packs, total)


def test_budget_and_unknowns():
    md = core_say.kit_md({"kind": "fast", "people": 4, "cap": 30000}, [A, B, C])
    assert "2,800원 넘어요" in md and "②번**" in md and "정할 수 없어요" in md
    assert "하나를 앞세우지 않았어요" in core_say.kit_md({"kind": "compare", "people": 4}, [C])


@pytest.mark.parametrize(
    "text",
    [
        "이 중에 뭐가 나아?",
        "4인분 밀키트 찾아줘",
        "4명이 먹을 다른 밀키트 추천해줘",
        "두 팩이면 4명이 먹기에 뭐가 나아?",
    ],
)
def test_not_a_people_compare(text):
    assert core_say.kit(text, "밀키트", "shopping", None) is None


def test_kit_only_for_kits():
    assert core_say.kit("이 중에 뭐가 나아? 4명이 먹을 거야", "약과", "shopping", None) is None
    assert core_say.kit("셋이 먹을 건데 뭐가 나아?", "밀키트", "shopping", None) == {"kind": "compare", "people": 3}


def test_not_over_is_a_hard_limit():
    for said in ("삼만 원은 넘기기 싫어", "3만원은 넘기지 마", "3만원 이하"):
        assert parse_budget(said)["max"] == 30000
    assert parse_budget("3만원 정도")["max"] == 33000


def test_hangwa_does_not_take_shopping():
    assert core_say.hangwa("한과랑 유과 비교해서 추천해줘", "") is None and core_say.hangwa("유과 찾아줘", "") is None
