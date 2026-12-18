"""상품을 보여 준 뒤의 망설임 → 보여 준 후보 안에서 기준만 바꾼다 (2026-12-18 사용자 의견 문서: 트렌드 → 구매 상담)."""

from __future__ import annotations

import pytest

from app.services.chat import buy_help, hot, need
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp


def _gukbap():
    fast = _cp("얼큰 순대국밥 600g", 6900, 801)
    fast["is_rocket"] = True
    return [fast, _cp("뽀얀 돼지국밥 500g 2팩", 11900, 802), _cp("저당 소고기국밥 500g 10팩 대용량", 39900, 803)]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setitem(world_mod.EXTRA, "국밥", _gukbap())
    w = World(sqlite_db)
    w.ask("국밥 추천해 줘")
    return w


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("너무 달지 않아?", "sweet"),
        ("너무 비싼데", "pricey"),
        ("맛만 테스트해 보고 싶어", "trial"),
        ("괜찮으면 많이 살게", "bulk"),
        ("다량 구매 가능해?", "bulk"),
        ("할인되는 건 뭐야?", "discount"),
        ("언제 와?", "when"),
        ("너무 늦어. 당장 필요해", "urgent"),
        ("가장 빨리 받을 수 있는 건?", "urgent"),
        ("어디서 사?", "where"),
        ("저당 국밥 추천해 줘", None),
        ("비싼 한우 추천해 줘", None),
    ],
)
def test_read(text, kind):
    assert buy_help.read(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        "너무 달지 않아?",
        "너무 비싼데",
        "맛만 테스트해 보고 싶어",
        "다량 구매 가능해?",
        "할인되는 건 뭐야?",
        "언제 와?",
        "너무 늦어. 당장 필요해",
        "어디서 사?",
    ],
)
def test_never_searches_after_products(w, text):
    """전에는 follow_unclear 이거나 '다량 구매 가능해'·'늦어'로 검색했다."""
    r = w.ask(text)
    assert r["stage"].startswith("buy_") and r["queries"] == [], r


def test_pricey_and_trial_put_small_payment_first(w):
    for text in ("너무 비싼데", "맛만 볼래"):
        r = w.ask(text)
        assert [i["title"] for i in r["items"]][0] == "얼큰 순대국밥 600g"
    assert "결제 금액" in w.ask("너무 비싼데")["text"]


def test_urgent_keeps_rocket_only_and_promises_nothing(w):
    r = w.ask("너무 늦어. 당장 필요해")
    assert [i["title"] for i in r["items"]] == ["얼큰 순대국밥 600g"]
    assert "약속드릴 수는 없어요" in r["text"] and "오늘 도착" not in r["text"]


def test_no_made_up_numbers(w):
    """할인율·도착일·판매량을 지어내지 않는다."""
    for text in ("할인되는 건 뭐야?", "언제 와?", "다량 구매 가능해?"):
        r = w.ask(text)
        assert "%" not in r["text"] and "재구매율" not in r["text"] and "내일 도착" not in r["text"]
    assert "받는 상품 정보에 없어서" in w.ask("할인되는 건 뭐야?")["text"]


def test_sweet_points_only_at_titles(w):
    r = w.ask("너무 달지 않아?")
    assert "확인해 드리지 못해요" in r["text"] and "저당 소고기국밥" in r["text"]


def test_budget_after_pricey(w):
    w.ask("너무 비싼데")
    r = w.ask("1만 원 이하")
    assert r["stage"] == "shopping_budget" and r["queries"] == []


def test_trend_question_goes_to_hot():
    assert hot.is_hot_request("요즘 트렌드가 어때?") is not None
    assert hot.is_hot_request("요즘 식품 트렌드 어떻게 돼?") is not None
    assert hot.is_hot_request("요즘 인기 있는 사과") is None


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("혼자 먹는 건강한 거 추천해 줘", "alone"),
        ("혼밥 메뉴 추천", "alone"),
        ("요즘 혼웰식이 뜬다던데", "honwel"),
        ("혼자 먹을 국밥", None),
    ],
)
def test_alone_words(text, kind):
    assert need.read(text) == kind


def test_honwel_has_no_numbers(sqlite_db):
    r = World(sqlite_db).ask("요즘 혼웰식이 뜬다던데")
    assert r["stage"] == "need_honwel" and r["queries"] == [] and "%" not in r["text"]


# 2026-12-18 사용자 결정: 표기 조건 유지 · '○○ 맞아?' · '○○만 보여줘' (공통 규칙)
_APPLES = [
    _cp("유기농 사과 2kg", 29900, 901),
    _cp("무농약 사과 1.5kg", 19900, 902),
    _cp("유기농 인증 사과 5kg 대용량", 59900, 903),
]


@pytest.fixture
def apples(sqlite_db, monkeypatch):
    for key in ("유기농", "사과", "유기농 사과"):
        monkeypatch.setitem(world_mod.EXTRA, key, _APPLES)
    return sqlite_db


@pytest.mark.parametrize("hesitate", ["너무 비싼데", "맛만 볼래", "할인되는 건 뭐야?", "가격 낮은 순으로"])
def test_label_kept_after_hesitation(apples, hesitate):
    """'유기농 사과' 뒤 '맛만 볼래' — 무농약 사과가 맨 앞에 왔다."""
    w = World(apples)
    w.ask("유기농 사과 추천해 줘")
    r = w.ask(hesitate)
    assert r["items"] and all("유기농" in i["title"] for i in r["items"]), r["items"]
    assert "유기농" in r["text"]


@pytest.mark.parametrize("ask", ["유기농 맞아?", "인증 확인돼?", "무농약이야?", "HACCP 인증 받은 거야?"])
def test_label_question_points_titles_only(apples, ask):
    w = World(apples)
    w.ask("유기농 사과 추천해 줘")
    r = w.ask(ask)
    assert r["stage"] == "buy_label" and r["queries"] == []
    assert "인증서까지 확인한 것은 아니에요" in r["text"] or "인증 기관 자료를 따로 확인하지 않아요" in r["text"]
    assert "인증 번호" in r["text"]


@pytest.mark.parametrize(
    ("ask", "left"),
    [
        ("유기농만 보여줘", ["유기농 인증 사과 5kg 대용량", "유기농 사과 2kg"]),
        ("무농약만 보여줘", ["무농약 사과 1.5kg"]),
    ],
)
def test_label_only_filters_shown(apples, ask, left):
    """'유기농만 보여줘'를 '유기농만'으로 검색했다 — 보여 준 후보에서 거른다."""
    w = World(apples)
    w.ask("사과 추천해 줘")
    r = w.ask(ask)
    assert r["queries"] == [] and sorted(i["title"] for i in r["items"]) == sorted(left)


def test_switching_label_drops_kept_one(apples):
    w = World(apples)
    w.ask("유기농 사과 추천해 줘")
    w.ask("맛만 볼래")
    r = w.ask("무농약만 보여줘")
    assert [i["title"] for i in r["items"]] == ["무농약 사과 1.5kg"]


def test_no_label_no_filter(apples):
    w = World(apples)
    w.ask("사과 추천해 줘")
    assert len(w.ask("너무 비싼데")["items"]) == 3
