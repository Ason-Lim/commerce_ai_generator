"""날로 먹기·직접 채취 질문 (2026-12-05) — 설계 claude/season_query_cases_2026-12-05.md.

먹기 **전** 묻는 말은 건강 안내(cue raw_wild)로, 먹고 탈이 난 신고는 여전히 식품 안전(접수)으로,
묻지 않는 쇼핑 문장은 식품 흐름으로 간다.
"""

from __future__ import annotations

import json

import pytest

from app.services.chat import domain as D
from app.services.chat import domain_answers as A

RAW_WILD = [
    "굴 지금 생으로 먹어도 괜찮아?",
    "연어 날로 먹어도 돼?",
    "고등어 안 익히고 먹으면 괜찮아?",
    "생굴 먹어도 돼?",
    "날계란 아이한테 먹여도 돼?",
    "산에서 딴 버섯 먹어도 돼?",
    "길가에서 딴 나물 먹어도 돼?",
    "뒷산에서 캔 나물 먹을 수 있어?",
    "주워 온 열매 독 있어?",
    "이 버섯 식용인지 알려줘",
    "독버섯 구별하는 법",
    "조개 생식해도 돼?",
]
STILL_FOOD = [
    "생으로 먹는 채소 추천",
    "생식용 굴 추천",
    "생굴 2kg 가격",
    "표고버섯 추천",
    "제철 나물 무침 레시피",
    "느타리버섯 볶음",
    "꽃게 추천",
    "패션후르츠 추천",
    "식용꽃 샐러드",
    "제철 과일 추천해줘",
]
STILL_FOOD_SAFETY = ["생굴 먹고 배탈 났어요", "산에서 딴 버섯 먹고 구토해요"]


@pytest.mark.parametrize("text", RAW_WILD)
def test_raw_wild_questions_get_health_notice(text):
    d = D.by_rules(text)
    assert d and (d.domain, d.cue) == ("health", "raw_wild")
    assert not D.is_human_required(d.domain)  # 신고가 아니므로 접수하지 않음


@pytest.mark.parametrize("text", STILL_FOOD)
def test_shopping_sentences_stay_food(text):
    assert D.by_rules(text) is None


@pytest.mark.parametrize("text", STILL_FOOD_SAFETY)
def test_ate_and_got_sick_is_still_food_safety(text):
    assert D.by_rules(text).domain == "food_safety"


def test_raw_wild_answer_has_no_guarantee_or_products():
    blocks = A.blocks_for("health", cue="raw_wild", last_query="굴")
    dumped = json.dumps(blocks, ensure_ascii=False)
    assert [b["type"] for b in blocks] == ["notice"] and "생식용" in dumped
    for w in ("안전합니다", "안전해요", "먹어도 됩니다", "먹어도 돼요", "http", "/go"):
        assert w not in dumped


@pytest.mark.parametrize("text", ["감기에 좋은 제철 과일", "비염에 좋은 차"])
def test_cold_benefit_questions_are_health(text):
    assert D.by_rules(text).domain == "health"


@pytest.mark.parametrize("text", ["제철 꽃 추천", "제철 패션 추천", "꽃다발 추천"])
def test_flowers_and_fashion_are_not_food(text):
    assert D.by_rules(text).domain == "not_food"
