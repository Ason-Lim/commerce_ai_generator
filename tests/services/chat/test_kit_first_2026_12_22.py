"""밀키트 첫 말의 인분·조리 시간·설거지를 첫 목록 순서에 (kit_first.py, 2026-12-22)."""

import pytest

from app.services.chat import explain, kit_first
from app.services.chat.budget import parse_budget


def card(key, title, price, **kw):
    return {"key": key, "title": title, "price": price, "url": f"https://x/{key}", **kw}


CARDS = [
    card("a", "우삼겹 된장찌개 밀키트", 6900),
    card("b", "부대찌개 밀키트 2인분 10분 완성 원팬", 14900),
    card("c", "밀푀유나베 밀키트 3인분", 12900),
    card("d", "순두부찌개 밀키트 2인분 조리 20분", 8900),
    card("e", "떡볶이 밀키트 1인분", 3900),
]


def order(want, cards=CARDS, budget=None):
    def choose(cs):
        return explain.choose(cs, budget=budget, ask="밀키트")

    base = choose(cards)
    got = kit_first.apply(base, want, choose=choose, in_budget=lambda c: explain.fits(explain._basis(c), budget))
    return got, [c["key"] for c in got["picks"] + got["others"]]


@pytest.mark.parametrize(
    "text,want",
    [
        ("부부가 저녁에 둘이 먹을 밀키트 골라줘, 설거지 많이 안 나오게", {"people": 2, "dishes": True}),
        ("3인분 밀키트 십오 분 안에 되는 걸로", {"people": 3, "minutes": 15}),
        ("간편한 밀키트 추천", {"easy": True}),
        ("설거지 간단한 밀키트", {"dishes": True}),
        ("어른 둘 아이 하나 밀키트", {"people": 3}),
        ("애 하나랑 어른 셋이 먹을 밀키트", {"people": 4}),
        ("애 둘 먹일 밀키트", {}),
        ("치우기 귀찮은데 설거지 덜 나오는 밀키트", {"dishes": True}),
        ("혼자 먹을 밀키트", {"people": 1}),
        ("네 명이 먹을 밀키트 찾아줘", {"people": 4}),
        ("밀키트 추천해줘", {}),
        ("밀키트 둘 다 보여줘", {}),
        ("2인분 두 팩이랑 4인분 한 팩 밀키트", {}),
        ("둘이 먹을 사과 추천해줘", {}),
    ],
)
def test_read(text, want):
    assert kit_first.read(text, None) == want


@pytest.mark.parametrize(
    "title,mins",
    [
        ("부대찌개 밀키트 2인분", None),
        ("10분 완성 떡볶이", 10),
        ("초간단 5분 파스타 밀키트", 5),
        ("전골 밀키트 2~3인분 조리시간 15분", 15),
        ("삼겹살 300g 2인분 안에 소스", None),
    ],
)
def test_minutes_only_when_written(title, mins):
    assert kit_first.minutes(title) == mins


@pytest.mark.parametrize(
    "title,mark",
    [
        ("국, 찌개 밀키트 5팩(10인분) 김치찌개", 2),
        ("국 찌개 밀키트 10종류 15인 세트", 2),
        ("밀푀유나베 2-3인분 1.2kg 캠핑밀키트", 0),
        ("밀푀유나베 밀키트 3~4인분", 2),
        ("떡볶이 밀키트 1인분", 9),
        ("하림 닭한마리 칼국수 밀키트", 1),
    ],
)
def test_servings_in_real_titles(title, mark):
    assert kit_first.marks({"title": title}, {"people": 2})["people"][0] == mark


def test_matching_labels_come_first_and_nothing_is_dropped():
    got, keys = order({"people": 2, "minutes": 10, "dishes": True})
    assert keys[0] == "b" and set(keys) == {c["key"] for c in CARDS}
    assert [c["rank"] for c in got["picks"] + got["others"]] == [1, 2, 3, 4, 5]
    late = next(c for c in got["others"] if c["key"] == "d")
    assert "20분 표기라 10분을 넘어요" in " ".join(w["text"] for w in late["why"])


def test_budget_is_before_labels():
    _got, keys = order({"people": 2}, budget=parse_budget("1만원 이하"))
    assert keys[0] == "d" and keys.index("b") > keys.index("a")


def test_no_label_is_not_called_a_match():
    cards = [card("x", "된장찌개 밀키트", 6900), card("y", "김치찌개 밀키트", 7900)]
    got, keys = order({"minutes": 10, "dishes": True}, cards)
    assert keys == ["x", "y"] and not got.get("kit_top")
    md = kit_first.note(got, {"minutes": 10, "dishes": True})
    assert md.count("확인하지 못했어요") == 2 and "맞는 것" not in md and "차이는 없었어요" in md


def test_phrase_is_read_back():
    want = {"people": 2, "minutes": 10, "dishes": True, "easy": True}
    assert kit_first.read("밀키트 추천해 줘. " + kit_first.phrase(want), "밀키트") == want


# ---- 화면 흐름 — 표기가 섞인 목록으로


@pytest.fixture
def chat(sqlite_db):
    from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
    from tests.dialog_eval.world import World

    w = World(sqlite_db)
    shelf = [
        _cp("우삼겹 된장찌개 밀키트", 6900, 9001),
        _cp("부대찌개 밀키트 2인분 10분 완성 원팬", 14900, 9002),
        _cp("밀푀유나베 밀키트 3인분", 12900, 9003),
        _cp("순두부찌개 밀키트 2인분 조리 20분", 8900, 9004),
        _cp("떡볶이 밀키트 1인분 5분 완성", 3900, 9005),
    ]

    def shop(query, priority, session_id):
        w.shop.calls.append(query)
        return {"items": [dict(i) for i in shelf], "recommendation_path": "canonical_provider"}

    w.s.shopping = shop
    return w


def _first(r):
    return r["items"][0]


def test_first_list_and_budget_keep_the_order(chat):
    r = chat.ask("둘이 먹을 밀키트 10분 안에 되는 걸로 추천해줘. 설거지는 적었으면 해.")
    assert "부대찌개" in str(_first(r)) and "표기로 맞는 것 ①" in r["text"]
    r = chat.ask("2만원 이하로")
    assert "부대찌개" in str(_first(r)) and "10분 안" in r["text"]
    r = chat.ask("1만원 이하로")
    assert r["stage"] == "shopping_budget" and "부대찌개" not in str(_first(r))


def test_alone_puts_one_serving_first(chat):
    r = chat.ask("혼자 먹을 밀키트 10분 안에 되는 걸로 추천해줘")
    assert r["stage"] == "buy_solo" and "떡볶이" in str(_first(r)) and "1인분**: 표기로 맞는 것 ①" in r["text"]


def test_plain_request_has_no_note(chat):
    assert "말씀하신 조건" not in chat.ask("밀키트 추천해줘")["text"]
