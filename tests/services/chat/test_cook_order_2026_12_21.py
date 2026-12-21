"""2026-12-21 밤 — 고른 메뉴의 조리 순서 (cook_order.py). 레시피에 적힌 단계만 묶고 시간을 지어내지 않는다."""

from __future__ import annotations

import re

import pytest

from app.services.chat import cook_order as co
from tests.services.chat.state_scene_world import Talk

RICE = {
    "title": "파 계란볶음밥",
    "summary": "파와 계란을 넣어 볶은 밥입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "밥", "amount": "400g"},
        {"name": "계란", "amount": "3개"},
        {"name": "대파", "amount": "60g"},
        {"name": "식용유", "amount": "2큰술"},
    ],
    "steps": [
        "대파는 칼로 송송 썰어 주세요. 밥은 덩어리를 풀어 주세요.",
        "볼에 계란을 깨 넣고 잘 풀어 주세요.",
        "프라이팬에 식용유를 두르고 중약불에서 대파를 1~2분 볶아 주세요.",
        "계란을 부어 완전히 익혀 주세요.",
        "밥을 넣고 주걱으로 펴서 3분 볶아 주세요.",
        "그릇에 담아 따뜻할 때 드세요.",
    ],
    "tools": ["프라이팬", "볼", "주걱", "칼"],
    "tips": [],
}
STEW = {
    "title": "돼지고기 김치찌개",
    "summary": "김치와 돼지고기로 끓인 찌개입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "돼지고기", "amount": "200g"},
        {"name": "김치", "amount": "300g"},
        {"name": "물", "amount": "700mL"},
        {"name": "식용유", "amount": "1큰술"},
    ],
    "steps": [
        "김치는 칼로 한입 크기로 썰어 주세요.",
        "냄비에 식용유를 두르고 돼지고기와 김치를 중불에서 5분 볶아 주세요.",
        "물을 붓고 뚜껑을 덮어 중약불에서 15분 끓여 주세요.",
        "불을 끄고 그릇에 덜어 드세요.",
    ],
    "tools": ["냄비", "뚜껑", "칼"],
    "tips": [],
}
A = {"title": RICE["title"], "steps": RICE["steps"], "scaled": False}
S = {"title": STEW["title"], "steps": STEW["steps"], "scaled": False}


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("조리 순서 좀 알려줘", "order"),
        ("뭐부터 하면 돼?", "order"),
        ("전날 해 둘 것이랑 당일 할 것 나눠줘", "ahead"),
        ("미리 해 둘 수 있는 거 있어?", "ahead"),
        ("화구가 하나뿐이야", "burner"),
        ("추천 순서는 어떻게 정해?", None),
        ("가격 낮은 순서로 보여줘", None),
        ("선물 뭐부터 살까?", None),
        ("두부 있어", None),
    ],
)
def test_asks(text, kind):
    assert co.asks(text) == kind


def test_picks_two_or_more():
    shown = ["두부김치", "김치찌개", "두부부침"]
    assert co.picks("김치찌개랑 두부부침 둘 다 할래", shown) == ["김치찌개", "두부부침"]
    assert co.picks("1번이랑 3번 할게", shown) == ["두부김치", "두부부침"]
    assert co.picks("셋 다 할래", shown) == shown
    assert co.picks("두부김치로 할게", shown) == []
    assert co.picks("김치찌개랑 두부부침 중에 뭐가 나아?", shown) == []
    assert co.picks("둘 다 별로야", shown) == [] and co.both_unclear("둘 다 할래", shown)


def test_parts_keep_the_recipe_order():
    assert co.parts(RICE["steps"]) == {"prep": [1, 2], "cook": [3, 4, 5], "end": [6]}
    assert co.wait_step(RICE["steps"]) is None and co.wait_step(STEW["steps"]) == 3


def test_plain_written_steps_are_read_as_heat():
    steps = ["반죽을 만든다.", "기름 두른 팬에 노릇하게 지진다."]
    assert co.parts(steps)["cook"] == [2]
    # 다시마 '끓인 국물'은 기다리는 단계가 아니다
    assert co.wait_step(["다시마 끓인 국물을 계란에 붓고 섞는다.", "팬에 부친다."]) is None


def test_doneness_check_is_not_the_waiting_step():
    steps = [*STEW["steps"][:3], "고기 속 온도를 확인해 주세요. 모자라면 몇 분 더 끓여 주세요.", STEW["steps"][3]]
    assert co.wait_step(steps) == 3


def test_together_puts_the_simmering_dish_first():
    md = co.together([A, S])
    assert md.index("김치찌개**를 먼저 불에") < md.index("파 계란볶음밥**을 하세요")
    assert "레시피에 적힌 시간 15분" in md and "화구를 두 개" in md
    one = co.together([A, S], one_burner=True)
    assert "화구 하나 기준" in one and "익는 동안" not in one and "다시 한 번 끓여" in one


def test_no_time_is_invented():
    said = set(re.findall(r"\d+(?:~\d+)?분", " ".join(RICE["steps"] + STEW["steps"])))
    for md in (co.single(A), co.single(S), co.together([A, S]), co.together([A, S], True), co.ahead([A, S])):
        assert set(re.findall(r"\d+(?:~\d+)?분", md)) <= said


def test_ahead_keeps_egg_and_rice_for_the_day():
    md = co.ahead([A])
    night, day = md.split("- 당일:")
    assert "대파" in night and "계란을" not in night and "밥은" not in night
    assert "계란을 깨" in day and "냉장 보관" in day


@pytest.fixture
def cook(sqlite_db):
    t = Talk(sqlite_db)
    t.s.recipe.ai_recipes.generator = lambda text: STEW if "찌개" in str(text) else RICE
    t.s.recipe.ai_recipes.identifier = lambda text: {
        "known": True,
        "what": "집밥",
        "core_ingredients": ["김치"] if "찌개" in str(text) else ["계란"],
        "method": "끓이기" if "찌개" in str(text) else "볶기",
    }
    return t


def test_one_dish_with_people_then_order(cook):
    cook.say("이따 저녁 셋이 뭐 만들어 먹지? 계란이랑 밥 있어")
    r = cook.say("계란볶음밥으로 할게")
    assert r["stage"] == "recipe_guide"
    card = next(b["data"] for b in r["blocks"] if b["type"] == "recipe_card")
    assert card["servings"] == "3인분" and card["servings_scaled"]
    r = cook.say("뭐부터 하면 돼?")
    assert r["stage"] == "cook_order" and "불 켜기 전에" in r["text"] and "원래 분량 기준" in r["text"]
    r = cook.say("전날 해 둘 것이랑 당일 할 것 나눠줘")
    assert r["stage"] == "cook_order_ahead" and r["calls"] == []


def test_two_dishes_together(cook):
    cook.say("이따 저녁 둘이 뭐 만들어 먹지? 계란이랑 밥, 김치 있어")
    r = cook.say("순서부터 짜줘")
    assert r["stage"] == "meal_order_pick"
    r = cook.say("김치찌개랑 계란볶음밥 둘 다 할래")
    assert r["stage"] == "cook_many" and "먼저 불에 올리세요" in r["text"]
    assert len([b for b in r["blocks"] if b["type"] == "recipe_card"]) == 2
    r = cook.say("화구가 하나뿐이야")
    assert r["stage"] == "cook_order" and "화구 하나 기준" in r["text"]
    r = cook.say("순서 다시 알려줘")
    assert "화구 하나 기준" in r["text"] and r["calls"] == []


def test_order_without_a_dish_is_left_alone(sqlite_db):
    assert not Talk(sqlite_db).say("순서 알려줘")["stage"].startswith("cook_")
