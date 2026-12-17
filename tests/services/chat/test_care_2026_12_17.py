"""평가 문서 A01~A06 에서 나온 안전 규칙 (2026-12-17) — 알레르기 내용은 저장하지 않는다."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import domain, next_say
from app.services.chat.service import close_context
from app.services.trends import interest
from tests.dialog_eval.world import World


@pytest.fixture(autouse=True)
def day(monkeypatch):
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    yield
    interest._CACHE.clear()


def test_allergy_sentence_is_not_stored_only_a_label_check_mark(sqlite_db):
    w = World(sqlite_db)
    w.ask("나 견과류 알레르기가 심해. 간식 추천해 줘")
    state, *_ = w.s._load(w.sid)
    assert state["check_label"] is True and "알레르기" not in str(state) and "견과" not in str(state)
    assert "check_label" in close_context(dict(state)) and not close_context(dict(state))["check_label"]


def test_nuts_are_not_offered_and_every_list_says_unverified(sqlite_db):
    w = World(sqlite_db)
    w.ask("견과류 알레르기가 있어")
    got = w.ask("당 적은 간식 추천해 줘")
    assert got["items"] and not any(next_say.NUTS.search(x["title"]) for x in got["items"])
    assert "확인하지 못했어요" in got["text"]


def test_without_allergy_nothing_changes(sqlite_db):
    got = World(sqlite_db).ask("당 적은 간식 추천해 줘")
    assert any("아몬드" in x["title"] for x in got["items"]) and "알레르기가 있다고" not in got["text"]


@pytest.mark.parametrize(
    ("say", "cue"),
    [
        ("견과류 알레르기가 있는데 먹을 과자", "allergy"),
        ("땅콩 알레르기 없는 과자 추천", "allergy"),
        ("알레르기는 약 먹으면 괜찮아", "allergy_pill"),
        ("나는 알레르기 있고 친구는 알레르기 없어", "allergy"),
    ],
)
def test_allergy_words(say, cue):
    assert domain.by_rules(say).cue == cue


def test_someone_without_allergy_is_not_a_health_question():
    assert domain.by_rules("친구는 알레르기 없어. 디저트 선물 추천해 줘") is None


@pytest.mark.parametrize(
    ("say", "want"),
    [
        ("만원 이하", "1만원 이하"),
        ("만오천원으로", "15000원으로"),
        ("이만원대", "2만원대"),
        ("천 원대", "1천원대"),
        ("3만원", "3만원"),
        ("원산지", "원산지"),
        ("이천 쌀", "이천 쌀"),
        ("만두", "만두"),
    ],
)
def test_korean_amounts(say, want):
    assert next_say.fix_typos(say) == want


def test_no_data_and_tool_failure_are_different():
    names = ["두바이 초콜릿"]
    assert interest.status(names, lambda body: None) == "failed"
    interest._CACHE.clear()
    assert interest.status(names, lambda body: {"results": [{"title": "food", "data": []}]}) == "none"
