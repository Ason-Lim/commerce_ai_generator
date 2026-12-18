"""브랜드·종류 두 가지 비교 — 확인할 수 있는 사실만, 맛 평가는 하지 않는다 (2026-12-18 사용자 요청)."""

from __future__ import annotations

import pytest

from app.services.chat import brand_compare
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp

_H = [
    _cp("한끼통살 닭가슴살 허니소이 100g 10팩", 25900, 1001),
    _cp("한끼통살 닭가슴살 핫양념치킨 100g 5팩", 14900, 1002),
    _cp("한끼통살 소스 닭가슴살 혼합 14종", 39900, 1003),
]
_D = [
    _cp("허닭 스팀 닭가슴살 오리지널 100g 20팩", 29900, 1101),
    _cp("허닭 닭가슴살 슬라이스 깻잎 100g 10팩", 16900, 1102),
]


@pytest.fixture
def chicken(sqlite_db, monkeypatch):
    for k in ("한끼통살", "한끼통살 닭가슴살"):
        monkeypatch.setitem(world_mod.EXTRA, k, _H)
    for k in ("허닭", "허닭 닭가슴살"):
        monkeypatch.setitem(world_mod.EXTRA, k, _D)
    monkeypatch.setitem(world_mod.EXTRA, "닭가슴살", _H + _D)
    return sqlite_db


@pytest.mark.parametrize(
    ("text", "a", "b", "food"),
    [
        ("한끼통살 vs 허닭 비교해 줘", "한끼통살", "허닭", ""),
        ("닭가슴살 한끼통살이랑 허닭 중에 뭐가 나아?", "한끼통살", "허닭", "닭가슴살"),
        ("한끼통살하고 허닭 차이가 뭐야?", "한끼통살", "허닭", ""),
    ],
)
def test_read_pair(text, a, b, food):
    got = brand_compare.read(text)
    assert got and (got["a"], got["b"], got["food"]) == (a, b, food)


@pytest.mark.parametrize(
    "text",
    [
        "1번이랑 2번 비교해 줘",
        "김치찌개랑 된장찌개 레시피 차이",
        "쿠팡이랑 네이버 차이가 뭐야?",
        "한끼통살 추천해 줘",
        "사과랑 배 같이 먹어도 돼?",
    ],
)
def test_not_a_compare(text):
    assert brand_compare.read(text) is None


def test_compare_shows_facts_not_taste(chicken):
    r = World(chicken).ask("한끼통살 vs 허닭 비교해 줘")
    t = r["text"]
    assert r["stage"] == "brand_compare" and r["queries"] == ["한끼통살", "허닭"]
    assert "100g당 최저" in t and "허니소이" in t and "깻잎" in t
    assert "비교하지 못해요" in t
    for word in ("촉촉해요", "촉촉하다", "맛있어요", "1순위", "리뷰에서"):
        assert word not in t
    assert len(r["items"]) == 4


def test_food_word_joins_query(chicken):
    r = World(chicken).ask("닭가슴살 한끼통살이랑 허닭 중에 뭐가 나아?")
    assert r["queries"] == ["한끼통살 닭가슴살", "허닭 닭가슴살"]


def test_one_brand_taste(chicken):
    r = World(chicken).ask("한끼통살 맛 어때?")
    assert r["stage"] == "brand_taste" and "말씀드리지 못해요" in r["text"] and "허니소이" in r["text"]


def test_hesitation_after_compare(chicken):
    w = World(chicken)
    w.ask("한끼통살 vs 허닭 비교해 줘")
    r = w.ask("너무 비싼데")
    assert r["stage"] == "buy_pricey" and r["items"][0]["title"].startswith("한끼통살 닭가슴살 핫양념치킨")


def test_which_taste_after_list(chicken):
    """보여 준 카드의 맛 질문은 원래 카드 질문(card_question)이 받는다 — 새로 검색하지 않는다."""
    w = World(chicken)
    w.ask("닭가슴살 추천해 줘")
    r = w.ask("어떤 맛이 제일 맛있어?")
    assert r["stage"] == "card_question" and r["queries"] == []
