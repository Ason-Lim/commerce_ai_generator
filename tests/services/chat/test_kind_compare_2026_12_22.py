"""종류끼리 비교(kind_compare.py)와 넓은 부탁·급상승 목록 뒤의 말(broad_follow.py)."""

from __future__ import annotations

import pytest

from app.services.chat import broad_ask, broad_follow, kind_compare, occasion


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("떡이랑 빵 중에 아침으로 뭐가 나을까", ["떡", "빵"]),
        ("파스타하고 스테이크 비교해줘", ["파스타", "스테이크"]),
        ("수프랑 죽 견줘 봐", ["수프", "죽"]),
        ("면류랑 밥류 중에 뭐가 더 나아?", ["면류", "밥류"]),
        ("모둠전이랑 단품 전 비교해줘", ["모둠전", "단품 전"]),
    ],
)
def test_reads_two_kinds(text, names):
    assert kind_compare.read(text)["names"] == names


@pytest.mark.parametrize(
    "text",
    [
        "스테이크 추천해줘",
        "파스타 만드는 법",
        "①번이랑 ②번 비교해줘",
        "두부 2개만 골라서 100g당 비교해줘",
        "떡볶이랑 어묵 비교해줘",
        "잼과 스프레드 차이가 뭐야",
        "죽 상품 비교해줘",
        "스테이크 소스랑 파스타 소스 비교해줘",
        "두부랑 계란으로 뭐가 좋을까",
        "계란이랑 두부 가격 비교해줘",
    ],
)
def test_leaves_other_asks(text):
    assert kind_compare.read(text) is None


def test_table_makes_no_number_or_health_claims():
    for k in kind_compare.KINDS:
        md, _c = kind_compare.answer({"names": [k, "두부" if k != "두부" else "계란"], "kind": "pair"}, "비교해줘")
        assert not any(w in md for w in ("건강", "효능", "칼로리", "일주일", "인기"))


def test_cost_is_left_blank_not_invented():
    md, _c = kind_compare.answer({"names": ["치킨", "스테이크"], "kind": "pair"}, "비용으로 비교", ["4명"])
    assert "비워 뒀어요" in md and "4명" in md and "원 " not in md


def test_like_does_not_give_protein_numbers():
    got = kind_compare.read("닭가슴살 같은 단백질 식품들 비교해줘")
    md, _c = kind_compare.answer(got, "단백질")
    assert "영양정보" in md and "g당" not in md


def _trad():
    return {"kind": "traditional", "names": ["약과", "유과", "강정", "양갱"]}


def test_texture_and_coating_are_taste_not_allergy():
    got = broad_follow.read("쫄깃한 게 좋아. 콩고물은 싫고", _trad())
    assert "인절미" not in got["names"] and "절편" in got["names"]
    assert "알레르기로 기록하지 않아요" in got["md"]


def test_sales_and_use_are_separate():
    got = broad_follow.read(
        "판매 자료로 고른 거랑 활용도로 고른 거 따로 보여줘", {"kind": "steady", "want": ["아침"], "names": ["계란"]}
    )
    assert "없어요" in got["md"].split("활용도")[0]


def test_owned_food_leaves_the_buy_list():
    b = {"kind": "stock", "names": ["계란", "두부"]}
    got = broad_follow.read("계란은 열 개 있어. 새로 사는 걸로 치지 마", b)
    assert got["names"] == ["두부"] and "계란" in got["b"]["have"]


def test_find_uses_narrowed_name_and_budget():
    got = broad_follow.read("배송비 포함 만 원까지로 찾아줘", {"kind": "traditional", "names": ["절편", "찹쌀떡"]})
    assert got["find"] == "절편" and "배송비 포함" in got["budget"] and "절편" in got["text"]


def test_named_food_is_left_to_search():
    assert broad_follow.read("한우 추천해줘", _trad()) is None


ITEMS = [
    {"keyword": "팥죽", "times": 12.5, "rank": 55, "ask": "팥죽 추천해줘"},
    {"keyword": "벨기에초콜릿", "times": 13.7, "rank": 49, "ask": "벨기에초콜릿 추천해줘"},
    {"keyword": "프로폴리스사탕", "times": 4.5, "rank": 431, "ask": "프로폴리스사탕 추천해줘"},
    {"keyword": "생크림", "times": 3.1, "rank": 40, "ask": "생크림 추천해줘"},
]


def test_hot_split_keeps_two_numbers_apart():
    md, _c, _h = broad_follow.hot_answer("split", ITEMS, "2026-12-21", {})
    up, big = md.split("**지금 많이 찾는 편인 것**")
    assert up.index("벨기에초콜릿") < up.index("팥죽") and big.index("생크림") < big.index("벨기에초콜릿")


def test_hot_meal_only_and_alternative_has_no_trend_claim():
    md, _c, h = broad_follow.hot_answer("meal", ITEMS, "2026-12-21", {})
    assert "팥죽" in md and "초콜릿" not in md and "사탕" not in md
    md, _c, _h = broad_follow.hot_answer("alt", ITEMS, "2026-12-21", h)
    assert "뜬다는 근거로 고른 것이 아니에요" in md
    md, _c, _h = broad_follow.hot_answer("compare", ITEMS, "2026-12-21", h)
    assert "부족해요" in md


def test_pantry_does_not_widen_dislike():
    got = occasion.follow("버터 없어. 식용유는 있어. 크림소스 싫다는 말은 아니야", {"kind": "meal"})
    assert got["got"] == {"lack": ["버터"], "pantry": ["식용유"], "ok": "크림소스"}


def test_keep_candidate_when_changing_side():
    got = occasion.follow("면 쪽으로 보되 볶음밥은 지우지 마", {"kind": "meal"})
    o = occasion.merge({"kind": "meal"}, got["got"])
    assert o["base"] == "면" and "볶음밥" in occasion.rows(o)
    assert broad_ask.read("면 쪽으로 보되") is None
