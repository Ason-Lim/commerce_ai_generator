"""2026-12-21 저녁 — 화과자 먹는 법 · '더 알려 줄 거 있나요' · 예산 바꾸고 다른 주제로 돌아가기 · 끼니 짜는 대화."""

from __future__ import annotations

import pytest

from app.services.chat import budget, item_frame, meal_talk, more_ask
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.state_scene_world import Talk


# ── 화과자: 품명 없이 이어 묻는 말 ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "topics"),
    [
        ("화과자 보관 어떻게 해?", ["store"]),
        ("화과자랑 어울리는 차 있어?", ["drink"]),
        ("냉동 화과자 해동은?", ["thaw"]),
        ("요즘 많이 보이는 화과자, 사는 곳 말고 맛있게 먹는 쪽으로 알려줘", ["eat"]),
    ],
)
def test_item_frame_reads_each_question(text, topics):
    assert item_frame.read(text)["topics"] == topics


def test_item_frame_follow_needs_the_item_before():
    prev = {"item": "화과자", "topics": ["eat", "drink"]}
    assert item_frame.follow("보관은 어떻게 해?", prev)["topics"] == ["store"]
    assert item_frame.follow("냉동으로 받았어", prev)["topics"] == ["thaw"]
    assert item_frame.follow("보관은 어떻게 해?", None) is None
    assert item_frame.follow("다른 상품 추천해 줘", prev) is None


def test_wagashi_conversation_continues(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("요즘 뜨는 화과자, 맛있게 먹는 법 알려줘")
    assert r["stage"] == "item_frame" and r["calls"] == []
    r = t.say("더 알려 줄 있나요")
    assert r["stage"] == "more_item" and "보관" in r["text"] and "'알려'" not in r["text"]
    r = t.say("냉동으로 받았어")
    assert r["stage"] == "item_frame" and "해동" in r["text"] and r["calls"] == []
    r = t.say("더 알려 줄 거 있어?")
    assert r["stage"] == "more_item" and "말씀드렸어요" in r["text"]


# ── '더 알려 줄 거 있나요' ────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    ["더 알려 줄 있나요", "더 알려 줄 거 있나요", "또 알려 줄 거 없어?", "그 밖에 알아야 할 거 있어?", "다른 팁 있어?", "더 설명해 줘"],
)
def test_more_ask_reads(text):
    assert more_ask.asked(text)


@pytest.mark.parametrize("text", ["더 싼 거 있어?", "다른 상품 있어?", "더 있어?", "딸기 더 알려줘", "다른 맛 있어?"])
def test_more_ask_leaves_other_asks(text):
    assert not more_ask.asked(text)


def test_more_without_context_does_not_quote_word_fragment(sqlite_db):
    r = Talk(sqlite_db).say("더 알려 줄 있나요")
    assert r["stage"] == "more_ask" and r["calls"] == [] and "'알려'" not in r["text"]


def test_more_after_list_and_recipe(sqlite_db):
    t = Talk(sqlite_db)
    t.say("홍화씨 오일 찾아줘")
    r = t.say("더 알려 줄 거 있나요")
    assert r["stage"] == "more_list" and r["calls"] == [] and "홍화씨 오일" in r["text"]
    t2 = Talk(sqlite_db)
    t2.say("스테이크 레시피 알려줘. 두 명.")
    assert t2.say("더 알려 줄 거 있나요")["stage"] == "more_dish"


# ── 예산을 바꾸고 다른 주제로 돌아가기 ───────────────────────────────────────────────────────────────────────────
def test_raise_snack_budget_then_back_to_steak(sqlite_db):
    t = Talk(sqlite_db)
    t.say("달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.")
    r = t.say("잠깐 스테이크 두 명 레시피. 이건 예산 아직 안 정했어.")
    assert r["text"].startswith("스테이크")
    r = t.say("간식 쪽 예산만 이천 원 올리고 다시 스테이크로 이어가.")
    assert r["stage"] == "dish_back" and r["calls"] == []
    assert "12,000원" in r["text"] and "스테이크" in r["text"] and "잠깐" not in r["text"]
    assert t.state["tsnack"]["conds"]["cap"] == 12000
    assert not (t.state.get("buy_conds") or {}).get("budget")      # 스테이크 예산은 그대로 미정
    r = t.say("지금 열린 주제들과 각각의 조건을 짧게 정리해줘")
    assert "12,000원" in r["text"] and "예산 미정" in r["text"]


def test_change_snack_budget_while_on_steak_then_stay(sqlite_db):
    t = Talk(sqlite_db)
    t.say("달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.")
    t.say("스테이크 레시피 알려줘. 두 명.")
    r = t.say("간식 예산은 만 2천 원으로 바꾸고 스테이크 얘기로 돌아가자")
    assert r["stage"] == "dish_back" and r["calls"] == []
    assert t.state["tsnack"]["conds"]["cap"] == 12000
    assert not (t.state.get("buy_conds") or {}).get("budget")


@pytest.mark.parametrize(
    ("text", "label"),
    [("만 2천 원으로", "1만 2천원 정도"), ("만2천원 이하", "1만 2천원 이하"), ("3만원짜리 말고 더 싼 거", "3만원 미만")],
)
def test_budget_words(text, label):
    assert budget.parse_budget(text)["label"] == label


def test_refused_amount_alone_is_not_a_budget():
    assert budget.parse_budget("3만원짜리 말고 다른 거") is None
    assert budget.parse_budget("10만 원짜리 묶음 말고 2만 5천 원 안쪽")["max"] == 25000


@pytest.mark.parametrize(
    ("text", "dish"),
    [("스테이크 두 명 레시피", "스테이크"), ("세 사람 먹을 김치찌개 레시피", "김치찌개"), ("김치찌개 레시피", "김치찌개")],
)
def test_people_words_are_not_dish_names(text, dish):
    assert RecipeChat._dish_from(text) == dish


# ── 끼니 짜는 대화 ─────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    ["오늘 저녁 뭐 해 먹지?", "내일 도시락 뭐 싸지", "계란이랑 두부 있는데 저녁 메뉴 짜줘", "퇴근하고 20분 안에 저녁 차려야 해"],
)
def test_meal_start(text):
    assert meal_talk.start(text)


@pytest.mark.parametrize(
    "text", ["김치찌개 레시피 알려줘", "저녁 반찬 상품 추천해줘", "제철 김장용생새우로 4인분 저녁 메뉴 만들려면 뭐 사야 해?"]
)
def test_meal_start_leaves_other_asks(text):
    assert not meal_talk.start(text)


def test_meal_facts_keep_have_and_cannot_apart():
    got = meal_talk.facts("계란이랑 두부 있는데 김치는 다 먹었어. 전자레인지는 점검 중이라 못 써")
    assert got["have"] == ["계란", "두부"] and got["lack"] == ["김치"] and got["no_tools"] == ["전자레인지"]
    assert meal_talk.facts("손님 한 명 더 온대", {"people": 3})["people"] == 4
    assert meal_talk.facts("손님 한 명 더 온대", {})["people_how"] == "unknown_base"
    assert meal_talk.facts("퇴근하고 20분 안에, 설거지는 적게")["minutes"] == 20


def test_meal_menu_respects_tools():
    rows = meal_talk.menu({"have": ["밥", "참치"], "no_tools": ["불"]})
    assert rows and all(not r["tools"] for r in rows) and rows[0]["dish"] == "참치마요덮밥"
    rows = meal_talk.menu({"have": ["계란"], "no_tools": ["전자레인지"]})
    assert all(r["tools"] != ["전자레인지"] for r in rows)


def test_meal_conversation_remembers_and_picks(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("오늘 저녁 뭐 해 먹지? 냉장고에 계란이랑 두부, 김치 있어")
    assert r["stage"] == "meal_menu" and r["calls"] == [] and "두부김치" in r["text"]
    r = t.say("전자레인지는 점검 중이라 못 써")
    assert r["stage"] == "meal_menu" and "전자레인지" in r["text"]
    r = t.say("세 명이 먹을 거야")
    assert r["stage"] == "meal_menu" and r["calls"] == [] and "3명" in r["text"]
    r = t.say("손님 한 명 더 온대")
    assert "4명" in r["text"] and t.state["meal"]["people"] == 4
    r = t.say("1번으로 할게")
    assert r["stage"].startswith("recipe") and "두부김치" in r["text"]
    assert t.state["meal"]["picked"] == "두부김치" and t.state["meal"]["people"] == 4


def test_meal_no_numbers_without_source(sqlite_db):
    r = Talk(sqlite_db).say("퇴근하고 20분 안에 저녁 차려야 해. 설거지는 적게")
    assert r["stage"] == "meal_menu" and r["calls"] == []
    assert "칼로리" not in r["text"] and "20분 안에 되는지는" in r["text"]
