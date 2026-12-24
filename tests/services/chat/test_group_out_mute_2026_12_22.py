"""단체 준비의 숫자(group_say)·빼 달라는 말(out_say)·'상품 검색은 끄고'(mute) — 시험 묶음에 없는 말로 확인 (2026-12-22)."""

from __future__ import annotations

import pytest

from app.services.chat import mute, out_say, talk_gate


@pytest.mark.parametrize(
    "text,want",
    [
        ("새우깡이랑 땅콩은 웬만하면 제외해 줘", ["새우깡", "땅콩"]),
        ("떡은 이번엔 빼고 골라줘", ["떡"]),
        ("캡슐이나 마사지용은 빼 줘", ["캡슐", "마사지용"]),
        ("배송비 빼고 만 원", []),
        ("재고 없으면 추천에서 빼", []),
        ("②번 빼 줘", []),
        ("빼빼로 추천해줘", []),
    ],
)
def test_words(text, want):
    assert out_say.words(text) == want


def test_words_are_kept_and_freed():
    c = out_say.remember("떡은 이번엔 빼고 골라줘", {})
    assert c["out"] == ["떡"]
    assert "out" not in out_say.remember("떡 제외는 풀어 줘", c)
    c = out_say.remember("5kg 업소용은 빼", {})
    assert c["out_g"] == 5000.0 and c["out"] == ["업소용"]


def test_only_the_asked_foods_are_stored_with_an_allergy():
    """2026-12-24 사용자 결정: 빼 달라고 한 식품은 그 대화 동안 뺀다 — 무슨 알레르기인지는 적지 않는다."""
    c = out_say.remember("견과류 알레르기 있어서 캐슈넛·호두 들어간 건 다 빼고 골라줘", {})
    assert c["out"] == ["캐슈넛", "호두"]


def test_shop_results_lose_what_was_excluded():
    items = [{"product_name": x} for x in ("고구마 업소용 10kg", "고구마 2kg", "고구마 말랭이 캡슐")]
    tok = out_say.NOW.set(None)
    try:
        out_say.begin("", {"out": ["캡슐"], "out_g": 5000.0})
        left = out_say.keep("고구마", {"items": items})["items"]
        assert [i["product_name"] for i in left] == ["고구마 2kg"]
        assert "캡슐·5kg 이상" in out_say.note()
        # 찾는 식품 자신은 빼지 않는다
        out_say.begin("유산균 캡슐 찾아줘", {"out": ["캡슐"]})
        assert len(out_say.keep("유산균 캡슐", {"items": items[2:]})["items"]) == 1
    finally:
        out_say.NOW.reset(tok)


@pytest.mark.parametrize(
    "text,off",
    [
        ("상품 검색은 끄고 순서만 알려줘", True),
        ("제품은 아직 안 봐", True),
        ("상품을 안 사도 쓸 수 있어?", False),
        ("이 상품은 별로야", False),
        ("상품 찾아줘", False),
    ],
)
def test_mute(text, off):
    assert mute.asked(text) is off


def test_mute_until_asked_again():
    from app.services.chat import shop_hold

    c = shop_hold.remember("제품은 아직 안 봐", {})
    assert c["mute"] and shop_hold.remember("왜 그런지 이유 알려줘", c)["mute"]
    assert "mute" not in shop_hold.remember("이제 부채살 찾아줘", c)


@pytest.mark.parametrize(
    "text,people,places,sets",
    [
        ("스물다섯 분께 드릴 답례품이야", 25, None, None),
        ("협력사 일흔 곳에 보낼 선물", None, 70, None),
        ("고객 선물 80세트 필요해", None, None, 80),
        ("1인당 5천원이야", None, None, None),
    ],
)
def test_counts(text, people, places, sets):
    c = talk_gate.remember(text, {})
    assert (c.get("people"), c.get("places"), c.get("sets")) == (people, places, sets)


def test_numbers_in_a_supposition_are_not_stored():
    c = talk_gate.remember("선물 받을 사람은 20명이고 1인당 1만원", {})
    after = talk_gate.remember("세트가 3만원, 배송 5천원이라고 가정하면?", c)
    assert after.get("budget") == c.get("budget") and after.get("people") == 20


def test_cure_is_not_promised():
    assert out_say.cure("이 즙이 당뇨에 특효라던데 효과 좋은 걸로 골라줘")
    assert not out_say.cure("관절염 있는 엄마 드실 간식 추천해줘")
    assert "확인해 드릴 수 없어요" in out_say.cure_md()
