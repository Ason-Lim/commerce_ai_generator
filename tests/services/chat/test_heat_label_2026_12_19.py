"""2026-12-19 맵기 표기 읽기 — GHU(KS 5단계)·SHU·회사별 'N단계 맵기' (heat_label)."""

from __future__ import annotations

import pytest

from app.services.chat import attr_ask, detail_read, heat_label, shown_ask


@pytest.mark.parametrize(
    ("ghu", "name"),
    [
        (10, "1단계 순한맛"),
        (30, "2단계 덜매운맛"),
        (44.9, "2단계 덜매운맛"),
        (45, "3단계 보통매운맛"),
        (75, "4단계 매운맛"),
        (99, "4단계 매운맛"),
        (100, "5단계 매우매운맛"),
    ],
)
def test_ks_boundaries(ghu, name):
    assert heat_label.ks_level(ghu) == name


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("태양초 고추장 500g GHU 80", {"ghu": 80.0}),
        ("매운 고추장 45GHU", {"ghu": 45.0}),
        ("핫소스 2,000 SHU 150ml", {"shu": 2000.0}),
        ("엽기떡볶이 분말 소스 4단계 맵기 400g", {"stage": 4}),
        ("떡볶이 소스 맵기 3/5", {"stage": 3, "of": 5}),
        ("매운맛 2단계 라면", {"stage": 2}),
    ],
)
def test_read(text, want):
    assert heat_label.read(text) == want


@pytest.mark.parametrize("text", ["분유 1단계 800g", "정수기 3단계 필터", "형부떡볶이 기본맛", "매운맛 떡볶이 2팩"])
def test_not_heat(text):
    assert heat_label.read(text) is None


def test_say_marks_company_scale():
    assert heat_label.say(heat_label.read("고추장 GHU 80")) == "GHU 80 → KS 고추장 기준 **4단계 매운맛**"
    assert "이 회사 기준" in heat_label.say(heat_label.read("소스 4단계 맵기"))


def test_attr_answer_shows_seller_heat_and_no_cross():
    cards = [
        {"title": "엽떡 분말 소스 4단계 맵기 400g", "key": "a"},
        {"title": "마라 분말 소스 1단계 맵기 500g", "key": "b"},
        {"title": "분말 소스 오리지널 500g", "key": "c"},
    ]
    st = {"mode": "shopping", "seen": [{"query": "소스", "cards": cards}], "turns": [{"stage": "shopping"}]}
    md, _f, _c = attr_ask.attr_md(attr_ask.detect("분말 소스는 매워?", st), st)
    assert "맵기 4단계 (이 회사 기준)" in md and "맵기 1단계 (이 회사 기준)" in md
    assert "견주지 않았어요" in md and "③: 얼마나 매운지는 모르겠어요" in md


def test_shown_ask_trait_lists_heat():
    md = shown_ask.trait_md(
        "spicy", "떡볶이 소스", [{"title": "떡볶이 소스 매운맛 4단계 맵기"}, {"title": "고추장 GHU 30"}]
    )
    assert "맵기 4단계 (이 회사 기준)" in md and "2단계 덜매운맛" in md and "순위는 매기지 않았어요" in md


def test_detail_read_extracts_heat():
    got = dict(detail_read.extract("제품명 태양초 고추장\nGHU 100\n원재료명 고춧가루"))
    assert got["맵기 표시"] == "GHU 100 → KS 고추장 기준 5단계 매우매운맛"


def test_scale_answer_mentions_ghu():
    assert "GHU" in attr_ask.SCALE_MD and "의무" in attr_ask.SCALE_MD
