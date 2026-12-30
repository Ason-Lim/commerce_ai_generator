"""쿠팡 상세 대신 웹 검색으로 원재료 찾기 (2026-12-30 사용자 요청) — 기본은 꺼짐, 출처가 확인된 같은 제품만."""

from __future__ import annotations

import json

import pytest

from app.services import public_usage
from app.services.chat import among_shown as am
from app.services.chat import next_say
from app.services.commerce import ingredient_search as web

TITLE = "면사랑 조랭이떡 1kg, 2개"
PAGE = "https://www.noodlelovers.com/product/1"


def reply(sources=(PAGE,), **over):
    got = {
        "same_product": True,
        "product": "조랭이떡",
        "maker": "(주)면사랑",
        "ingredients": "쌀 90%(국산), 찹쌀 5%, 정제소금",
    }
    body = {
        "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": u} for u in sources]}},
            {"type": "message", "content": [{"text": json.dumps({**got, "url": PAGE, **over}), "annotations": []}]},
        ],
        "usage": {"input_tokens": 9000, "output_tokens": 100},
    }

    class R:
        def raise_for_status(self): ...

        def json(self):
            return body

    calls = []

    def post(url, **kw):
        calls.append(kw)
        return R()

    post.calls = calls
    return post


@pytest.fixture
def switched_on(monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH", "on")
    monkeypatch.setenv("OPENAI_API_KEY", "test")


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("INGREDIENT_SEARCH", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    post = reply()
    assert web.look(TITLE, post=post) is None and not post.calls and web.look_many([TITLE]) == [None]


def test_found_with_source_and_only_the_name_is_sent(switched_on):
    post = reply(sources=(PAGE + "?utm_source=openai",))
    got = web.look(TITLE, post=post)
    sent = post.calls[0]["json"]
    assert got["host"] == "noodlelovers.com" and "찹쌀 5%" in got["raw"]
    assert sent["input"] == "면사랑 조랭이떡" and sent["store"] is False
    assert "coupang.com" in sent["tools"][0]["filters"]["blocked_domains"]


@pytest.mark.parametrize(
    "over",
    [
        {"same_product": False},
        {"maker": "칠갑농산"},  # 다른 회사
        {"product": "떡국떡"},  # 다른 종류
        {"ingredients": ""},
        {"url": "https://www.noodlelovers.com/product/2"},  # 검색이 보지 않은 주소
        {"url": "https://www.coupang.com/vp/products/1"},
        {"url": "http://www.noodlelovers.com/product/1"},
    ],
)
def test_dropped_when_not_sure(switched_on, over):
    sources = (PAGE, "https://www.coupang.com/vp/products/1", "http://www.noodlelovers.com/product/1")
    assert web.look(TITLE, post=reply(sources=sources, **over)) is None


@pytest.mark.parametrize(
    "title,sent,over",
    [
        ("[로켓프레시] 면사랑 조랭이떡", "면사랑 조랭이떡", {}),
        (
            "창억떡 부드럽고 쫄깃한 호박인절미 1kg",
            "창억떡 부드럽고 쫄깃한 호박인절미",
            {"product": "호박인절미 / 1BOX", "maker": "(주)창억"},
        ),
    ],
)
def test_names_seen_on_the_real_site(switched_on, title, sent, over):
    """12-30 실제로 재어 보니 버려지던 이름."""
    post = reply(**over)
    assert web.look(title, post=post) and post.calls[0]["json"]["input"] == sent


def test_frozen_is_not_the_room_temperature_one(switched_on):
    post = reply(product="호박인절미 (상온제품)", maker="(주)창억")
    assert web.look("창억떡 호박인절미 (냉동)", post=post) is None and "냉동" in post.calls[0]["json"]["input"]


def test_daily_cap(switched_on, monkeypatch):
    monkeypatch.setenv("INGREDIENT_SEARCH_DAILY", "2")
    post = reply()
    assert [bool(web.look(TITLE, post=post)) for _ in range(3)] == [True, True, False]
    assert len(post.calls) == 2 and public_usage.over_limit(web.API)


def test_failure_is_just_not_found(switched_on):
    def post(*_a, **_k):
        raise TimeoutError

    assert web.look(TITLE, post=post) is None


GOT = {"raw": "쌀 90%, 찹쌀 5%", "url": PAGE, "host": "noodlelovers.com", "product": "조랭이떡"}
CARDS = [{"title": TITLE, "rank": 1}, {"title": "달방아 떡국떡 500g", "rank": 2}]


def test_nth_answer_shows_the_source(monkeypatch):
    monkeypatch.setattr(web, "look", lambda _t: GOT)
    md = "\n".join(next_say.nth_md({"n": 1, "attrs": ["원재료"]}, CARDS[0], 2))
    assert "찹쌀 5%" in md and PAGE in md and "포장에서" in md


def test_among_shown_uses_it(switched_on, monkeypatch):
    monkeypatch.setattr(web, "look_many", lambda ts: [GOT if "면사랑" in t else None for t in ts])
    got = am.read("그중 찹쌀 비율이 가장 높은 것을 골라 주세요")
    md, show, _chips = am.answer(got, CARDS, "조랭이떡")
    assert "①번에 찹쌀이 적혀 있어요" in md and PAGE in md and [c["rank"] for c in show] == [1]
    monkeypatch.setattr(web, "look_many", lambda ts: [None for _ in ts])
    md, show, _chips = am.answer(got, CARDS, "조랭이떡")
    assert "모르겠어요" in md and not show
