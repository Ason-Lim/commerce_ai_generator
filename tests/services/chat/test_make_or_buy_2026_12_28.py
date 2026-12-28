"""'밀푀유나베, 직접 만들까 밀키트로 살까?' — 둘을 나란히 놓고 어느 쪽인지 묻는다 (2026-12-28)."""

import pytest

from app.services.chat import ask_first as af
from app.services.chat import make_or_buy as mb
from app.services.trends import card_plan as cp
from scripts import verify_trend_examples as vte
from tests.services.chat.test_ask_first_2026_12_28 import chips, says
from tests.services.chat.test_kit_people_2026_12_26 import NABE, item, lists, talk

ASK = "밀푀유나베, 직접 만들까 밀키트로 살까?"


@pytest.mark.parametrize(
    "text,name",
    [
        (ASK, "밀푀유나베"),
        ("된장찌개 직접 끓일까 사 먹을까?", "된장찌개"),
        ("오늘 저녁에 부대찌개 만들어 먹을지 밀키트 살지 고민이야", "부대찌개"),
        ("밀푀유나베 밀키트랑 직접 만드는 거랑 뭐가 나아?", "밀푀유나베"),
        ("떡볶이는 사는 게 나아 만드는 게 나아?", "떡볶이"),
        ("밀푀유나베 밀키트 추천해 줘", None),
        ("밀푀유나베 밀키트 말고 직접 만들래", None),
        ("밀푀유나베 만드는 법 알려줘", None),
        ("사는 것보다 만드는 게 나을까?", None),  # 이름이 없으면 앞에서 보던 음식으로 (carry_dish)
        ("삼겹살 직접 구워 먹을까 사 먹을까?", None),  # 재료는 레시피가 하나로 정해지지 않는다
        ("김치찌개랑 된장찌개 중에 뭐가 좋을까?", None),
    ],
)
def test_reads_only_make_or_buy_with_a_dish(text, name):
    assert mb.dish(text) == name


def test_both_sides_then_one_question(sqlite_db):
    r = talk(sqlite_db, NABE, ASK)[0]
    assert "**2인분 15,900원**부터" in says(r) and "직접 만들면" in says(r)
    assert chips(r)[0] == ["직접 만들래", "밀키트로 살래"] and af.asked(r["blocks"])
    assert len(lists(r)[0]["items"]) <= 3 and "사셔도 괜찮아요" not in says(r)
    assert r["blocks"][0]["data"].get("affiliate")


def test_buy_side_goes_to_people_packs_and_sides(sqlite_db):
    _, buy, four, sides = talk(sqlite_db, NABE, ASK, "밀키트로 살래", "4명이에요", "곁들임도 알려줘")
    assert "몇 분이 드시나요?" in says(buy) and chips(buy) == [af.PEOPLE]
    assert four["stage"] == "shopping" and lists(four) and [af.SIDES_CHIP] in chips(four)
    assert sides["stage"] == "ask_sides"


def test_people_right_after_the_first_answer(sqlite_db):
    assert talk(sqlite_db, NABE, ASK, "4명이에요")[1]["stage"] == "shopping"


def test_make_side_opens_that_dish(sqlite_db):
    assert "**밀푀유나베**" in says(talk(sqlite_db, NABE, ASK, "직접 만들래")[1])


def test_other_dish_price_is_not_quoted(sqlite_db):
    r = talk(sqlite_db, NABE, "된장찌개 직접 끓일까 사 먹을까?")[0]
    assert "찾지 못했어요" in says(r) and "15,900" not in says(r) and not lists(r)
    assert chips(r) == [["된장찌개 레시피 알려줘"]]


def test_price_question_does_not_claim_a_winner(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트랑 직접 만드는 거 중에 뭐가 더 저렴해?")[0]
    assert "아직 말씀드릴 수 없어요" in says(r)


def test_sauce_is_not_a_serving_price():
    assert mb.from_kits([item("떡볶이 소스 2인분", 1900, 1)]) is None


@pytest.mark.parametrize("kw,ok", [("밀푀유나베", True), ("떡볶이", True), ("전복", False), ("만두", False), ("총각김치", False), ("한우선물세트", False)])
def test_card_only_for_dishes_sold_as_kits(kw, ok):
    assert cp.fits(cp.BY_ID["f_make"], cp.kinds_of(kw)) is ok


def test_card_needs_the_answer_to_compare(sqlite_db):
    card = {"keyword": "밀푀유나베", "question": cp.fill(cp.BY_ID["f_make"].text, "밀푀유나베")}
    assert card["question"] == ASK
    asked, plain = talk(sqlite_db, NABE, ASK)[0], talk(sqlite_db, NABE, "밀푀유나베 밀키트 추천해 줘")[0]
    assert vte.answer_problems(card, asked) == []
    assert "답이 직접 만들기와 밀키트를 견주지 않음" in vte.answer_problems(card, plain)
