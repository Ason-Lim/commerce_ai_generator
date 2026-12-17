"""유행을 묻는 말 구분 (로드맵 T-2·T-3, 2026-12-17) — 문장 210개 · AI 분류 · 상품 답 앞의 위치 한 줄. AI 는 부르지 않는다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from app.services.chat import trend_judge, trend_read
from app.services.trends import interest
from tests.services.chat.test_brief_2026_12_17 import Talk
from tests.services.chat.test_trend_judge_2026_12_17 import datalab

SAY = yaml.safe_load((Path(__file__).parents[2] / "dialog_eval" / "trend_sentences.yaml").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _clean():
    interest._CACHE.clear()
    yield
    interest._CACHE.clear()


def recorded(sent):
    return {"ask": SAY["ai"].get(json.loads(sent)["문장"], "other"), "confidence": "high"}


def judged(text):
    """규칙 → AI(기록한 값) — 순위 파일에는 모든 이름이 있다고 본다 (가장 넓게 받는 경우)."""
    got = trend_judge.detect(text, lambda _n: True)
    if got is None and (row := trend_read.worth(text)):
        got = trend_read.read(recorded, text, row)
    return got


def test_first_set_by_rules_alone():
    assert [t for t in SAY["judge"] if not trend_judge.detect(t, lambda _n: True)] == []
    assert len(SAY["judge"]) == 50 and len(SAY["other"]) == 100


def test_nothing_else_becomes_a_judgment():
    """상품·조리·보관·제철 질문이 판단 답으로 넘어가는 것은 0 이어야 한다."""
    assert [t for t in SAY["other"] + SAY["other2"] if judged(t)] == []


def test_unseen_wording_with_ai():
    missed = [t for t in SAY["judge2"] if not judged(t)]
    assert len(SAY["judge2"]) == 30 and len(missed) <= 1, missed


@pytest.mark.parametrize(
    "out",
    [
        None,
        {},
        {"ask": "now", "confidence": "low"},
        {"ask": "other", "confidence": "high"},
        {"ask": "buy", "confidence": "high"},
    ],
)
def test_unsure_answers_keep_the_old_path(out):
    row = trend_read.worth("두쫀쿠 이제 막차야?")
    assert row["name"] == "두쫀쿠" and trend_read.read(lambda _s: out, "두쫀쿠 이제 막차야?", row) is None


@pytest.mark.parametrize(
    "text",
    [
        "두쫀쿠",
        "두쫀쿠 추천해 줘",
        "두쫀쿠 만드는 법",
        "설향 딸기 이제 막차야?",
        "두쫀쿠 어디서 사?",
        "두쫀쿠 2만원 이하",
    ],
)
def test_ai_is_not_asked(text):
    assert trend_read.worth(text) is None


def test_switch_off(monkeypatch):
    monkeypatch.setenv("CHAT_FOLLOW_AI", "0")
    assert trend_read.worth("두쫀쿠 이제 막차야?") is None


def talk(db, post, reader=None):
    t = Talk(db)
    t.s.trend_interest, t.s.trend_reader = post, reader
    return t


def test_answer_through_ai_has_the_position_not_products(sqlite_db):
    sent = []
    t = talk(sqlite_db, datalab(tail=5.0), lambda s: sent.append(json.loads(s)) or recorded(s))
    m = t("버터떡 막차야?")
    assert t.r["stage"] == "trend_judge" and not t.calls and "약 5%" in m
    assert sent == [{"문장": "버터떡 막차야?", "식품": "버터떡"}]


def test_future_is_not_predicted(sqlite_db):
    m = talk(sqlite_db, datalab(tail=5.0))("두쫀쿠 유행 언제까지 갈까?")
    assert "예측은 하지 않아요" in m and "약 5%" in m


def test_ai_failure_still_answers(sqlite_db):
    def down(_s):
        raise TimeoutError

    t = talk(sqlite_db, datalab(), down)
    t("버터떡 막차야?")
    assert t.r["stage"] != "trend_judge" and t.r["blocks"]


def line(r):
    return [b for b in r["blocks"] if "검색 관심은" in str(b["data"])]


def test_position_line_before_products(sqlite_db):
    t = talk(sqlite_db, datalab(tail=5.0))
    t("약과 추천해 줘")
    got = line(t.r)
    assert got and t.calls and "유행이 지난 편" in str(got) and "까지, 판매량 아님" in str(got)


@pytest.mark.parametrize("text", ["딸기 추천해 줘", "구운란 추천해 줘"])
def test_no_line_for_ordinary_foods(sqlite_db, text):
    t = talk(sqlite_db, datalab(tail=5.0))
    t(text)
    assert line(t.r) == []


def test_no_line_without_data_or_right_after_the_judgment(sqlite_db):
    t = talk(sqlite_db, lambda _b: None)
    t("약과 추천해 줘")
    assert line(t.r) == []
    interest._CACHE.clear()
    t = talk(sqlite_db, datalab(tail=5.0))
    t("약과 아직도 유행이야?")
    t("약과 추천해 줘")
    assert line(t.r) == []


def test_season_foods_get_no_fad_line():
    row = trend_judge.food_in("호빵")
    base = {"pct": 0.4, "until": "2026-12-13"}
    assert trend_judge.line_md(row, base | {"stage": "season"}) is None
    assert trend_judge.line_md(row, base | {"stage": "steady"}) is None
