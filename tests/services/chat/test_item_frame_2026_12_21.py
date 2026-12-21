"""2026-12-21 시험 PDF '요즘 뜨는 화과자, 맛있게 먹는 법 알려줘' — '요즘 뜨는'이 대상(화과자)을 지우지 않게."""

from __future__ import annotations

import re

import pytest

from app.services.chat import hot, item_frame, trend_snack


@pytest.mark.parametrize(
    "text", ["요즘 뜨는 화과자, 맛있게 먹는 법 알려줘", "화과자 맛있게 먹는 법", "화과자 어떻게 먹어?"]
)
def test_read_eat_question_about_wagashi(text):
    assert item_frame.read(text)["item"] == "화과자"


@pytest.mark.parametrize(
    "text", ["화과자 추천해줘", "화과자 먹는 법이랑 살 만한 제품도", "쿠키 먹는 법", "화과자 가격 얼마야"]
)
def test_other_requests_are_left_alone(text):
    assert item_frame.read(text) is None


def test_answer_tells_how_to_eat_then_offers_gift_and_does_not_assert_trend():
    """2026-12-21 저녁: 구글 답과 견줘 — 먹는 법을 묻는데 선물로 돌리지 않는다. 시간 숫자·블로그 이름은 옮기지 않는다."""
    md, chips = item_frame.answer(item_frame.read("요즘 뜨는 화과자, 맛있게 먹는 법 알려줘"))
    for word in ("화과자", "찬 기운", "한입 크기", "녹차", "블랙커피", "포장 표시"):
        assert word in md, word
    assert not re.search(r"\d+\s*(?:분|시간)", md) and "블로그" not in md and "가장 맛있" not in md
    assert "확인하지 못해서" in md and chips[0] == "선물용 화과자 추천해 줘"
    assert "확인하지 못해서" not in item_frame.answer(item_frame.read("화과자 먹는 법"))[0]


@pytest.mark.parametrize("text", ["요즘 뜨는 화과자 추천해줘", "화과자가 요즘 뜨는 이유는?", "요즘 뜨는 양과자 알려줘"])
def test_concrete_item_is_not_the_snack_category(text):
    assert trend_snack.asked(text) is None
    assert hot.is_hot_request(text) is None or hot.is_hot_request(text)["category"] is None and "화과자" not in text


@pytest.mark.parametrize("text", ["요즘 뜨는 간식 추천해줘", "요즘 뜨는 과자 추천해줘"])
def test_real_category_still_goes_to_trend_snack(text):
    assert trend_snack.asked(text)


@pytest.mark.parametrize(
    "text", ["요즘 뜨는 간식 먹는 법", "요즘 뜨는 간식 보관 어떻게 해?", "요즘 뜨는 간식 왜 뜨는 거야"]
)
def test_question_kind_wins_over_trend_list(text):
    assert trend_snack.asked(text) is None


def talk(make_service, text):
    return make_service().handle(None, text)


def test_conversation_wagashi_eat_question(make_service):
    r = talk(make_service, "요즘 뜨는 화과자, 맛있게 먹는 법 알려줘")
    assert r["stage"] == "item_frame"
    assert [b["type"] for b in r["blocks"]] == ["text", "chips"]  # 상품 카드 없음


def test_conversation_wagashi_stays_on_wagashi(make_service):
    for text in ("요즘 뜨는 화과자 추천해줘", "선물용 화과자 추천해 줘"):
        r = talk(make_service, text)
        assert r["stage"] in ("shopping", "shopping_empty") or r["stage"].startswith("shopping")
        assert r["stage"] != "shopping_hot"
        assert any("화과자" in str((b.get("data") or {}).get("md") or "") for b in r["blocks"]), text
    assert talk(make_service, "화과자가 요즘 뜨는 이유는?")["stage"] == "twhy_why"
