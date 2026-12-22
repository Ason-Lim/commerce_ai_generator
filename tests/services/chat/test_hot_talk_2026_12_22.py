"""급상승 목록 뒤에 이어지는 말 (hot_talk.py)."""

from __future__ import annotations

import pytest

from app.services.chat import hot_talk, ref_intent

ITEMS = [
    {"keyword": "팥죽", "times": 12.5},
    {"keyword": "소고기국밥", "times": 4},
    {"keyword": "비빔국수", "times": 3},
    {"keyword": "약과", "times": 9},
]


@pytest.mark.parametrize(
    ("said", "kind"),
    [
        ("셋이 먹을 거야", "facts"),
        ("소스만 있는 건 빼줘", "facts"),
        ("살지 말지 고르는 기준 알려줘", "criteria"),
        ("밥 종류 하나랑 면 종류 하나 비교해줘", "groups"),
        ("트렌드 근거랑 내 조건 근거를 구분해줘", "why"),
        ("목록만 남기고 오늘은 그만하자", "end"),
        ("처음 목록이랑 지금 추천이 뭐가 달라?", "diff"),
        ("유행 말고 꾸준히 먹는 혼자 먹을 한 끼 추천해줘", "steady"),
        ("정리해줘", "summary"),
    ],
)
def test_read(said, kind):
    assert hot_talk.read(said)["kind"] == kind


@pytest.mark.parametrize("said", ["딸기 추천해줘", "김치찌개 레시피", "고마워", "환불은 언제 돼?"])
def test_leaves_others(said):
    assert hot_talk.read(said) is None


def test_food_pick_only_with_conditions():
    assert hot_talk.read("팥죽 찾아줘", {}, ITEMS) is None
    assert hot_talk.read("팥죽 찾아줘", {"people": 2}, ITEMS)["name"] == "팥죽"


def test_missing_group_is_said():
    md, _c, _h = hot_talk.answer(
        {"kind": "groups", "facts": {}, "groups": ["밥류", "면류", "국물"]}, ITEMS, "2026-12-21", {}, None
    )
    assert "**밥류**: 소고기국밥" in md and "**면류**: 비빔국수" in md and "**국물**: 늘어난 목록에는 없음" in md


def test_fits_counts_people_and_unknown_shipping():
    cards = [{"title": "국밥 1인분", "price": 6000, "key": "a"}, {"title": "국밥 2인분", "price": 9000, "shipping_fee": 3000, "key": "b"},
             {"title": "국밥 소스 1kg", "price": 3000, "key": "c"}, {"title": "얼큰 국밥 1인분", "price": 2000, "key": "d"}]  # fmt: skip
    h = {"people": 2, "avoid": ["hot"]}
    got = hot_talk.fits("국밥", cards, h, 12000, True)
    assert [c["key"] for c in got] == ["a", "b"]
    md = hot_talk.shop_md(got, h, "12,000원 이하", "국밥")
    assert "배송비 미확인" in md and "맵기 미확인" in md and "× 2개" in md


def test_circled_number():
    assert ref_intent.parse("①번 살래") == {"n": 1, "buy": True}
    assert ref_intent.parse("② 자세히 보여줘")["n"] == 2


def test_summary_keeps_picked_item():
    h = {"people": 2, "food": "국밥", "steady": ["국밥 1인분"]}
    got = {"kind": "summary", "facts": {}}
    assert "아직 고르지 않으셨어요" in hot_talk.answer(got, ITEMS, "2026-12-21", h, None)[0]
    assert "국밥 1인분 (고르기만" in hot_talk.answer(got, ITEMS, "2026-12-21", dict(h, item="국밥 1인분"), None)[0]
