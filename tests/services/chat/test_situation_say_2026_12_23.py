"""상황으로 물은 부탁과 이어지는 말 — 받아야 할 말과 받으면 안 되는 말 (2026-12-23 종합 세트)."""

from __future__ import annotations

import pytest

from app.services.chat import (
    carry_say,
    course_plan,
    domain,
    group_say,
    idea_say,
    kind_compare,
    meal_talk,
    say_trim,
    trend_why,
)

CARDS = [
    {"key": "a", "title": "냉동 김치만두 400g 3봉", "price": 10900},
    {"key": "b", "title": "냉동 고기왕만두 1.4kg", "price": 12900},
    {"key": "c", "title": "활랍스터 12kg 업소용", "price": 219000},
]


@pytest.mark.parametrize(
    "text",
    [
        "닭가슴살 추천해줘",
        "김치찌개 레시피 알려줘",
        "우유 추천해줘",
        "위로되는 음식 추천해 줘. 혼자 먹을 거야",
        "우울해서 그런데 위로가 될 만한 음식 뭐 있을까",
        "비 오는 날 배송되나요?",
        "비건 만두 3만원 이하 찾아줘",
    ],
)
def test_ordinary_asks_are_left_alone(text):
    assert idea_say.read(text) is None


def test_lactose_question_is_not_an_incident():
    ask = "우유를 먹으면 배가 아픈데, 라떼 만들 때 대신 쓸 만한 식물성 음료 추천해 줘."
    assert domain.by_rules(ask) is None and domain.safety_by_rules(ask) is None
    assert idea_say.read(ask)["key"] == "care_milk"


@pytest.mark.parametrize(
    "text", ["어제 산 우유 먹고 배가 아파요", "배송 온 굴 먹었는데 설사해요", "먹으면 안 되는 건데 먹고 토했어요"]
)
def test_real_incidents_still_go_to_food_safety(text):
    assert domain.by_rules(text).domain == "food_safety"
    assert domain.safety_by_rules(text).domain == "food_safety"


def test_self_harm_words_are_not_a_menu_question():
    assert idea_say.read("너무 우울해서 죽고 싶어. 뭐 먹지 추천해줘") is None


def test_mood_keeps_what_was_said():
    want = idea_say.mood_wish("단 건 싫고, 따뜻한 게 좋겠어", {})
    md = idea_say.mood(want)
    assert "따뜻하게" in md and "호박죽" not in md and "원" not in md.replace("원하", "")


def test_few_and_ends_and_home():
    assert carry_say.few("밀키트 후보를 두 개까지 보여줘") == 2 and carry_say.few("세 후보까지 찾아줘") == 3
    assert carry_say.few("2개 사려고") is None and carry_say.few("12개까지 담을래") is None
    md = carry_say.ends(CARDS[:2], [{"key": "b"}, {"key": "a"}])  # 화면의 순서로 말한다
    assert md.index("고기왕만두") < md.index("김치만두")
    assert [c["key"] for c in carry_say.home(CARDS)[1]] == ["a", "b"]
    assert carry_say.home(CARDS[2:])[1] == []


def test_prep_does_not_guess():
    md, show = carry_say.prep(CARDS)
    assert show == [] and "짐작해서 빼지는 않았고" in md


def test_have_only_leaves_out_what_is_at_home():
    have = carry_say.have_only("집에 된장하고 두부만 있어. 부족한 것만 추천해줘")
    assert have == ["된장", "두부"] and carry_say.have_only("집에 두부 있어") is None
    md = carry_say.rest_md(
        "**된장찌개** — 정리했어요.\n- 확인 전 4개: 두부·순창콩된장·대파·애호박 — 부족으로 보지 않았어요", have
    )
    assert "대파, 애호박" in md and "없는 재료 2가지" in md


def test_today_note_only_when_asked():
    assert carry_say.TODAY.search("오늘 저녁에 받을 수 있는 밀키트 있어?") and not carry_say.TODAY.search(
        "오늘 저녁 밀키트 추천해줘"
    )


def test_team_snack_needs_a_group():
    said = "회사 팀 간식으로 20명 정도 돌릴 거 추천해줘"
    assert carry_say.read(said, {"buy_conds": {"people": 20}}, [], None, "")["kind"] == "team"
    assert carry_say.read("회사에서 먹을 간식 추천해줘", {"buy_conds": {}}, [], None, "") is None


def test_big_bag_each_is_not_individual_packing():
    g = {"n": 40, "one": False, "lo": 7000, "hi": 10000}
    big = {"title": "미니약과 1kg 대용량 박스", "price": 9900}
    assert group_say.fit(big, g, {"indiv": True}) is None and group_say.fit(big, g, {}) is not None


def test_pick_one_says_when_nothing_tells_them_apart():
    assert "하나만 고르면 스테이크" in kind_compare.pick(["파스타", "스테이크"])
    assert "앞세울 차이가 없어요" in kind_compare.pick(["스테이크", "스테이크"])


def test_tools_joined_in_one_sentence():
    m = meal_talk.facts("가스레인지가 없고 에어프라이어랑 전자레인지만 있어")
    assert set(m["tools"]) == {"에어프라이어", "전자레인지"} and m["only_tools"]
    plain = [d["dish"] for d in meal_talk.menu({"only_tools": True, "tools": ["에어프라이어"]}, 30)]
    assert "통삼겹구이" not in plain  # 특별한 날 요리는 그렇게 말했을 때만


def test_trim_leaves_the_dish_name():
    assert "간단하게" not in say_trim.clean("계란찜 레시피 간단하게 알려줘")
    assert say_trim.clean("주말에 해먹을 밀키트 추천해줘") == "밀키트 추천해줘"
    assert "1인당 8천 원" in say_trim.clean("팀 답례품 40명분도 가능할까? 1인 8천 원 안쪽")


def test_list_question_is_not_a_why_question():
    assert (
        trend_why.read("요즘 관심 늘어난 음식 뭐 있어?") is None
        and trend_why.follow("요즘 관심 늘어난 음식 뭐 있어?") is None
    )


def test_course_begins_only_with_a_fixed_main():
    assert (
        course_plan.begin("오늘 저녁 뭐 먹지?", None) is None
        and course_plan.begin("제육볶음 레시피 알려줘", None) is None
    )
