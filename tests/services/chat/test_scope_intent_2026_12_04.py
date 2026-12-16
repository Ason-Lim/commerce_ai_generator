"""대화창을 식품·레시피 추천에 맞추는 안내 (2026-12-04 사용자 결정)."""

import pytest

from app.services.chat import scope_intent as s

HOT = {"turns": [{"stage": "shopping_hot"}]}
AFTER_SHOP = {"turns": [{"stage": "shopping_hot"}, {"stage": "shopping"}]}


@pytest.mark.parametrize("text", ["더 보여줘", "나머지도 보여줘", "급상승 식품 전부 보여줘", "더 있어?"])
def test_more_after_hot_list_points_to_datalab(text):
    assert s.asks_more_hot(text, HOT)


def test_named_hot_more_after_other_turn():
    assert s.asks_more_hot("지금 뜨는 식품 더 보여줘", AFTER_SHOP)


@pytest.mark.parametrize("text, state", [
    ("더 보여줘", AFTER_SHOP),               # 상품 추천 뒤 — 상품 이어 묻기
    ("귤 더 보여줘", HOT),                   # 상품 이름이 있으면 그 상품 검색
    ("지금 뜨는 식품 더 보여줘", {}),         # 처음 묻는 것 — 목록을 보여 준다
])
def test_not_more_hot(text, state):
    assert not s.asks_more_hot(text, state)


@pytest.mark.parametrize("text", ["급상승은 어떻게 계산해?", "데이터 어디서 가져와?", "추천 알고리즘이 뭐야",
                                  "검색량 배수는 무슨 기준이야", "분석 방법 알려줘"])
def test_method_questions(text):
    assert s.asks_method(text)


@pytest.mark.parametrize("text", ["김치 어떻게 만들어", "사과 어떻게 골라", "검색량 많은 사과 추천해줘",
                                  "올리브유 어떤 기준으로 골랐어?", "요즘 뜨는 식품 뭐야", "사과 뭐야"])
def test_food_questions_are_answered(text):
    assert not s.asks_method(text)


@pytest.mark.parametrize("text, topic", [
    ("검색이 늘었다는 건 많이 팔린다는 뜻이야?", "sales"),
    ("67배인 게 5배인 것보다 인기 많아?", "times"),
    ("언제 기준이야?", "date"),
    ("오늘 자료야?", "date"),
    ("순위는 올랐는데 검색량은 줄 수도 있어?", "rank_volume"),
    ("목록에 없으면 인기 없는 거야?", "not_listed"),
    ("광고 상품이라 추천하는 거야?", "ad"),
    ("추천 순서가 인기순이야?", "order"),
    ("추천 알고리즘이 뭐야?", "algorithm"),
    ("데이터 어디서 가져와?", "source"),
    ("급상승은 어떻게 계산해?", "calc"),
])
def test_method_topics(text, topic):
    assert s.method_topic(text) == topic


@pytest.mark.parametrize("text", ["김치 어떻게 만들어", "사과 어떻게 골라", "검색량 많은 사과 추천해줘",
                                  "인기순으로 보여줘", "요즘 뜨는 식품 뭐야", "오늘 기준 최저가 사과"])
def test_food_requests_are_not_method_questions(text):
    assert s.method_topic(text) is None


def test_answers_use_data_date_and_never_promise_same_list():
    assert "12월 3일" in s.topic_answer("date", "2026-12-03")
    assert "아직 없어요" in s.topic_answer("date", None)
    assert "네이버 데이터랩" in s.topic_answer("source", "2026-12-03")
    assert "판매량" in s.topic_answer("sales")
    assert "여기까지" in s.HOT_END_TEXT and "datalab.naver.com" in s.HOT_END_TEXT and "같은 목록" not in s.HOT_END_TEXT


def test_calc_answer_does_not_explain_the_method():
    """2026-12-16 사용자 결정."""
    for topic in ("calc", "source", "times"):
        text = s.topic_answer(topic, "2026-12-15")
        assert not any(w in text for w in ("한 달 전", "블로그", "유튜브", "상대 지수")), topic
