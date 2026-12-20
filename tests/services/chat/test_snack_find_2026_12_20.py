"""2026-12-20 사용자 시험 1-1: 새 대화에서 맛·식감만으로 간식 찾기 (snack_find) — 네 단계 장면은 dialog_eval/regression/b_*.yaml."""

from __future__ import annotations

import pytest

from app.services.chat import snack_find as sf
from app.services.chat import taste_pref
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

FIRST = "달달하고 쫀득한 간식 찾아줘. 너무 느끼한 건 싫어."


@pytest.fixture
def w(sqlite_db, monkeypatch):
    table = {
        "약과": [
            dict(_cp("쫀득 크림 약과 10입", 5000, 801), shipping_fee=0),
            dict(_cp("쫀득 찹쌀 약과 10입", 8800, 802), shipping_fee=0),
        ],
        "인절미": [],
        "젤리": [],
    }
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **table})
    world = World(sqlite_db)
    world.s.trend_snack_foods = lambda: {"foods": []}  # 트렌드 자료가 비어 있어도 맛으로 찾는다
    return world


def _conds(w):
    return w.s._load(w.sid)[0]["tsnack"]["conds"]


def test_greasy_is_not_a_dairy_ban(w):
    """'너무 느끼한 건 싫어' — 크림 표기 상품은 빼지 않고 뒤에 두고, 느끼하다고 단정하지 않는다."""
    w.ask(FIRST)
    r = w.ask("배송비까지 만 원 안으로.")
    assert [i["title"] for i in r["items"]] == ["쫀득 찹쌀 약과 10입", "쫀득 크림 약과 10입"]
    assert "크림 표기가 있어 뒤에" in r["text"] and "이름만으로 알 수 없어요" in r["text"]


def test_no_budget_answer_searches(w):
    w.ask(FIRST)
    r = w.ask("예산은 상관없어")
    assert r["stage"] == "trend_snack" and r["items"] and not _conds(w).get("cap")


def test_avoid_only_asks_taste(w):
    r = w.ask("느끼하지 않은 간식 찾아줘")
    assert r["stage"] == "trend_snack_open" and "어떤 맛이나 식감" in r["text"] and not r["queries"]
    assert _conds(w)["avoid"] == ["greasy"]


def test_new_request_replaces_old_conditions(w):
    """다른 상품을 본 뒤 새로 말한 취향에 예전 예산을 몰래 붙이지 않는다."""
    w.ask("약과 만 원 이하로 추천해 줘")
    w.ask(FIRST)
    assert not _conds(w).get("cap")


@pytest.mark.parametrize("said", [{"act": "taste", "want": ["chewy"], "avoid": [], "confidence": "high"}, None])
def test_ai_reads_unknown_taste_words(w, said):
    """규칙이 모르는 맛 표현만 AI 가 읽는다 — 장애면 예전 길, 맛을 읽은 첫 문장은 AI 없이 통과."""
    calls = []

    def reader(text):
        calls.append(text)
        if said is None:
            raise RuntimeError("down")
        return said

    w.s.meaning_reader = reader
    assert w.ask(FIRST)["stage"] == "trend_snack_open" and not calls
    w.sid = None
    r = w.ask("입에 착 감기는 간식 있어요?")
    assert calls and (r["stage"] == "trend_snack_open") == (said is not None)


@pytest.mark.parametrize(
    "text",
    [
        "달콤한 고구마 간식 추천해줘. 느끼한 건 싫어",
        "달달한 약과 간식 찾아줘",
        "쫀득한 오란다 간식 찾아줘",
        "부모님 선물로 달달한 간식 찾아줘",
        "아이가 먹을 달달한 간식 찾아줘",
        "달달한 간식 레시피 알려줘",
    ],
)
def test_named_food_or_other_aim_is_not_taken(text):
    assert sf.read(text) is None


@pytest.mark.parametrize(
    "text", ["느끼하지 않은 간식", "안 느끼한 간식", "덜 느끼한 거", "느끼한 건 별로야", "기름진 건 부담스러워"]
)
def test_greasy_avoid_words(text):
    assert taste_pref.read(text)["avoid"] == ["greasy"]


@pytest.mark.parametrize(
    "text",
    [
        "달달하고 쫀득한 간식 없을까? 기름진 건 부담스러워서",
        "느끼한 건 별로고 달달한 간식 먹고 싶어",
        "달달하고 쫀득한 거 찾아줘. 느끼한 건 싫어.",
        "쫀득한 간식 추천 부탁해요, 너무 느끼하면 싫어요",
    ],
)
def test_other_ways_to_say_it(w, text):
    r = w.ask(text)
    assert r["stage"] == "trend_snack_open" and _conds(w)["avoid"] == ["greasy"], (r["stage"], r["text"])


def test_budget_alone_does_not_ask_for_product_details(w):
    r = w.ask("배송비까지 만 원 안으로.")
    assert "배송비까지 10,000원 이하" in r["text"]
    assert "이름과 지금 표시된 가격" not in r["text"]
