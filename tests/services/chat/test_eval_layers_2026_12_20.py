"""2026-12-20 Gemini 평가 묶음에서 드러난 구조 문제 — 평가 문장이 아닌 다른 문장으로 시험한다 (평가 문장은 암기 금지).

- 찾는 말(추천·있나요)이 있으면 관문을 건너뛰어 부사·사람 말('남들'·'혹시')로 상품을 찾았다 → 닫힌 낱말 무리를 막는다.
- 식품 아닌 검색어로 쿠팡을 부른 뒤 결과를 버렸다 → 부르기 전에 멈춘다 (search.collect).
- AI 해석에 '조건 정리·아까와 비교·확인 안 된 부분' 일이 없었다 → meaning.ACTS 에 summary·diff·unsure.
- 찾는 말만 있고 식품 이름이 없으면 AI 에게 묻지 않았다 → 아는 식품 이름이 있을 때만 새 검색으로 보고 건너뛴다.
"""

from __future__ import annotations

import pytest

from app.services.chat import meaning, search_gate, turn_router
from app.services.commerce.search import SearchRequest, collect
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS


@pytest.mark.parametrize(
    "q", ["남들", "괜히", "혹시", "근데", "다들", "후보들", "기준", "이전", "지금 나온 애들", "보여준"]
)
def test_closed_words_are_not_food(q):
    assert search_gate.after(q)


@pytest.mark.parametrize(
    "q", ["사과", "약과", "슈톨렌", "두쫀쿠", "전", "김", "처음처럼", "다음날 빵", "막걸리", "꼭지 딴 딸기"]
)
def test_food_names_still_pass(q):
    assert not search_gate.after(q)


def test_collect_does_not_call_shop_for_meta_query():
    calls = []

    def shop(q, *a):
        calls.append(q)
        return {"items": []}

    got = collect(SearchRequest(text="혹시 그냥 추천해 줘"), shopping=shop, keyword_extractor=None)
    assert got.get("meta_only") and not calls and got["error"] is None and not got["picked"]


def test_new_acts_route_to_talk():
    for act in ("summary", "diff", "unsure"):
        assert act in meaning.ACTS
        assert turn_router.TS_ACTS[act] == ("talk", act)
        got, how = meaning.validate({"act": act, "confidence": "high"}, "아무 말")
        assert got == {"act": act} and how == act


def _world(sqlite_db, monkeypatch, reader=None):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    monkeypatch.setenv("CHAT_MEANING_AI", "1")
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    w.s.meaning_reader = reader
    return w


@pytest.mark.parametrize(
    "say,act,stage",
    [
        ("여태 고른 조건 한꺼번에 보여 줘", "summary", "trend_snack_summary"),
        ("직전 화면하고 견줘 보면 바뀐 게 뭐야", "diff", "trend_snack_diff"),
        ("여기서 아직 장담 못 하는 항목 있어?", "unsure", "trend_snack_unsure"),
    ],
)
def test_ai_reads_meta_questions(sqlite_db, monkeypatch, say, act, stage):
    """규칙이 못 읽은 말투도 AI 가 일을 고르면 같은 처리기로 간다 (검색 없음)."""
    seen = []

    def reader(payload):
        seen.append(payload)
        return {"act": act, "confidence": "high", "want": [], "avoid": []}

    w = _world(sqlite_db, monkeypatch, reader)
    w.ask("요즘 뜨는 간식 뭐 있어?")
    w.ask("배송비까지 만 원 안으로 찾아줘")
    r = w.ask(say)
    assert r["stage"] == stage and not r["queries"], (r["stage"], r["queries"], r["text"][:200])


def test_find_word_without_food_asks_ai(sqlite_db, monkeypatch):
    """'…추천 부탁해요'처럼 찾는 말만 있고 식품 이름이 없으면 AI 에게 묻는다 (예전엔 건너뛰고 첫 낱말로 검색)."""
    seen = []

    def reader(payload):
        seen.append(payload)
        return {"act": "taste_first", "confidence": "high", "want": [], "avoid": []}

    w = _world(sqlite_db, monkeypatch, reader)
    w.ask("요즘 뜨는 간식 뭐 있어?")
    r = w.ask("다들 고르는 거 따라가지 말고 제 기호대로 추천 부탁해요")
    assert seen and r["stage"] == "trend_snack_taste" and not r["queries"]


def test_find_word_with_food_is_new_search(sqlite_db, monkeypatch):
    """아는 식품 이름을 대며 찾으면 AI 에게 묻지 않고 새 검색이다."""
    seen = []
    w = _world(sqlite_db, monkeypatch, lambda p: seen.append(p) or {"act": "unclear", "confidence": "high"})
    w.ask("요즘 뜨는 간식 뭐 있어?")
    w.ask("사과 추천해 줘")
    assert not seen
