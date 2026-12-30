"""파스타 계량표·치즈 껍질 카레 우동·허브 버터 마무리를 저장해 답에 쓴다 (2026-12-30 사용자 '이것도 추가해서 db에 저장하고 대화에 활용해 주세요')."""

from __future__ import annotations

import pytest

from app.services import food_report as fr
from app.services.chat import butter_talk as bt
from app.services.chat import food_talk as ft
from app.services.chat import noodle_talk as nt
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import FIND, chips, md
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("noodle")


def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("noodle")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    for v in [*DOC["items"].values(), *DOC["topics"].values()]:
        assert v["src"] and set(v["src"]) <= set(DOC["sources"])


ASKS = [{"kind": "how", "topic": n} for n, v in DOC["topics"].items() if v["kind"] == "how"]
ASKS += [
    {"kind": "amount", "people": n, "ask": a} for n in (None, 1, 2, 3, 4, 6) for a in (None, "salt", "pot", "keep")
]


@pytest.mark.parametrize("ask", ASKS, ids=str)
def test_every_answer_is_safe_and_every_button_is_answered(ask):
    got = nt.answer(ask)
    assert not ft._BAD.search("\n".join(ft.answer_parts(got))) and nt.talking(got["topic"])
    for n in got["next"]:
        assert nt.read(f"{n} 알려줘", got["topic"]) and nt.read(f"{n} 알려줘"), n


def how(name):
    return {"kind": "how", "topic": name}


def amount(people=None, ask=None):
    return {"kind": "amount", "people": people, "ask": ask}


@pytest.mark.parametrize("say, want", [
    ("파스타 1~4인분 냄비 크기, 물양, 소금, 면수 계량표", amount(None, "keep")),
    ("파스타 2인분 물 얼마나 넣어?", amount(2, "water")),
    ("파스타 3인분 소금 몇 g 넣어야 해?", amount(3, "salt")),
    ("스파게티 4명 먹을 건데 면 몇 그램 삶아?", amount(4, "dry")),
    ("파스타 삶을 때 물이랑 소금 비율 알려줘", amount(None, "salt")),
    ("파스타 면수 몇 컵 남겨야 해?", amount(None, "keep")),
    ("파스타 6인분 물 양", amount(6, "water")),
    ("파스타 냄비 크기 어떤 게 좋아?", amount(None, "pot")),
    ("면수는 언제 넣어?", how("면수 쓰는 법")),
    ("파스타 면수 진하게 만드는 방법", how("면수 쓰는 법")),
    ("파스타 삶을 때 굵은 소금 넣어도 되나요", how("파스타 소금")),
    ("큰 냄비가 없는데 파스타 어떻게 삶아?", how("작은 냄비로 삶기")),
    ("프라이팬에 파스타 삶는 법", how("작은 냄비로 삶기")),
    ("남은 치즈 껍질과 카레로 만드는 10분 카레 우동 레시피", how("치즈 껍질 카레 우동")),
    ("남은 카레로 카레우동 만드는 법", how("치즈 껍질 카레 우동")),
])  # fmt: skip
def test_read(say, want):
    assert nt.read(say) == want


@pytest.mark.parametrize("say", [
    "파스타 추천해줘", "스파게티면 찾아줘", "파스타 얼마예요?", "파스타면 가격", "까르보나라 레시피 알려줘", "파스타 2인분 레시피",
    "카레 우동 추천해줘", "카레 우동 레시피", "우동 물 얼마나 넣어?", "파스타가 너무 짜요", "파스타 먹고 싶어", "3인분 밀키트 찾아줘",
    "파스타 버터가 분리됐어 어떻게 해?", "파스타 삶은 거 보관법", "소금 추천해줘", "된장찌개 물 얼마나 넣어?", "파스타 칼로리 얼마나 돼?",
    "파스타 2인분 만들어줘", "파스타 4인분 재료 알려줘", "냄비 추천해줘", "라면 물 몇 ml?",
])  # fmt: skip
def test_not_ours(say):
    assert nt.read(say) is None


def test_table_then_people_then_topics(talk):  # noqa: F811
    say = talk()
    r = say("파스타 1~4인분 물 소금 면수 계량표 알려줘")
    text = md(r)
    assert r["stage"] == ft.STAGE and all(
        x in text for x in ("1인분", "4인분", "26cm", "400ml", "저장해 둔 면 요리 자료")
    )
    assert "스파게티면 찾아줘" in chips(r)
    text = md(say("3인분은?"))
    assert "소금 30g" in text and "2.2L" in text and "4L" not in text
    assert "두세 숟가락씩" in md(say("면수 쓰는 법 알려줘"))
    text = md(say("남은 치즈 껍질과 카레로 만드는 10분 카레 우동 레시피"))
    assert "펄펄" in text and "쯔유" in text
    assert say.asked == [] and say.shop.calls == []


def test_herb_butter_finish(talk):  # noqa: F811
    say = talk()
    for ask in (
        "냉동 허브 버터를 활용한 10분 연어 버섯 스테이크 마무리 팁",
        "허브버터 연어에 언제 넣어?",
        "얼린 마늘버터로 스테이크 마무리하는 법",
    ):
        text = md(say(ask))
        assert "언 채로" in text and "63도" in text, ask
    assert say.asked == [] and say.shop.calls == []


def test_butter_neighbours_stay():
    assert bt.read("마늘버터 보관법")["topic"] == "가향 버터 보관"
    assert bt.read("냉동 허브 버터 보관법")["topic"] == "가향 버터 보관"
    assert bt.read("허브버터 만드는 법")["topic"] == "가향 버터 만들기"
    assert bt.read("스테이크에 버터 언제 넣어?")["topic"] == "스테이크에 끼얹기"


def test_shopping_is_still_shopping(talk):  # noqa: F811
    say = talk(FIND)
    say("파스타 2인분 물 얼마나 넣어?")
    say("스파게티면 찾아줘")
    assert say.shop.calls


def test_refused_food():
    assert nt.answer(how("치즈 껍질 카레 우동"), ["치즈"]) is None
    assert nt.answer(how("치즈 껍질 카레 우동"), ["대파"]) is None
    assert "베이컨" not in "\n".join(ft.answer_parts(nt.answer(how("파스타 소금"), ["베이컨"])))


def test_sheet_for_other_pasta_talk():
    assert any("소금 10g" in x for x in ft.sheet("파스타 삶을 때 소금은 왜 넣어?", None))
    assert not nt.material("파스타 맛집 이야기")
