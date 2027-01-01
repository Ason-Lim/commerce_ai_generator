"""12-30 사이트 대화 점검에서 찾은 것 — 아기와 꿀 · 이어지는 물음 · 바뀐 조건 · 장보기와 며칠치 식단."""

from __future__ import annotations

import pytest

from app.services.chat import among_shown, baby_food, follow_ask, help_say, meal_set, meal_talk, out_say, shop_list
from app.services.chat import first_read as fr
from app.services.chat.budget import parse_budget
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

TALK = {"topic": "미역국", "foods": [], "answer": "네, 바지락이나 황태를 넣어도 돼요.", "points": [], "steps": [], "tip": "", "next": [], "ask": {}}  # fmt: skip
GOODS = {
    "만두": [
        _cp("비비고 왕교자 1kg", 9900, 911),
        _cp("갈비만두 700g", 8900, 912),
        _cp("비건 야채 만두 400g", 7900, 913),
    ],
    "삼겹살": [_cp("양념 삼겹살 1kg", 19900, 922), _cp("한돈 냉장 삼겹살 600g", 18900, 923)],
    "즉석밥": [_cp("잡곡 즉석밥 210g 12개", 15900, 901), _cp("현미 즉석밥 210g 10개", 12900, 902)],
}


@pytest.fixture
def w(sqlite_db):
    w = World(sqlite_db)
    w.shop.table = dict(w.shop.table, **GOODS)
    w.s.talk_reader = lambda _p: TALK
    return w


def titles(r) -> list[str]:
    return [x["title"] for x in r["items"]]


# ── 1. 아기에게 먹여도 되는지 ─────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "ask", ["8개월 아기한테 꿀 줘도 돼?", "돌 안 된 아기 꿀물 먹여도 되나요", "7개월인데 이유식에 꿀 넣어도 괜찮아?"]
)
def test_honey_before_one_is_a_clear_no(w, ask):
    r = w.ask(ask)
    assert r["stage"] == baby_food.STAGE and not r["queries"]
    assert "돌" in r["text"] and "검사" not in r["text"]


def test_honey_after_one_is_not_forbidden():
    assert baby_food.md(baby_food.read("18개월 아기 꿀 먹여도 돼?")) != baby_food.md(
        baby_food.read("8개월 아기 꿀 먹여도 돼?")
    )


@pytest.mark.parametrize("text", ["꿀 추천해줘", "아기 과자 추천해줘", "허니버터칩 먹어도 돼?", "우유 식빵 추천해줘"])
def test_other_words_are_not_baby_questions(text):
    assert baby_food.read(text) is None


# ── 2. 이어지는 말 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_broken_fruit_goes_to_the_seller_not_to_search(w):
    r = w.ask("지난주에 산 귤이 반은 터져서 왔어요")
    assert "사진" in r["text"] and not r["queries"]
    r = w.ask("쿠팡에서 샀어요")
    assert not r["queries"] and not titles(r)


def test_looking_for_firm_fruit_is_not_a_complaint():
    assert help_say.broken("산 귤이 터져서 왔어요")
    assert not help_say.broken("잘 안 터지는 귤로 추천해 주세요")


def test_question_after_food_talk_stays_in_the_talk():
    s = {"turns": [{"text": "미역국 끓이는 법", "stage": "fr_explain"}]}
    assert follow_ask.in_talk("소고기 대신 뭐 넣어도 돼?", s)
    for other in ("소고기 추천해줘", "사진 보여줘", "만원 이하로", "임신했는데 먹어도 돼?"):
        assert follow_ask.in_talk(other, s) is None
    assert follow_ask.in_talk("소고기 대신 뭐 넣어도 돼?", {"turns": [{"text": "귤", "stage": "shopping"}]}) is None


# ── 3. 바뀐 조건 ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_dumplings_without_meat(w):
    r = w.ask("고기 안 들어간 만두 추천해줘")
    assert "비건 야채 만두 400g" in titles(r) and "갈비만두 700g" not in titles(r)


def test_seasoned_is_left_out_in_the_same_turn(w):
    w.ask("삼겹살 추천해줘")
    assert titles(w.ask("양념된 거 말고")) == ["한돈 냉장 삼겹살 600g"]


def test_ran_out_means_buy():
    assert fr._ran_out("김치", "아 맞다 김치 떨어졌네 포기김치 3키로도")
    assert not fr._ran_out("김치", "김치는 빼줘")


def test_not_in_is_only_for_ingredients():
    assert out_say.not_in("고기 안 들어간 걸로") == ["고기"]
    assert out_say.not_in("설탕 없는 과자") == [] and out_say.not_in("파 없는 것") == []


@pytest.mark.parametrize("text", ["2만원 넘는 건 빼고", "2만원 이상은 말고"])
def test_over_the_price_is_a_ceiling(text):
    b = parse_budget(text)
    assert b["max"] == 20000 and not b["min"]


def test_two_numbers_and_the_price_of_one(w):
    w.ask("즉석밥 추천해줘")
    r = w.ask("1번 2번 비교해줘")
    assert r["stage"] == among_shown.STAGE and "번을 권해요" in r["text"] and not r["queries"]
    assert "÷ 12개" in w.ask("한 개에 얼마꼴이야?")["text"]


# ── 4. 장보기와 식단 ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text,dishes",
    [
        ("주말에 월남쌈이랑 떡볶이 할 건데 장 볼 거 정리해줘", ["월남쌈", "떡볶이"]),
        ("김치찌개랑 계란말이 할 건데 살 것 좀 정리해줘", ["김치찌개", "계란말이"]),
        ("불고기랑 잡채 하려면 뭐뭐 사야 돼?", ["불고기", "잡채"]),
    ],
)
def test_shopping_words_make_a_list(text, dishes):
    assert shop_list.start(text)["dishes"] == dishes


@pytest.mark.parametrize(
    "text",
    [
        "라면이랑 김밥 살 거야",
        "엄마랑 마트 가는데 뭐 사야 해?",
        "부모님이랑 친구 선물 살 거 정리해줘",
        "캠핑 가는데 뭐 사야 돼?",
    ],
)
def test_these_are_not_lists(text):
    assert shop_list.start(text) is None


def test_list_is_edited_by_talk(w):
    assert w.ask("월남쌈이랑 떡볶이 장 볼 거 정리해줘")["stage"] == shop_list.STAGE
    assert "집에 있는" in w.ask("당근이랑 오이는 있어")["text"]
    assert "**떡볶이**를 뺐어요" in w.ask("떡볶이는 취소")["text"]
    assert "**5명**" in w.ask("한 명 더 온대")["text"]
    assert "**6명**" in w.ask("사람이 6명으로 늘었어")["text"]


@pytest.mark.parametrize(
    "text,n",
    [("5일치 식단 짜줘", 5), ("일주일 저녁 메뉴 짜줘", 7), ("사흘치 저녁 식단 짜줘", 3), ("평일 저녁 메뉴 정해줘", 5)],
)
def test_days_become_that_many_dishes(text, n):
    m = meal_talk.merge({}, meal_talk.facts(text))
    dishes = [r["dish"] for r in meal_set.slots(m)]
    assert len(dishes) == n == len(set(dishes)) == len(meal_set.slot_names(m))
    styles = [meal_set._style(d) for x in dishes for d in meal_talk.DISHES if d["dish"] == x]
    assert all(a != b for a, b in zip(styles, styles[1:], strict=False))


@pytest.mark.parametrize(
    "text",
    [
        "당뇨 있는데 3일치 식단 짜줘",
        "5만원으로 일주일 식단 짜줘",
        "이번 주말 저녁 메뉴 짜줘",
        "5일 저녁 메뉴 추천해줘",
        "일주일치 반찬 추천해줘",
    ],
)
def test_other_plans_keep_their_own_way(text):
    assert not meal_set.asks_days(text)


def test_day_plan_then_change_then_list(w):
    w.s.first_reader = lambda _t: pytest.fail("식단 이야기는 첫 문장 읽기로 보내지 않는다")
    r = w.ask("4인 가족 5일치 식단 짜줘")
    assert "다섯째 날" in r["text"] and "4명" in r["text"] and not r["queries"]
    r = w.ask("둘째 날은 생선으로 바꿔줘")
    assert "**둘째 날** 연어구이" in r["text"] and "**첫째 날** 계란볶음밥" in r["text"]
    assert "**셋째 날** 카레라이스" in w.ask("셋째 날은 카레로 바꿔줘")["text"]
    r = w.ask("매운 건 빼줘")
    assert "안 맵게" in r["text"] and "연어구이" in r["text"]
    r = w.ask(meal_set.PLAN_LIST)
    assert r["stage"] == shop_list.STAGE and "카레라이스" in r["text"] and not r["queries"]
