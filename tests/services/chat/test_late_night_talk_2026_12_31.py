"""야식 보고서를 저장해 답에 쓴다 (2026-12-31 사용자 '야식 보고서도 db 에 저장하고 대화에 반영해 주세요')."""

from __future__ import annotations

import re
from datetime import date

import pytest

from app.services import food_report as fr
from app.services.chat import food_talk as ft
from app.services.chat import late_night_talk as ln
from app.services.chat import query_norm
from app.services.trends import night
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, chips, md
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("late_night")


@pytest.fixture(autouse=True)
def fixed(monkeypatch, tmp_path):
    monkeypatch.setattr(ln, "_NOW", [date(2026, 12, 31)])
    monkeypatch.setattr(night, "load", lambda *a, **k: None)


def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("late_night")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    for v in [*DOC["items"].values(), *DOC["topics"].values()]:
        assert v["src"] and set(v["src"]) <= set(DOC["sources"])
    assert all(s["url"].startswith("https://") for s in DOC["sources"].values())


@pytest.mark.parametrize("name", DOC["topics"])
def test_every_answer_is_safe_and_every_button_is_answered(name):
    got = ln.answer({"kind": "how", "topic": name})
    text = "\n".join(ft.answer_parts(got))
    assert not ft._BAD.search(text) and ln.talking(got["topic"])
    assert not re.search(r"안주|맥주|소주|막걸리|와인|치맥|살\s*(?:찌|빠|안)|숙면|칼로리", text)
    for n in got["next"]:
        assert ft._NEXT.match(n), n
        read = ln.read(f"{n} 알려줘")  # 야식 이야기는 자료로, 요리 이름은 레시피 길로
        assert read and read["topic"] != name if "야식" in n else read is None and re.search(r"(?:만드는|끓이는) 법$", n), n


@pytest.mark.parametrize("say, want", [
    ("야식 추천해줘", "야식 고르기"),
    ("오늘 야식 뭐 먹을까?", "야식 고르기"),
    ("한국인이 좋아하는 야식은?", "좋아하는 야식"),
    ("야식 종류 알려줘", "좋아하는 야식"),
    ("겨울 야식 추천해줘", "겨울 야식"),
    ("여름에 먹기 좋은 야식 알려줘", "여름 야식"),
    ("비 오는 날 야식 뭐가 좋아?", "비 오는 날 야식"),
    ("축구 볼 때 먹을 야식 추천해줘", "경기 보는 날 야식"),
    ("추석 연휴 야식 뭐가 좋아?", "명절 연휴 야식"),
    ("크리스마스 야식 뭐가 좋을까", "연말 야식"),
    ("배달 야식 종류", "배달 야식"),
    ("배달 야식 뭐가 인기야?", "배달 야식"),
    ("편의점 야식 추천해줘", "편의점 야식"),
    ("매운 야식 추천해줘", "매운 야식"),
    ("출출한데 야식 추천", "간단한 야식"),
    ("집에서 만들 수 있는 야식 뭐 있어?", "집에서 만드는 야식"),
    ("한국 사람들은 야식을 얼마나 자주 먹어?", "야식 습관"),
    ("요즘 뜨는 야식 뭐야?", "뜨는 야식"),
])  # fmt: skip
def test_read(say, want):
    assert ln.read(say)["topic"] == want


@pytest.mark.parametrize("say", [
    "두부로 만들 수 있는 야식 세 가지 추천해 줘", "야식으로 먹을 만두 추천해줘", "오늘 밤 야식으로 잔치국수 레시피 알려줘", "야식 안주 추천해줘",
    "만두, 야식으로 쟁여 둘 냉동 만두 추천해 줘", "다이어트 야식 추천해줘", "야식 먹으면 살쪄?", "야식 만원 이하로 추천해줘", "야식 찾아줘",
    "겨울 간식 추천해줘", "아이랑 먹을 야식 추천해줘", "야식 맛집 알려줘", "치킨 말고 다른 야식 추천해줘",
])  # fmt: skip
def test_not_ours(say):
    assert ln.read(say) is None


def test_first_answer_asks_one_thing_and_follows(talk):  # noqa: F811
    say = talk()
    first = say("야식 추천해줘")
    assert "겨울에는" in md(first) and "김치찌개" not in md(first)
    assert {"든든하게 먹을래", "조금만 먹을래"} <= set(chips(first))
    second = say("조금만 먹을래")
    assert "만두 몇 개" in md(second)
    assert "빙수" in md(say("여름에는?"))
    assert say.asked == [] and say.shop.calls == []


def test_answer_leads_to_cooking_not_shopping(talk):  # noqa: F811
    say = talk(EXPLAIN)
    got = say("든든한 야식 추천해줘")
    assert "잔치국수 만드는 법 알려줘" in chips(got)
    assert say("잔치국수 만드는 법 알려줘")["stage"].startswith(("recipe", "food_talk"))
    assert say.shop.calls == []


def test_unwanted_food_is_left_out():
    got = ln.answer({"kind": "how", "topic": "좋아하는 야식"}, ["치킨"])
    assert "치킨" not in "\n".join(ft.answer_parts(got))
    assert ln.answer({"kind": "how", "topic": "배달 야식"}, ["치킨"]) is None


def test_hot_uses_measured_numbers_only(monkeypatch):
    none = "\n".join(ft.answer_parts(ln.answer(ln.read("요즘 뜨는 야식 뭐야?"))))
    assert "확인하지 못했어요" in none and "겨울" in none
    rows = [{"name": "붕어빵", "ratio": 1.62, "last_year": 1.5}, {"name": "떡볶이", "ratio": 1.31, "last_year": 1.0}, {"name": "족발", "ratio": 1.1}]
    monkeypatch.setattr(night, "load", lambda *a, **k: {"until": "2026-12-30", "rows": rows})
    got = ln.answer(ln.read("요즘 인기 있는 야식 추천해줘"))
    text = "\n".join(ft.answer_parts(got))
    assert "**붕어빵**이에요" in text and "1.6배. 작년 이맘때도 늘었어요" in text and "족발" not in text and "12월 30일" in text
    assert got["find"] == "붕어빵" and not ft._BAD.search(text)


@pytest.mark.parametrize("say, want", [
    ("야식으로 먹을 만두 추천해줘", "만두 추천해줘"),
    ("오늘 밤 야식으로 잔치국수 레시피 알려줘", "잔치국수 레시피 알려줘"),
    ("오늘 한국-예멘 경기 보면서 먹을 치킨 2~3개 추천해 줘", "치킨 2~3개 추천해 줘"),
    ("야식으로 뭐 먹지?", "야식으로 뭐 먹지?"),
    ("야식 추천해줘", "야식 추천해줘"),
    ("경기도 쌀 추천해줘", "경기도 쌀 추천해줘"),
    ("야식으로 먹을 간식 추천해줘", "야식으로 먹을 간식 추천해줘"),
])  # fmt: skip
def test_when_is_dropped_before_a_food(say, want):
    assert query_norm.drop_when(say) == want
