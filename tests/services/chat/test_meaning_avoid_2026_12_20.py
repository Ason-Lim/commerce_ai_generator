"""규칙이 맛을 일부 읽어도 남은 '피할 것'은 AI 로 보충한다 (2026-12-20).

문장은 이 시험을 위해 따로 썼다 — 처음 보는 문장 묶음(heldout)에서 옮기지 않는다.
"""

from __future__ import annotations

import pytest

from app.services.chat import meaning, trend_snack
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS


def _ai(want=(), avoid=(), act="taste", confidence="high"):
    return {"act": act, "want": list(want), "avoid": list(avoid), "confidence": confidence}


def _talk(sqlite_db, monkeypatch, say, answer, before=()):
    """(저장된 조건, AI 를 부른 수, 답)"""
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    monkeypatch.setenv("CHAT_MEANING_AI", "1")
    calls = []

    def reader(payload):
        calls.append(payload)
        if isinstance(answer, Exception):
            raise answer
        return answer

    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    w.ask("요즘 뜨는 간식 뭐 있어?")
    for b in before:
        w.ask(b)
    w.s.meaning_reader = reader
    r = w.ask(say)
    return w.s._load(w.sid)[0]["tsnack"]["conds"], len(calls), r


def test_left_over_avoid_is_filled(sqlite_db, monkeypatch):
    conds, calls, r = _talk(
        sqlite_db, monkeypatch, "쫄깃한 식감이면 좋겠고 얼얼한 종류는 질색이에요", _ai(["chewy"], ["spicy"])
    )
    assert calls == 1 and r["stage"] == "trend_snack"
    assert conds["want"] == ["chewy"] and conds["avoid"] == ["spicy"]
    assert "매운 것" in r["text"]


def test_second_avoid_is_filled_when_rule_read_one(sqlite_db, monkeypatch):
    conds, calls, _ = _talk(
        sqlite_db, monkeypatch, "느끼한 건 싫고 혀가 얼얼한 종류도 질색이야", _ai([], ["greasy", "spicy"])
    )
    assert calls == 1 and set(conds["avoid"]) == {"greasy", "spicy"} and not conds.get("want")


@pytest.mark.parametrize("say", ["쫀득하고 고소한 게 좋아", "쫀득한 게 좋고 느끼한 건 싫어"])
def test_no_call_when_rule_read_everything(sqlite_db, monkeypatch, say):
    _, calls, r = _talk(sqlite_db, monkeypatch, say, _ai([], ["spicy"]))
    assert calls == 0 and r["stage"] == "trend_snack"


@pytest.mark.parametrize(
    "answer",
    [TimeoutError(), _ai([], ["spicy"], confidence="low"), _ai([], ["sour"]), _ai(act="unclear"), "깨진 답"],
)
def test_rule_result_stays_when_ai_is_no_help(sqlite_db, monkeypatch, answer):
    conds, calls, r = _talk(sqlite_db, monkeypatch, "쫀득한 걸로, 얼얼한 종류는 질색", answer)
    assert calls == 1 and r["stage"] == "trend_snack"
    assert conds["want"] == ["chewy"] and not conds.get("avoid")


def test_ai_fills_avoid_only_and_keeps_rule_values(sqlite_db, monkeypatch):
    """AI 가 더 고른 좋아하는 맛은 받지 않고, 규칙이 읽은 금액·앞서 말한 조건은 그대로 둔다."""
    conds, _, _ = _talk(
        sqlite_db,
        monkeypatch,
        "쫀득한 걸로 만 원 이하, 얼얼한 종류는 질색",
        _ai(["chewy", "savory"], ["spicy"]),
        before=["느끼한 건 싫어"],
    )
    assert conds["want"] == ["chewy"] and set(conds["avoid"]) == {"greasy", "spicy"} and conds["cap"] == 10000


def test_wrongly_liked_taste_is_dropped():
    """규칙은 '물렸어'를 몰라 '매운 거'를 좋아함으로 읽었다 — AI 가 피함으로만 읽으면 좋아함을 지운다."""
    text = "쫀득한 건 좋은데 매운 거는 물렸어"
    rule = trend_snack.follow(text)
    assert set(rule["taste"]["want"]) == {"chewy", "spicy"} and meaning.avoid_left(rule, text)
    out = meaning.add_avoid(rule, {"act": "taste", "want": ["chewy"], "avoid": ["spicy"]})
    assert out["taste"] == {"want": ["chewy"], "avoid": ["spicy"]}

    sweet = trend_snack.follow("고소한 건 좋은데 단 거는 물렸어")
    assert sweet["sweet"] is True
    out = meaning.add_avoid(sweet, {"act": "taste", "want": ["savory"], "avoid": ["too_sweet"]})
    assert out["taste"] == {"want": ["savory"], "avoid": ["too_sweet"]} and "sweet" not in out


def test_sentences_are_not_from_heldout():
    from pathlib import Path

    import yaml

    here = Path(__file__).read_text(encoding="utf-8")
    for f in (Path(__file__).resolve().parents[2] / "dialog_eval" / "heldout").glob("*.yaml"):
        for t in yaml.safe_load(f.read_text(encoding="utf-8"))["turns"]:
            assert t["say"] not in here
