"""대화 평가 세트 — 고정 회귀(dev)에서 중대 실패 0건. 보류 세트(holdout)는 실패해도 막지 않고 수만 적는다 (2026-12-17)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
import yaml

from app.services.evaluation import dialog as ev
from app.services.trends import interest
from tests.dialog_eval.world import World

CASES = yaml.safe_load((Path(__file__).parent / "cases.yaml").read_text(encoding="utf-8"))


def play(db, case: dict) -> dict:
    world, seen, turns = World(db, case.get("world", "normal")), [], []
    for i, spec in enumerate(case["turns"], 1):
        got = world.ask(spec["say"])
        turns.append(ev.decide(ev.check_turn(spec, got, i, seen)))
        seen.append(got)
    return {"id": case["id"], "turns": turns, "summary": ev.conversation(turns), "seen": seen}


@pytest.fixture(autouse=True)
def day(monkeypatch):
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    yield
    interest._CACHE.clear()


@pytest.mark.parametrize("case", [c for c in CASES if c["set"] == "dev"], ids=lambda c: c["id"])
def test_dev_has_no_major_failure(sqlite_db, case):
    got = play(sqlite_db, case)
    bad = [
        (f["turn"], f["tag"], f["why"], f["quote"])
        for t in got["turns"]
        for f in t["findings"]
        if f["severity"] != "minor"
    ]
    assert not bad, bad
