"""2027-01-01 사용자 결정 '몸 상태·주량도 기억' — 동의한 것만, 꺼 둔 채로 (habit.py)."""

import json
import uuid
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import text

from app.services.chat import body_talk as bt, habit as hb
from tests.dialog_eval.world import World

KEY = str(uuid.uuid4())
DAY = date(2027, 1, 1)


@pytest.fixture
def db(sqlite_db, monkeypatch):
    monkeypatch.setenv("HABIT_MEMORY", "on")
    monkeypatch.setattr(hb, "today", lambda: DAY)
    return sqlite_db


def agree(db, *kinds, **kw):
    return hb.change(db, KEY, "agree", kinds, **{"version": hb.VERSION, "adult": True, **kw})


def saved(db):
    with db.read() as c:
        return (
            c.execute("SELECT session_id, state_json FROM recipe_chat_session WHERE session_id LIKE 'habit:%'")
            .mappings()
            .all()
        )


def say(db, s, key=KEY):
    return World(db).s.handle(None, message=s, habit=key)


def words(res):
    return " ".join(str(b["data"].get("md") or "") for b in res["blocks"])


@pytest.mark.parametrize(
    ("said", "want"),
    [
        ("간단한 야식 추천해줘", {"끼니": ["야식"], "준비": ["간단히"]}),
        ("아침에 숙취 해소에 좋은 음식", {"끼니": ["아침"], "몸": ["숙취"]}),
        ("내 주량은 소주 한 병 반이야", {"주량": "소주 한 병 반"}),
        ("혈당이 낮아서 손이 떨려", {"몸": ["혈당"]}),
        ("내일 아침까지 도착하는 사과", {}),
        ("부모님이 당뇨신데 저녁 뭐 해 드리지", {}),
        ("남편 주량이 소주 두 병이야", {}),
        ("당뇨 간식 추천해줘", {"끼니": ["간식"]}),
        ("야식 말고 뭐 있어", {}),
        ("사과 추천해줘", {}),
    ],
)
def test_signals(said, want):
    assert {k: v for k, v in hb.signals(said).items() if v} == want


def test_off_by_default(sqlite_db, monkeypatch):
    monkeypatch.delenv("HABIT_MEMORY", raising=False)
    assert agree(sqlite_db, "meal", "body")["error"] == "off"
    r = say(sqlite_db, "속이 쓰리는데 추천 음식")
    assert not saved(sqlite_db) and "내 보관함" not in words(r)


def test_nothing_without_consent(db):
    r = say(db, "속이 쓰리는데 추천 음식")
    assert not saved(db) and "내 보관함에서 켤 수" in words(r)


@pytest.mark.parametrize("bad", [{"version": "예전"}, {"adult": False}])
def test_consent_must_be_real(db, bad):
    assert not agree(db, "body", **bad)["ok"]
    assert not agree(db)["ok"] and not saved(db)


def test_only_agreed_kind_is_kept(db):
    agree(db, "meal")
    say(db, "아침에 숙취 해소에 좋은 음식")
    assert [r["value"] for r in hb.change(db, KEY, "view")["rows"]] == ["아침"]
    agree(db, "body")  # 끼니 동의를 거두면 끼니는 지운다
    say(db, "아침에 숙취 해소에 좋은 음식")
    assert [r["value"] for r in hb.change(db, KEY, "view")["rows"]] == ["숙취"]


def test_no_sentence_time_or_key_is_kept(db):
    agree(db, "meal", "body")
    say(db, "어제 과음했더니 숙취가 심한데 아침 뭐 먹지")
    row = saved(db)[0]
    h = json.loads(row["state_json"])["habit"]
    assert KEY not in str(row) and "과음" not in str(row)
    assert sorted(h["days"]) == [["2027-01-01", "끼니", "아침"], ["2027-01-01", "몸", "숙취"]]


def test_chips_and_buttons_are_not_learned(db):
    agree(db, "meal", "body")
    World(db).s.handle(None, chip="변비에 좋은 음식", habit=KEY)
    assert not hb.change(db, KEY, "view")["rows"]


def test_recall_and_mine(db):
    agree(db, "meal", "body")
    say(db, "내 주량은 소주 반 병이야")
    say(db, "속이 쓰리는데 추천 음식")
    r = say(db, "나에 대해 뭐 기억해?")
    assert r["stage"] == bt.STAGE and "속쓰림" in words(r) and "소주 반 병" in words(r)
    r = say(db, "나한테 맞는 음식 추천해줘")
    assert "1월 1일에 말씀하신" in words(r) and "계란찜" in words(r)
    assert not any(b["type"] == "product_list" for b in r["blocks"])


def test_follow_up_does_not_ask_again(db):
    agree(db, "body")
    s = World(db).s
    first = s.handle(None, message="속이 쓰리는데 추천 음식", habit=KEY)
    r = s.handle(first["session_id"], message="다른 건 없어?", habit=KEY)
    assert "계란찜" in words(r) and "다시 알려 주셔야" not in words(r)


def test_other_browser_sees_nothing(db):
    agree(db, "body")
    say(db, "속이 쓰리는데 추천 음식")
    assert "속쓰림" not in words(say(db, "나에 대해 뭐 기억해?", key=str(uuid.uuid4())))


def test_often_needs_days_and_lift():
    h = {"days": [[(DAY - timedelta(days=i)).isoformat(), "끼니", "야식"] for i in range(8)]}
    assert hb.often(h, "끼니", DAY) == ["야식"]
    assert hb.often({"days": h["days"][:2]}, "끼니", DAY) == []
    assert hb.often({"days": h["days"][:6]}, "끼니", DAY) == []  # 한 주에만 몰린 것은 습관이라고 하지 않는다
    usual = {"저녁": 5, "점심": 4, "간식": 4, "아침": 3, "야식": 2, "브런치": 2}
    days = [[(DAY - timedelta(days=i * 4)).isoformat(), "끼니", v] for v, n in usual.items() for i in range(n)]
    assert hb.often({"days": days}, "끼니", DAY) == []
    assert hb.mine(h)[1] == ["야식 메뉴 추천해줘"] or "야식" in hb.mine(h)[1][0]


def test_yesterdays_hangover_is_not_used_today(db, monkeypatch):
    agree(db, "meal", "body")
    say(db, "숙취가 있는데 뭐 먹지")
    monkeypatch.setattr(hb, "today", lambda: DAY + timedelta(days=1))
    assert hb.recent_state(hb.load(db, KEY)) == []
    say(db, "변비에 좋은 음식")
    monkeypatch.setattr(hb, "today", lambda: DAY + timedelta(days=9))
    assert hb.recent_state(hb.load(db, KEY)) == ["변비"]


def test_said_skip_is_kept_but_what_if_is_not(db):
    agree(db, "meal", "body")
    say(db, "평일에는 아침을 잘 안 먹어")
    say(db, "숙취가 생기면 뭐 먹어?")
    assert [r["value"] for r in hb.change(db, KEY, "view")["rows"]] == ["아침 거름"]


def test_drop_clear_stop_forget(db):
    agree(db, "meal", "body")
    for s in ("변비에 좋은 음식", "속이 쓰리는데 추천 음식", "내 주량은 맥주 2캔이야"):
        say(db, s)
    assert [r["value"] for r in hb.change(db, KEY, "drop", axis="몸", value="변비")["rows"]] == ["속쓰림", "맥주 2캔"]
    assert [r["value"] for r in hb.change(db, KEY, "drop", axis="주량", value="맥주 2캔")["rows"]] == ["속쓰림"]
    assert hb.change(db, KEY, "clear")["rows"] == [] and saved(db)
    hb.change(db, KEY, "stop")
    assert not saved(db)
    agree(db, "body")
    assert World(db).s.forget(None, [], KEY)["ok"] and not saved(db)


def test_stop_works_even_when_turned_off(db, monkeypatch):
    agree(db, "body")
    monkeypatch.setenv("HABIT_MEMORY", "off")
    assert hb.change(db, KEY, "stop")["ok"] and not saved(db)


def test_old_consent_text_stops_learning(db, monkeypatch):
    agree(db, "body")
    monkeypatch.setattr(hb, "VERSION", "2027-02-01")
    say(db, "속이 쓰리는데 추천 음식")
    assert hb.change(db, KEY, "view")["kinds"] == [] and not hb.change(db, KEY, "view")["rows"]


def test_retention_drops_old_days(tmp_path):
    from app.services.privacy.retention import Retention

    from tests.services.privacy.conftest import sqlite_engine

    eng = sqlite_engine(f"sqlite:///{tmp_path / 'r.sqlite3'}")
    now = datetime(2027, 6, 1, 4, 20)
    h = {
        "days": [["2027-01-01", "몸", "숙취"], ["2027-05-20", "몸", "변비"]],
        "drink": {"said": "소주 한 병", "day": "2027-01-01"},
    }
    with eng.begin() as c:
        c.execute(
            text(
                "CREATE TABLE recipe_chat_session (session_id TEXT PRIMARY KEY, state_json TEXT, revision INTEGER, updated_at TIMESTAMP)"
            )
        )
        for sid, at in (("habit:a", "2027-05-20 00:00:00.000000"), ("habit:b", "2027-01-02 00:00:00.000000")):
            c.execute(
                text("INSERT INTO recipe_chat_session VALUES (:i,:s,1,:a)"),
                {"i": sid, "s": json.dumps({"version": 1, "habit": h}), "a": at},
            )
    with eng.begin() as c:
        job = Retention.__new__(Retention)
        job.now, job.dry_run, job._log = now, False, lambda *a: None
        job.delete_chat(c, {"recipe_chat_session"})
        job.prune_habits(c, {"recipe_chat_session"})
        rows = c.execute(text("SELECT session_id, state_json FROM recipe_chat_session")).all()
    assert [r[0] for r in rows] == ["habit:a"]
    left = json.loads(rows[0][1])["habit"]
    assert left["days"] == [["2027-05-20", "몸", "변비"]] and left["drink"] is None
