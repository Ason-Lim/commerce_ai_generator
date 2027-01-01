"""브런치 자료를 저장해 답에 쓴다 (2027-01-01 사용자 'db에 저장해 주세요 그리고 대화에 활용해 주세요')."""

from __future__ import annotations

import re
from datetime import date

import pytest

from app.services import food_report as fr
from app.services.chat import brunch_talk as bt
from app.services.chat import food_talk as ft
from app.services.chat import late_night_talk as ln
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, chips, md
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("brunch")
DISH = {d["name"]: d for d in DOC["dishes"]}


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setattr(ln, "_NOW", [date(2027, 1, 1)])


def text_of(got: dict) -> str:
    return "\n".join(ft.answer_parts(got))


def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("brunch")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    used = set()
    for v in [*DOC["items"].values(), *DOC["topics"].values(), *DOC["dishes"]]:
        assert v["src"] and set(v["src"]) <= set(DOC["sources"])
        used |= set(v["src"])
    assert used == set(DOC["sources"])
    for v in DOC["topics"].values():
        assert set(v.get("fixed", [])) | {n for p in v["points"] for n in p.get("dishes", [])} <= set(DISH)


ALL = [
    *({"kind": "how", "topic": n} for n in DOC["topics"]),
    *({"kind": "dish", "dish": n} for n in DISH),
    *({"kind": k, "item": n} for n in DOC["items"] for k in ("item", "swap")),
]


@pytest.mark.parametrize("got", ALL, ids=lambda g: " ".join(g.values()))
def test_every_answer_is_safe_and_every_button_is_answered(got):
    say = bt.answer(got)
    text = text_of(say)
    assert not ft._BAD.search(text) and bt.talking(say["topic"])
    assert not re.search(r"안주|맥주|소주|와인|칼로리|열량|인기\s*(?:1|순)|가장\s*많이\s*팔", text)
    if got["kind"] in ("how", "dish"):  # 답의 제목을 그대로 물으면 같은 답이다
        assert bt.read(f"{say['topic']} 알려줘", say["topic"]) == got
    for n in say["next"]:
        if "레시피" in n:
            assert bt.read(f"{n} 알려줘", say["topic"]) is None  # 레시피 카드로 간다
        elif "버터" not in n:
            read = bt.read(f"{n} 알려줘", say["topic"])
            assert read and read != got, n
    for c in (say["ask"] or {}).get("choices", []):
        assert bt.read(c, say["topic"], asked=True), c


def test_runny_eggs_always_come_with_how_to_cook_them():
    runny = {n for n, d in DISH.items() if d.get("runny")}
    assert {"에그 베네딕트", "샥슈카", "오믈렛"} <= runny
    for n in runny:
        assert "75도" in text_of(bt.answer({"kind": "dish", "dish": n}))
    assert "75도" in text_of(bt.answer({"kind": "how", "topic": "홀랜다이즈 만들기"}))


@pytest.mark.parametrize("say, want", [
    ("브런치 추천해줘", "브런치 고르기"),
    ("브런지 메뉴 추천해 줘", "브런치 고르기"),
    ("주말 브런치 메뉴 뭐가 좋을까?", "브런치 고르기"),
    ("한식 브런치 추천해줘", "밥 브런치"),
    ("아이랑 먹을 브런치 추천해줘", "아이 브런치"),
    ("겨울 브런치 추천", "겨울 브런치"),
    ("10분 만에 만드는 브런치 알려줘", "간단한 브런치"),
    ("불 안 쓰고 만드는 브런치 뭐 있어?", "불 없는 브런치"),
    ("손님 초대 브런치 메뉴 추천해 주세요", "손님 브런치"),
    ("브런치 재료 알려줘", "기본 장보기"),
    ("서양식 브런치 장보기 목록 알려줘", "서양식 장보기"),
    ("브런치 재료 남으면 어떻게 해?", "남은 재료 쓰기"),
    ("브런치에 어울리는 빵 종류 알려줘", "빵 고르기"),
    ("브런치가 뭐야?", "브런치 이야기"),
    ("멕시코식 브런치 재료 알려줘", "멕시코식 브런치"),
    ("K-브런치 추천해줘", "명란 브런치"),
    ("홀랜다이즈 소스 왜 분리돼?", "홀랜다이즈 원리"),
    ("홀랜다이즈 소스가 분리됐어 어떻게 살려?", "홀랜다이즈 되살리기"),
    ("홀랜다이즈 소스 만드는 법", "홀랜다이즈 만들기"),
])  # fmt: skip
def test_read(say, want):
    assert bt.read(say) == {"kind": "how", "topic": want}


@pytest.mark.parametrize("say", [
    "주말에 둘이 집에서 브런치 먹고 싶어.", "토요일 셋이 브런치 먹을 거야", "일주일 브런치 식단 짜줘", "집에 있는 재료로 브런치 뭐 해먹지?",
    "식빵이랑 달걀로 만들 수 있는 브런치 추천해줘", "브런치로 먹을 빵 추천해줘", "사과 브런치 추천해줘", "브런치 카페 추천해줘", "브런치 세트 찾아줘",
    "다이어트 브런치 추천해줘", "브런치 만원 이하로 추천해줘", "에그 베네딕트 만드는 법 알려줘", "샥슈카 레시피 알려줘", "김치볶음밥 재료 알려줘",
    "홀랜다이즈 소스 추천해줘", "홀랜다이즈 소스 찾아줘", "아기 브런치 먹여도 돼?", "여름에는?",
])  # fmt: skip
def test_not_ours(say):
    assert bt.read(say) is None


@pytest.mark.parametrize("topic, say, want", [
    ("브런치 고르기", "여름에는?", {"kind": "how", "topic": "여름 브런치"}),
    ("브런치 고르기", "김치볶음밥은?", {"kind": "dish", "dish": "김치볶음밥"}),
    ("브런치 고르기", "아보카도는 어떻게 보관해?", {"kind": "item", "item": "아보카도"}),
    ("브런치 고르기", "연어 대신 뭐 넣어?", {"kind": "swap", "item": "훈제 연어"}),
    ("홀랜다이즈 소스 만드는 법", "분리되면 어떻게 해?", {"kind": "how", "topic": "홀랜다이즈 되살리기"}),
    ("브런치 고르기", "새우 찾아줘", None),
    ("브런치 고르기", "라면 추천해줘", None),
])  # fmt: skip
def test_follow_up(topic, say, want):
    assert bt.read(say, topic) == want


def test_first_answer_asks_one_thing_and_follows(talk):  # noqa: F811
    say = talk()
    first = say("브런치 추천해줘")
    assert "잠봉뵈르" in md(first) and "겨울에는" in md(first)
    assert {"빵으로 먹을래", "밥으로 먹을래"} <= set(chips(first))
    second = say("밥으로 먹을래")
    assert "전복죽" in md(second)
    third = say("전복죽 재료와 만드는 법 알려줘")
    assert "찹쌀 1컵" in md(third) and "5~6분" in md(third)
    assert "불려요" in md(third)
    assert say.asked == [] and say.shop.calls == []


def test_sauce_talk_goes_on(talk):  # noqa: F811
    say = talk()
    assert "버터 방울을 함께 감싸서" in md(say("홀랜다이즈 소스는 왜 분리돼?"))
    assert "노른자 1개" in md(say("홀랜다이즈 소스 되살리는 방법 알려줘"))
    assert "113g" in md(say("에그 베네딕트 재료와 만드는 법 알려줘"))
    assert say.shop.calls == []


@pytest.mark.parametrize("press", ["{} 레시피 알려줘", "네", "{} 레시피"])
@pytest.mark.parametrize("dish", ["에그 베네딕트", "프렌치토스트", "전복죽"])
def test_recipe_button_opens_the_recipe(talk, dish, press):  # noqa: F811
    """재료를 답한 바로 다음에 권한 '레시피'를 누르면 글이 아니라 레시피로 간다."""
    say = talk(EXPLAIN, EXPLAIN)
    got = say(f"{dish} 브런치 재료 알려줘")
    assert f"{dish} 레시피 알려줘" in chips(got)
    assert say(press.format(dish))["stage"].startswith("recipe")


def test_unwanted_food_is_left_out():
    got = text_of(bt.answer({"kind": "how", "topic": "브런치 고르기"}, ["계란"]))
    assert "잠봉뵈르" in got and not re.search(r"달걀|계란|프렌치토스트|베네딕트|유부초밥", got)
    assert bt.answer({"kind": "dish", "dish": "에그 베네딕트"}, ["계란"]) is None
    assert bt.answer({"kind": "how", "topic": "홀랜다이즈 만들기"}, ["버터"]) is None
    toast = text_of(bt.answer({"kind": "dish", "dish": "아보카도 토스트"}, ["달걀"]))
    assert "아보카도 1개" in toast and "달걀" not in toast
    assert "페스토 파스타" not in text_of(bt.answer({"kind": "how", "topic": "간단한 브런치"}, ["견과류"]))


def test_ai_gets_the_sheet():
    sheet = ft.sheet("에그 베네딕트 브런치에 곁들일 샐러드 드레싱은?", {})
    assert any("113g" in x for x in sheet) and any("75도" in x for x in sheet)
    assert bt.material("김치찌개에 넣을 두부") == []
