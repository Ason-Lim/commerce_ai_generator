"""말만 다른 같은 물음 — '로메인 손질하는 순서'와 '로메인 손질법' (2027-01-03 사용자)."""

from __future__ import annotations

import pytest

from app.services.chat import food_talk as ft
from app.services.chat import same_ask as sa
from tests.services.chat.test_food_talk_2026_12_29 import HOW, chips, md, world


@pytest.mark.parametrize(
    "a, b",
    [
        ("로메인 손질하는 순서", "로메인 손질법"),
        ("로메인 손질하는 순서 알려줘", "로메인 상추 씻는 방법"),
        ("로메인은 어떻게 손질해요?", "로메인 손질 요령"),
        ("고등어 굽는 순서", "고등어구이 방법"),
        ("고등어 비린내 없애는 법", "고등어 비린내 제거하는 방법"),
        ("두부 보관법", "두부 신선하게 보관하는 방법 알려 주세요"),
        ("미역국 끓이는 순서", "미역국 맛있게 끓이는 법"),
        ("양상추와 로메인 차이", "로메인과 양상추 차이"),
        ("김밥 마는 법", "김밥 잘 마는 순서"),
        ("고등어 손질법", "고등어 비늘 제거법"),
        ("고등어 구이 굽는 법", "고등어 굽는 순서"),
        ("콜라비 써는 법", "콜라비 채 써는 법"),
    ],
)
def test_same(a, b):
    assert sa.same(a, b) and sa.same(b, a)


@pytest.mark.parametrize(
    "a, b",
    [
        ("로메인 손질법", "로메인 보관법"),
        ("로메인 손질법", "양상추 손질법"),
        ("버터 만드는 법", "가향 버터 만드는 법"),
        ("집에서 버터 만드는 법", "공장에서 버터 만드는 순서"),
        ("두부 보관법", "두부 냉동 보관법"),
        ("버터 종류", "나라별 버터 종류"),
        ("로메인 손질법", "로메인 종류"),
        ("양상추와 로메인 차이", "양상추와 상추 차이"),
        ("순두부 먹는 법", "연두부 먹는 법"),
        ("양파 볶는 법", "양파 굽는 법"),
        ("로메인 추천해줘", "로메인 손질법"),
        ("양배추 써는 법", "양배추 쓰는 법"),
        ("상추와 양상추 차이", "로메인과 양상추 차이"),
    ],
)
def test_different(a, b):
    assert not sa.same(a, b) and not sa.same(b, a)


def test_fresh_drops_same_meaning():
    state = {"turns": [{"text": "로메인 손질하는 순서 알려줘", "stage": ft.STAGE}]}
    asks = ["로메인 손질법", "로메인 씻는 법", "로메인 보관법", "로메인 보관하는 방법", "로메인 고르는 법"]
    assert ft.fresh(asks, state) == ["로메인 보관법", "로메인 고르는 법"]
    assert ft.fresh(["고등어 손질법", "고등어 손질하는 순서"], None) == ["고등어 손질법"]


PREP = dict(
    HOW,
    topic="로메인 손질",
    foods=["로메인"],
    next=["로메인 손질법", "로메인 씻는 법", "로메인 보관법", "로메인 고르는 법"],
)


def talk_of(db, second):
    read = {"act": "explain", "food": "로메인"}
    return world(db, read, read, read, talk={"로메인 손질하는 순서 알려줘": PREP, "로메인 손질법 알려줘": second})


def test_talk_offers_other_things_and_adds_only_new(sqlite_db):
    more = dict(PREP, steps=[PREP["steps"][0], {"name": "쌈으로 쓸 때", "text": "굵은 줄기만 얇게 저며 내요."}])
    say = talk_of(sqlite_db, more)
    one = say("로메인 손질하는 순서 알려줘")
    assert "로메인 보관법 알려줘" in chips(one) and not any("손질" in c or "씻는" in c for c in chips(one))
    two = say("로메인 손질법 알려줘")
    sent = say.asked[-1]
    assert sent["같은 물음"] == "로메인 손질하는 순서" and "답 꼴" not in sent
    assert any(x.startswith("물기 닦기:") for x in sent["이미 알려 준 것"])
    assert "앞에서 알려 드린 **로메인 손질하는 순서**와 겹치는 내용이 많아서" in md(two)
    assert PREP["answer"] not in md(two) and "쌈으로 쓸 때" in md(two) and "물기 닦기" not in md(two)


def test_nothing_new_says_so_shortly(sqlite_db):
    renamed = {"name": "물기 관리", "text": "씻은 잎을 마른 천으로 꼭 눌러 닦아요."}
    say = talk_of(sqlite_db, dict(PREP, steps=[], points=[renamed]))
    say("로메인 손질하는 순서 알려줘")
    two = say("로메인 손질법 알려줘")
    assert "앞의 답대로 하시면 돼요" in md(two) and "물기 관리" not in md(two)
    assert "로메인 보관법 알려줘" in chips(two)


def test_exact_words_again_gets_full_answer(sqlite_db):
    say = talk_of(sqlite_db, PREP)
    say("로메인 손질하는 순서 알려줘")
    two = say("로메인 손질하는 순서 알려줘")
    assert "물기 닦기" in md(two) and "같은 내용" not in md(two)
    assert "이미 알려 준 것" not in say.asked[-1]
