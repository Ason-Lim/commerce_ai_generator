"""2026-12-25 사용자: '복숭아사과 요즘 시세' 카드가 거절되고 '참송이버섯 구워 먹는 법' 답이 두 문장이던 것.

첫 문장 읽기(first_read)가 근거 있는 자료(공공 시세·고르는 법 저장본·식품 상담)로 답하는 물음을 가져가지 않는다."""

from __future__ import annotations

import json

import pytest

from app.services.chat import first_read as fr
from app.services.chat import food_knowledge, food_tips
from app.services.public_price import market
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

ROAST = "참송이버섯 구워 먹는 법이랑 어울리는 재료 알려줘"
COOK = {
    "prep": "젖은 천으로 겉만 닦고 밑동 끝을 잘라 도톰하게 썰어요",
    "heat": "중간 불로 달군 팬에 기름을 조금만 둘러요",
    "steps": ["겹치지 않게 올리고 건드리지 않아요", "바닥이 노릇해지면 뒤집어요", "소금을 뿌리고 불을 꺼요"],
    "done": "겉은 노릇하고 눌렀을 때 물기가 살짝 배어 나와요",
}


@pytest.mark.parametrize(
    "say",
    [
        "복숭아사과 요즘 시세 알려주고 상품도 추천해 줘",
        "단감 요즘 시세랑 같이 가격 보여줘",
        ROAST,
        "귤 처음 사 보는데 뭘 보고 골라야 해?",
        "레드향 사 오면 오래 두고 먹는 보관법 알려줘",
        "딸기 제철이 언제야? 지금 사도 맛있어?",
        "딸기 품종별 차이 알려주고 상품도 보여줘",
        "하스카프베리 처음 사 보는데 뭘 보고 골라야 해?",
    ],
)
def test_questions_with_a_source_are_left_alone(say):
    assert not fr.worth(say, {})


@pytest.mark.parametrize(
    "say",
    [
        "그 어묵은 국에 넣는 거랑 볶는 거랑 따로 있나",
        "남은 케이크 보관하는 법",
        "엄마가 준 김치 냉장고에 얼마나 둬도 돼?",
        "크리스마스 양갈비, 5만 원 안에서 추천해 줘",
    ],
)
def test_the_rest_is_still_read_by_ai(say):
    assert fr.worth(say, {})


@pytest.mark.parametrize("say", ["요즘 시세 알려줘", "이거 어떻게 보관해", "마지막 거는 어떻게 보관해?"])
def test_no_food_named_is_not_a_source_question(say):
    assert not fr.has_source(say, {})


@pytest.fixture(autouse=True)
def _ai_answers_only(monkeypatch):
    """여기는 AI 가 쓴 익히는 법을 보여 주는 길을 본다. 저장한 버섯 리포트로 답하는 길은 test_mushroom_talk 이 본다 (2026-12-26)."""
    monkeypatch.setattr("app.services.chat.mushroom_talk.cook_tips", lambda _food, _text: None)


def test_follow_up_question_is_still_read_by_ai():
    state = {"talk_read": {"kinds": ["귤"], "who": "이모"}}
    assert fr.worth("귤 고르는 법도 알려줘", state)


def test_cook_way_and_saved_key():
    assert food_tips.cook_way(ROAST) == "굽는 법" and food_tips.cook_way("고구마 쪄 먹는 법") == "찌는 법"
    assert food_tips.cook_way("구워 먹을 삼겹살 추천해 줘") is None and food_tips.cook_way("귤 맛있게 먹는 법") is None
    assert food_knowledge.topics(ROAST) == ["곁들임", "굽는 법"]
    assert (
        food_knowledge.key_of("고구마", "고구마 구워 먹는 법")[0]
        != food_knowledge.key_of("고구마", "고구마 쪄 먹는 법")[0]
    )


def test_time_in_the_answer_is_dropped():
    bad = dict(COOK, heat="센 불에서 3분 구워요", steps=[*COOK["steps"], "2~3분 더 구워요"])
    got = food_tips.validated({"cook": bad}, ROAST)["cook"]
    assert got["heat"] == "" and got["steps"] == [] and got["prep"] == COOK["prep"]
    assert "cook" not in food_tips.validated({"cook": COOK}, "참송이버섯 보관법")


def _svc(db, review=None):
    from app.services.chat.service import ChatService

    items = [
        {
            "product_name": f"국내산 참송이버섯 {n}",
            "price": p,
            "product_url": f"https://www.coupang.com/{p}",
            "is_coupang": True,
        }
        for n, p in (("500g", 12900), ("1kg", 21900))
    ]

    def reader(_text):
        raise AssertionError("첫 문장 읽기를 부르지 않는다")

    return ChatService(db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str), first_reader=reader, food_review=review,
                       food_tips=lambda t: {"food": "참송이버섯", "tips": [], "cook": COOK, "buy_with": ["버터", "마늘", "올리브오일"]})  # fmt: skip


def test_roast_answer_has_order_and_pairings_without_products(sqlite_db):
    out = _svc(sqlite_db).handle(None, message=ROAST)
    text = json.dumps(out, ensure_ascii=False)
    for part in (
        "**손질**",
        "**불 세기**",
        "1. 겹치지",
        "3. 소금을",
        "**다 익은 모습**",
        "**어울리는 재료** 버터, 마늘, 올리브오일",
        "버터 추천해줘",
    ):
        assert part in text, part
    # 2026-12-26 사용자: 익히는 법을 물은 말에 버섯 상품을 길게 붙이지 않는다 — 상품은 버튼으로
    assert "참송이버섯 상품 찾아줘" in text and not [b for b in out["blocks"] if b["type"] == "product_list"]


def test_step_refused_by_review_drops_the_whole_order(sqlite_db):
    def review(_context, lines):
        return [{"ok": not line.startswith("순서 2"), "note": "다르게 알고 있어요"} for line in lines]

    text = json.dumps(_svc(sqlite_db, review).handle(None, message=ROAST), ensure_ascii=False)
    assert "**순서**" not in text and "**불 세기**" in text


def test_tip_that_repeats_the_order_is_not_shown(sqlite_db):
    for tip in (
        "겉만 가볍게 닦고 밑동만 조금 잘라요",
        "겉만 살짝 닦고 밑동의 거친 부분만 다듬어요",
        "겉에 흙만 가볍게 털고 물세척은 짧게 해요",
    ):
        assert food_tips.said_in_cook(tip, COOK), tip
    assert not food_tips.said_in_cook("남은 버섯은 냉장고에 두세요", COOK)
    assert not food_tips.said_in_cook("씻지 말고 보관하세요", None)
    svc = _svc(sqlite_db)
    svc.food_tips = lambda t: {
        "food": "참송이버섯",
        "tips": ["밑동만 다듬어요", "남으면 냉장고에 두세요"],
        "cook": COOK,
    }
    text = json.dumps(svc.handle(None, message=ROAST), ensure_ascii=False)
    assert "남으면 냉장고에" in text and "밑동만 다듬어요" not in text


@pytest.mark.parametrize(
    ("query", "name", "noted"),
    [
        ("복숭아사과", "사과 후지 10개", True),
        ("사과", "사과 후지 10개", False),
        ("후지 사과", "사과 후지 10개", False),
        ("방울토마토", "방울토마토 1kg", False),
        ("고등어", "고등어 국산(염장) 1손", False),
    ],
)
def test_price_of_another_kind_is_said(query, name, noted):
    said = market.kind_note(query, {"rows": [{"name": name}]})
    assert bool(said) is noted
    if noted:
        assert "'사과 후지' 값" in said and "복숭아사과" in said
