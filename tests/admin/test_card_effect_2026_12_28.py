"""첫 화면 카드 효과 (2026-12-28) — 카드가 보인 수·누른 수·이어진 대화·상품 클릭. 누가 눌렀는지는 남기지 않는다."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.services import measure
from app.services.measure import cards

H = {"X-Access-Token": "test-token"}
TITLED = "요즘 많이 찾는 전복, 나한테 맞는 걸로 보여줘"
PLAIN = "만두 2만 원 안쪽으로 추천해 줘"
ROWS = [
    {"slot": "지금 오르는", "category": "지금 오르는", "keyword": "전복", "question": TITLED, "tpl": "r_use",
     "title": "요즘 뜨는 전복, 어떤 걸로 고를까?"},
    {"slot": "때·행사", "category": "선물 고르기", "keyword": "한우선물세트", "question": "한우선물세트 추천해 줘", "tpl": "e_gift"},
    {"slot": "알뜰·발견", "category": "알뜰 장보기", "keyword": "만두", "question": PLAIN, "tpl": "f_budget"},
]  # fmt: skip
GOODS = {"blocks": [{"type": "product_list", "data": {"items": [{"rank": 1}]}}]}
TALK = {"blocks": [{"type": "text", "data": {"md": "답"}}]}


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.setenv("MEASURE", "on")
    monkeypatch.setenv("MEASURE_DIR", str(tmp_path / "m"))
    monkeypatch.delenv("MEASURE_DB_URL", raising=False)
    monkeypatch.setenv("MEASURE_KEY", "k" * 32)
    monkeypatch.setenv("TREND_EXAMPLES_DIR", str(tmp_path / "ex"))
    (tmp_path / "ex").mkdir()
    (tmp_path / "ex" / "trend_examples_2026-12-28.json").write_text(json.dumps(ROWS, ensure_ascii=False), "utf-8")
    measure.reset_engine()
    cards.reset()
    yield measure.engine()
    measure.reset_engine()
    cards.reset()


def got(channel: str = "site") -> dict:
    today = measure.now().date()
    return cards.report(today, today, channel)


def steps(row: dict) -> tuple:
    return tuple(row[s] for s in cards.STEPS)


def test_counts_from_shown_to_product_click(eng):
    assert cards.shown([TITLED, PLAIN, PLAIN], "site") == 2
    cards.turn("s1", "site", GOODS, card_question=TITLED, fresh=True)
    cards.turn("s1", "site", GOODS)
    cards.turn("s1", "site", TALK)  # 여러 번 이어 가도 한 번 누른 데서 한 번
    cards.clicked("s1", "site")
    cards.clicked("s1", "site")
    r = got()
    first = r["cards"][0]
    assert first["text"] == "요즘 뜨는 전복, 어떤 걸로 고를까?" and first["question"] == TITLED
    assert steps(first) == (1, 1, 1, 1, 1)
    assert steps(r["total"]) == (2, 1, 1, 1, 1)
    assert (r["total"]["press_rate"], r["total"]["talk_rate"]) == (0.5, 1.0)
    assert {g["name"]: g["pressed"] for g in r["by_title"]} == {"짧은 제목": 1, "질문을 그대로": 0}


def test_only_our_own_card_text_is_counted(eng):
    assert cards.shown(["내 전화번호는 010-0000-0000", ""], "site") == 0
    cards.turn("s1", "site", GOODS, card_question="아무 문장", fresh=True)
    cards.turn("s1", "site", GOODS)
    assert got()["total"] is None


def test_typed_talk_is_not_tied_to_an_earlier_card(eng):
    cards.turn("s1", "site", TALK, card_question=TITLED, fresh=True)
    cards.turn("s1", "site", GOODS, fresh=True)  # 첫 화면에서 새로 적은 질문
    cards.clicked("s1", "site")
    cards.clicked("s2", "site")
    assert steps(got()["total"]) == (0, 1, 0, 0, 0)


def test_no_session_is_stored_and_channels_are_apart(eng):
    cards.turn("s_secret", "internal", GOODS, card_question=TITLED, fresh=True)
    assert got()["total"] is None and got("internal")["total"]["pressed"] == 1
    assert {c["name"] for c in inspect(eng).get_columns("measure_card")} == {
        "day", "channel", "question", "title", "step", "slot", "category", "keyword", "tpl", "n"}  # fmt: skip
    with eng.connect() as c:
        text = repr(c.execute(select(cards.t_card)).all())
    assert "s_secret" not in text and measure.sid_hash("s_secret") not in text


def test_old_talk_is_forgotten(eng, monkeypatch):
    cards.turn("s1", "site", TALK, card_question=TITLED, fresh=True)
    now = cards.time.monotonic()
    monkeypatch.setattr(cards.time, "monotonic", lambda: now + cards.TTL + 1)
    cards.clicked("s1", "site")
    cards.turn("s1", "site", GOODS)
    assert steps(got()["total"]) == (0, 1, 0, 0, 0)


def test_report_range(eng):
    today = measure.now().date()
    cards.shown([PLAIN], "site", at=measure.now() - timedelta(days=3))
    assert got()["total"] is None and got()["first_day"] == (today - timedelta(days=3)).isoformat()
    with pytest.raises(ValueError):
        cards.report(today, today - timedelta(days=1))


class _Service:
    def __init__(self):
        self.calls = []

    def handle(self, sid, **kw):
        self.calls.append(kw)
        return {"session_id": sid or "s_new", "stage": "shopping", **GOODS}

    def resolve_go(self, sid, rank):
        return "https://www.coupang.com/vp/products/1"

    def shown_item(self, sid, rank):
        return {"url": "https://www.coupang.com/vp/products/1", "rank": rank}


@pytest.fixture
def site(eng):
    from app.api import request_once
    from app.api.chat_routes import get_chat_service
    from app.main import app

    svc = _Service()
    app.dependency_overrides[get_chat_service] = lambda: svc
    request_once._done.clear()
    yield TestClient(app, follow_redirects=False), svc
    app.dependency_overrides.pop(get_chat_service, None)


def test_site_calls(site):
    c, svc = site
    assert c.post("/api/cards-seen", json={"questions": [TITLED]}).status_code == 204
    assert c.post("/api/cards-seen", json={"questions": ["가" * 201]}).status_code == 422
    press = {"message": TITLED, "fresh": True, "card": True, "message_id": "press-0001"}
    assert c.post("/api/chat", json=press).json()["session_id"] == "s_new"
    c.post("/api/chat", json=press)  # 다시 시도 — 한 번만
    assert "card" not in svc.calls[0]  # 답을 만드는 쪽에는 넘기지 않는다
    c.post("/api/chat", json={"session_id": "s_new", "message": "있어요", "record_only": True})
    assert steps(got()["total"]) == (1, 1, 1, 0, 0)
    c.post("/api/chat", json={"session_id": "s_new", "message": "가격 낮은 순으로"})
    assert c.get("/go/s_new/1").status_code == 307
    assert steps(got()["total"]) == (1, 1, 1, 1, 1)


def test_typing_the_same_words_is_not_a_press(site):
    c, _ = site
    c.post("/api/chat", json={"message": TITLED, "fresh": True})
    assert got()["total"] is None


def test_chat_still_answers_when_counting_fails(site, monkeypatch):
    c, _ = site
    monkeypatch.setattr(cards, "_add", lambda *a, **k: 1 / 0)
    assert c.post("/api/chat", json={"message": TITLED, "fresh": True, "card": True}).status_code == 200
    assert c.post("/api/cards-seen", json={"questions": [TITLED]}).status_code == 204


def test_admin_page(site):
    c, _ = site
    cards.shown([PLAIN], "site")
    today = measure.now().date().isoformat()
    url = f"/admin/api/measure/cards?start={today}&end={today}"
    assert c.get(url).status_code in (401, 403)
    assert c.get(url, headers=H).json()["cards"][0]["keyword"] == "만두"
    assert c.get(url + "&channel=x", headers=H).status_code == 422
    assert "첫 화면 카드" in c.get("/admin/measure", headers=H).text


def test_test_browser_is_not_a_customer_turn(site, monkeypatch):
    """/test-mode/on 브라우저의 대화도 차례 통계에서 빠진다 (사이트 확인 때 두 번이 손님 대화로 들어갔다)."""
    from app.services.chat import turn_metrics

    c, svc = site
    seen, real = [], svc.handle
    monkeypatch.setattr(svc, "handle", lambda *a, **k: (seen.append(turn_metrics.INTERNAL.get()), real(*a, **k))[1])
    c.post("/api/chat", json={"message": "귤 추천해 줘"})
    c.get("/test-mode/on")
    c.post("/api/chat", json={"message": "귤 추천해 줘"})
    assert seen == [False, True]
