"""스테이크 굽기·남은 와인·평일 10분 저녁을 저장해 답에 쓴다 (2026-12-30 사용자 '이것도 넣어 주세요')."""

from __future__ import annotations

import pytest

from app.services import food_report as fr
from app.services.chat import butter_talk as bt
from app.services.chat import food_talk as ft
from app.services.chat import table_talk as tt
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import FIND, md
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("home_table")


def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("home_table")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    for v in [*DOC["items"].values(), *DOC["topics"].values()]:
        assert v["src"] and set(v["src"]) <= set(DOC["sources"]) and all(isinstance(k, str) for k in v)


@pytest.mark.parametrize("name", DOC["topics"])
def test_every_answer_is_safe_and_every_button_is_answered(name):
    got = tt.answer({"kind": "how", "topic": name})
    assert not ft._BAD.search("\n".join(ft.answer_parts(got))) and tt.talking(got["topic"])
    assert "와인" not in got["find"]  # 술은 팔거나 권하지 않는다
    for n in got["next"]:
        assert ft._NEXT.match(n) and tt.read(f"{n} 알려줘"), n


@pytest.mark.parametrize("say, want", [
    ("스테이크 굽는 시간 알려줘", "스테이크 굽는 순서"),
    ("스테이크 몇 번 뒤집어?", "스테이크 굽는 순서"),
    ("스테이크 미디엄레어 온도", "스테이크 굽기 온도"),
    ("스테이크 레스팅 얼마나 해?", "스테이크 레스팅"),
    ("스테이크 구울 때 연기 안 나게 하는 법", "스테이크 연기"),
    ("스테이크랑 어울리는 사이드 뭐야?", "스테이크 곁들임"),
    ("먹다 남은 와인 보관법", "남은 와인 보관"),
    ("레드와인 남았는데 뭐 해 먹지?", "남은 와인 요리"),
    ("남은 레드와인으로 뱅쇼 만드는 법", "뱅쇼"),
    ("평일 저녁 10분 일주일 식단 짜줘", "평일 10분 저녁"),
    ("채수 만드는 법", "채수"),
])  # fmt: skip
def test_read(say, want):
    assert tt.read(say)["topic"] == want


@pytest.mark.parametrize("say", [
    "스테이크 추천해줘", "와인 추천해줘", "와인 안주 추천", "일주일 식단 짜줘", "4인 가족 평일 저녁 10분 식단 짜줘", "스테이크랑 어울리는 와인",
    "함박스테이크 굽는 법", "스테이크 소스 만드는 법", "와인잔 보관", "와인 냉장고", "스테이크 고기 보관법", "임신 중인데 스테이크 레어 온도", "채수 찾아줘",
])  # fmt: skip
def test_not_ours(say):
    assert tt.read(say) is None


def test_steak_conversation(talk):  # noqa: F811
    say = talk()
    text = md(say("스테이크 미디엄 레어는 몇 도야?"))
    assert "49~52도" in text and "63도" in text and "**미디엄 레어**는" in text
    assert "적어도 3분" in md(say("레스팅은 얼마나 해?"))
    assert "고기에 얇게" in md(say("연기 안 나게 하려면?"))
    assert say.asked == [] and say.shop.calls == []


def test_wine_and_weeknight(talk):  # noqa: F811
    say = talk()
    assert "3~5일" in md(say("먹다 남은 와인 보관법"))
    assert "40%" in md(say("남은 와인 요리에 쓰는 법"))
    text = md(say("평일 저녁 10분 일주일 식단 짜줘"))
    assert "월요일" in text and "금요일" in text and "3~4일" in text
    assert say.asked == [] and say.shop.calls == []


def test_another_food_is_not_carried():
    live = "스테이크 굽는 순서"
    assert tt.read("닭가슴살은 몇 분?", live) is None and tt.read("김치찌개 몇 분 끓여?", live) is None
    assert tt.read("몇 도까지 구워?", live) and tt.read("몇 도까지 구워?") is None


def test_neighbours_stay(talk):  # noqa: F811
    assert bt.read("스테이크에 버터 언제 넣어?")["topic"] == "스테이크에 끼얹기"
    say = talk(FIND)
    say("스테이크 굽는 법 알려줘")
    say("스테이크용 소고기 찾아줘")
    assert say.shop.calls
