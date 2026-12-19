"""2026-12-19 사용자 결정 — '왜 떴어?'에 날짜·출처가 확인된 보도·방송만 한 줄로 (원인 단정 없이)."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import cat_talk, cause_say
from app.services.trend_posts import keyword_events
from tests.dialog_eval.world import World

TODAY = dt.date(2026, 12, 19)
CSV = """id,keywords,date,label,public_label,url,kind,note,added,where
paratha01,파라타|파라타생지,2026-12-01,레이디경향 보도 원문 메모,냉동 파라타로 호떡을 만드는 레시피가 SNS에 퍼져 있다는 보도가 나왔어요.,https://lady.khan.co.kr/x,press,우리만 보는 메모,2026-12-03,
yt01,파라타,2026-12-02,유튜브 메모,유튜브 채널에서 파라타 호떡 만드는 법을 소개했어요.,https://youtu.be/x,youtube,,2026-12-03,
old01,파라타,2026-05-01,옛 보도,파라타를 소개하는 오래된 보도 기사가 나왔어요 예전에.,https://old.example.com/x,press,,2026-05-02,
nolink,파라타,2026-12-05,링크 없는 방송 메모,방송에서 파라타를 소개했다고 들었는데 링크가 없어요.,,broadcast,,2026-12-05,지인
tv01,포춘쿠키,2026-12-10,방송 메모,예능 프로그램에서 신년 모임 간식으로 포춘쿠키를 소개했어요.,https://tv.example.com/ep,broadcast,,2026-12-11,
"""


@pytest.fixture
def ev(tmp_path, monkeypatch):
    p = tmp_path / "keyword_events.csv"
    p.write_text(CSV, encoding="utf-8")
    monkeypatch.setattr(keyword_events, "FILE", p)
    return p


def test_only_press_broadcast_with_link_recent(ev):
    got = cause_say.sources("파라타", TODAY)
    assert [r["kind"] for r in got] == ["press"]  # 유튜브·오래된 것·링크 없는 것은 빼다
    assert got[0]["label"].startswith("냉동 파라타로 호떡") and "메모" not in got[0]["label"]


def test_md_says_not_cause(ev):
    md = cause_say.md("파라타", cause_say.sources("파라타", TODAY))
    assert "12월 1일 보도" in md and "([출처](https://lady.khan.co.kr/x))" in md
    assert "이것 때문에 검색이 늘었다고 확인된 것은 아니에요" in md and "우리만 보는 메모" not in md


PART = {
    "rank_date": "2026-12-18",
    "tabs": [
        {
            "tag": "snack",
            "items": [
                {"keyword": "포춘쿠키", "rank": 40, "change_7d": 35, "change_kind": "compared", "state": "other"}
            ],
        }
    ],
}


def test_why_up_with_source(ev, monkeypatch):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    real = cause_say.sources
    monkeypatch.setattr(cause_say, "sources", lambda kw, today=None, path=None: real(kw, TODAY))
    md, _ = cat_talk.answer({"kind": "why_up", "kw": "포춘쿠키"})
    assert "40위" in md and "12월 10일 방송" in md and "짐작해서" not in md and "확인된 것은 아니에요" in md


def test_why_up_without_source(ev, monkeypatch):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    monkeypatch.setattr(keyword_events, "FILE", ev.parent / "none.csv")
    md, _ = cat_talk.answer({"kind": "why_up", "kw": "포춘쿠키"})
    assert "짐작해서 말하지 않을게요" in md and "출처" not in md


def test_why_without_name_uses_last_food(ev, monkeypatch, sqlite_db):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    w = World(sqlite_db)
    r = w.ask("왜 갑자기 뜬 거야?")
    assert r["stage"] == "cat_why_up" and "식품 이름을 말씀해 주시면" in r["text"]

