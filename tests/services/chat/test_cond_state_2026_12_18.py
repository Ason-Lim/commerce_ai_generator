"""2026-12-18 저녁: 상담 조건을 한 곳(cond_state)에서 — 말하는 순서가 달라도 같은 조건, 바뀐 것만 고친다."""

from __future__ import annotations

import itertools

import pytest

from app.services.chat import cond_state
from tests.services.chat.test_consult_2026_12_18 import SOUP, ONE  # noqa: F401 — 같은 가짜 상품
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World

SAYS = ("혼자 먹을 거야.", "너무 맵지 않은 걸로.", "만 원 안쪽으로.", "큰 묶음은 싫어.")


def _run(says):
    st: dict = {}
    for t in says:
        st = cond_state.remember(st, t)
    return st


@pytest.mark.parametrize("order", list(itertools.permutations(SAYS)))
def test_order_does_not_change_conditions(order):
    got = set(cond_state.lines(_run(order), with_food=False))
    assert got == set(cond_state.lines(_run(SAYS), with_food=False))
    assert any("1만원" in x for x in got) and any("혼자" in x for x in got) and any("맵지" in x for x in got)
    assert not any("맛보기" in x for x in got)


def test_only_changed_part_moves_and_words_are_kept():
    st = _run(SAYS)
    st = cond_state.remember(st, "예산만 2만 원으로 올릴게.")
    lines = cond_state.lines(st, with_food=False)
    assert any("2만원" in x for x in lines) and not any(
        "1만원 이하" == x.split(" ·")[0].replace("예산 ", "") for x in lines
    )
    assert any("혼자" in x for x in lines) and any("맵지" in x for x in lines)
    assert st["buy_conds"]["said"][-1] == "예산만 2만 원으로 올릴게."
    same = cond_state.remember(st, "고마워")
    assert same["buy_conds"]["said"] == st["buy_conds"]["said"]  # 조건이 안 바뀐 말은 남기지 않는다


def test_follow_excludes_and_buy_conds_join():
    st = _run(["너무 맵지 않은 걸로."])
    st["followup"] = {"conds": [{"kind": "exclude", "word": "견과"}]}
    assert cond_state.excludes(st) == ["견과", "매운 것"]
    lines = cond_state.lines(st, with_food=False)
    assert "'견과' 빼기" in lines and sum("맵" in x for x in lines) == 1


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "즉석국": SOUP, "즉석국 1인분": ONE})
    return World(sqlite_db)


def test_status_after_budget_keeps_everything(w):
    w.ask("너무 맵지 않은 즉석국 찾아줘. 혼자 먹을 거야.")
    w.ask("만 원 안쪽으로 다시 봐줘.")
    r = w.ask("지금 어떤 조건으로 보고 있어?")
    for part in ("즉석국", "매운", "혼자 먹을 양", "1만원 이하"):
        assert part in r["text"], part
