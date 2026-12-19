"""2026-12-19 시험 PDF '매운 정도는 단위가 있어' — 보여 준 상품의 맛·식감 질문과 맵기 일반 질문 (attr_ask)."""

from __future__ import annotations

import pytest

from app.services.chat import attr_ask

CARDS = [
    {"title": "형부떡볶이 기본맛2 + 매운맛2 + 매콤로제맛2", "key": "a", "rank": 5},
    {"title": "형부떡볶이 기본맛", "key": "b", "rank": 6},
    {"title": "수제 고단백 슈톨렌 450g", "key": "c", "rank": 3},
]
STATE = {"mode": "shopping", "seen": [{"query": "간식", "cards": CARDS}], "turns": [{"stage": "shopping"}]}
FOCUS = dict(STATE, attr_focus={"name": "형부 떡볶이", "keys": ["a", "b"]}, turns=[{"stage": "attr_answer"}])


def test_named_spicy_answers_from_names_only():
    got = attr_ask.detect("형부 떡볶이는 매워?", STATE)
    assert got["kind"] == "attr" and got["attr"] == "spicy" and [n for n, _c in got["rows"]] == ["⑤", "⑥"]
    blocks, foc = attr_ask.answer(got, STATE)
    md = blocks[0]["text"] if "text" in blocks[0] else str(blocks[0])
    assert "모르겠어요" in md and "기본맛·매운맛·매콤로제맛" in md and "단정하지 않을게요" in md
    assert "순한맛이에요" not in md and foc["keys"] == ["a", "b"]


def test_compound_knowledge_question_answers_each_part():
    got = attr_ask.detect("매운 정도는 단위가 있어? 일반적인 떡볶이 맵기는 어느 정도야? 그것보다 매워?", FOCUS)
    assert got["kind"] == "know" and got["parts"][0] == "scale" and got["parts"][1] == ("base", "떡볶이")
    md = attr_ask.know_md(got)
    assert "스코빌" in md and "보통 떡볶이" in md and "형부 떡볶이가 보통 떡볶이보다" in md
    assert "안 맵다는 뜻은 아니에요" in md


def test_focus_follow_ups():
    assert attr_ask.detect("기본맛도 매워?", FOCUS)["flavor"] == "기본맛"
    has = attr_ask.detect("세트에 매운맛도 들어 있어?", FOCUS)
    md = attr_ask.has_md(has, FOCUS)
    assert "⑤" in md and "⑥ — 상품명에 **매운맛** 표기가 없어요" in md


def test_salty_unknown_and_sweet_mark():
    md, _f, _c = attr_ask.attr_md(attr_ask.detect("형부떡볶이 기본맛은 짜?", STATE), STATE)
    assert "짠 정도를 알 수 있는 표기가 없어" in md
    st = dict(STATE, seen=[{"query": "슈톨렌", "cards": [*CARDS, {"title": "저당 슈톨렌 300g", "key": "d"}]}])
    md, _f, _c = attr_ask.attr_md(attr_ask.detect("슈톨렌은 달아?", st), st)
    assert "**저당** 표기" in md


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("매운 떡볶이 추천해줘", STATE),  # 찾는 말 — 검색이 받는다
        ("청양고추는 매워?", STATE),  # 보여 준 상품에 없는 이름
        ("떡볶이는 매워?", {"mode": "shopping", "seen": [], "turns": []}),
        ("기본맛도 매워?", STATE),  # 앞 차례가 맛 질문이 아니면 대상이 없다 → 이름으로만
        ("세트에 매운맛도 들어 있어?", STATE),
    ],
)
def test_not_taken(text, state):
    got = attr_ask.detect(text, state)
    assert got is None or (got["kind"] == "attr" and got.get("rows"))


def test_whole_list_sweet_left_to_card_question():
    st = dict(
        STATE,
        seen=[
            {
                "query": "사과",
                "cards": [{"title": "부사 사과 3kg", "key": "x"}, {"title": "사과 5kg 당도 14brix", "key": "y"}],
            }
        ],
    )
    assert attr_ask.detect("사과는 달아?", st) is None


def test_josa():
    assert attr_ask.ga("형부떡볶이") == "형부떡볶이가" and attr_ask.ga("기본맛") == "기본맛이"
