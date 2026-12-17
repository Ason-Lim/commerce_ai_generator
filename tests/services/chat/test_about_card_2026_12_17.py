"""카드의 [이 상품 질문] · 16brix 조건 · 뒤처진 시세 이력 (2026-12-17)."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import talk_more
from app.services.public_price import market
from tests.dialog_eval.world import World


def start(db):
    w = World(db)
    r = w.s.handle(None, message="구운란 추천해 줘")
    w.sid = r["session_id"]
    items = [i for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    return w, items


def ask(w, text, key):
    n = len(w.shop.calls)
    r = w.s.handle(w.sid, message=text, about=key)
    return (
        r,
        w.shop.calls[n:],
        " ".join(str(b["data"].get("md", "")) for b in r["blocks"] if isinstance(b.get("data"), dict)),
    )


@pytest.mark.parametrize("text", ["이거 사도 돼?", "양은 얼마나 돼?", "보관은 어떻게 해?", "할머니가 씹기 괜찮을까?"])
def test_question_goes_to_the_chosen_product(sqlite_db, text):
    w, items = start(sqlite_db)
    pick = items[-1]
    r, calls, md = ask(w, text, pick["key"])
    assert not calls and pick["title"] in md


def test_choice_survives_sorting(sqlite_db):
    w, items = start(sqlite_db)
    w.s.handle(w.sid, message="가격 낮은 순으로")
    _r, calls, md = ask(w, "이거 사도 돼?", items[-1]["key"])
    assert not calls and items[-1]["title"] in md


def test_new_request_is_not_held_by_the_choice(sqlite_db):
    w, items = start(sqlite_db)
    _r, calls, _md = ask(w, "약과 추천해 줘", items[0]["key"])
    assert any("약과" in str(c) for c in calls)


def test_unknown_key_is_not_guessed(sqlite_db):
    w, items = start(sqlite_db)
    r, calls, md = ask(w, "이거 사도 돼?", "nope")
    assert r["stage"] == "about_gone" and not calls and not any(i["title"] in md for i in items)


def test_choice_is_for_one_turn_only(sqlite_db):
    w, items = start(sqlite_db)
    ask(w, "이거 사도 돼?", items[-1]["key"])
    assert w.ask("1번 사도 돼?")["text"].count(items[0]["title"])


def test_brix_condition_is_not_dropped_silently():
    cards = [{"title": "산지직송 고당도 부사사과"}, {"title": "[최고17brix] 꿀사과 3kg"}, {"title": "사과 14brix"}]
    assert "1개예요" in talk_more.brix_md("16brix 사과를 추천해 주세요", cards)
    none = talk_more.brix_md("16브릭스 사과", cards[:1])
    assert "확인하지 못했어요" in none and "당도 조건 없이" in none
    assert talk_more.brix_md("사과 추천해 줘", cards) is None


@pytest.mark.parametrize(("last", "shown"), [("2026-11-25", False), ("2026-12-10", True)])
def test_old_history_does_not_speak_for_today(monkeypatch, last, shown):
    end, today = dt.date.fromisoformat(last), dt.date(2026, 12, 17)
    series = [[(end - dt.timedelta(days=i)).isoformat(), 10000 + i * 60] for i in range(400, -1, -1)]
    monkeypatch.setattr(
        market, "_base_summary", lambda *_a: {"rows": [{"name": "사과"}], "series": series, "basis": "사과"}
    )
    assert bool(market.summary("사과", today)["flow"]) is shown
