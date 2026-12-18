"""음식 이름 없이 형편·기분만 말한 문장 — 검색하지 않고 좁혀 묻는다 (2026-12-18 사용자 의견 문서 5개·운영 화면)."""

from __future__ import annotations

import pytest

from app.services.chat import about_us, need
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("혼자 먹기 좋은 거", "alone"),
        ("술 한잔 하려고", "drink"),
        ("인기 있는 거 아무거나", "popular"),
        ("예산 없이 제일 좋은 거", "best"),
        ("음식 말고 다른 거", "off_scope"),
        ("ㅎㅎㅎ 아무거나", "any"),
        ("그냥", "any"),
        ("주말에 네 명이 고기 구워 먹으려고요", "grill"),
        ("일단 더 사지는 않을래", "no_buy"),
        ("그럼 오늘은 안 살게요", "no_buy"),
        ("잠깐, 냉장고에 반 개 있네", "have"),
        ("아이 간식으로 첨가물 적은 걸 사고 싶어요", "additive"),
        ("유행하는 디저트라는데 살까요?", "buy_q"),
        ("뭔가 당기는데", "taste"),
        ("요즘 맛있는거 추천해줘", "taste"),
    ],
)
def test_reads_need(text, kind):
    assert need.read(text) == kind


@pytest.mark.parametrize(
    "text",
    [
        "혼자 먹기 좋은 국밥 추천해 줘",
        "술안주로 육포 추천해 줘",
        "맛있는 사과 추천해 줘",
        "삼겹살 구워 먹으려고",
        "집에 사과 있는데 사과잼 만드는 법 알려줘",
        "안 살래, 대신 배 추천해 줘",
        "인기 있는 귤 추천해 줘",
        "제일 좋은 한우 추천해 줘",
        "과자 추천해 줘",
    ],
)
def test_food_named_is_not_a_need(text):
    assert need.read(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "요즘 저녁 차리기 귀찮아요. 그냥 데워 먹는 거 없어요?",
        "귀찮아",
        "3분 컷으로",
        "데워 먹는 거 아무거나 추천해 줘",
        "아니다. 오늘은 요리 안 할래. 데워 먹는 걸로 찾아줘",
    ],
)
def test_lazy_dinner_is_easy(text):
    assert about_us.easy_only(text)


def test_trim_aside():
    assert need.trim("혼자 한 번. 1만 원 이하.") == "1만 원 이하."
    assert need.trim("유행은 상관없어. 간식이면 돼.") == "간식이면 돼."
    assert need.trim("혼자 먹을 거야") == "혼자 먹을 거야"


@pytest.mark.parametrize(
    "text",
    [
        "요즘 저녁 차리기 귀찮아요. 그냥 데워 먹는 거 없어요?",
        "혼자 먹기 좋은 거",
        "술 한잔 하려고",
        "피곤해서 아무거나",
        "예산 없이 제일 좋은 거",
        "주말에 네 명이 고기 구워 먹으려고요",
        "뭔가 당기는데",
        "요즘 맛있는거 추천해줘",
    ],
)
def test_never_searches(sqlite_db, text):
    """운영에서 '차리기'·'혼자'·'한잔 하려고'·'없이'·'주말'·'맛있는거'로 쿠팡을 검색했다."""
    r = World(sqlite_db).ask(text)
    assert r["queries"] == [] and not r["stage"].startswith("shopping"), r


def test_query_words(sqlite_db):
    assert World(sqlite_db).ask("부모님께 배 한 상자 보내려고요")["queries"] == ["배"]
    assert World(sqlite_db).ask("혜자 간식 좀 찾아줘요")["queries"] == ["간식"]
    assert World(sqlite_db).ask("무 사려고 해")["queries"] == ["무"]


def test_dialogs(sqlite_db, monkeypatch):
    monkeypatch.setitem(
        world_mod.EXTRA, "국밥", [_cp("순대국밥 600g", 6900, 801), _cp("돼지국밥 2인분 1.2kg", 12900, 802)]
    )
    w = World(sqlite_db)
    assert w.ask("요즘 저녁 차리기 귀찮아요. 그냥 데워 먹는 거 없어요?")["stage"] == "ask_easy"
    assert w.ask("국밥이요. 너무 맵지는 않게요.")["queries"] == ["국밥"]
    assert w.ask("혼자 한 번. 1만 원 이하.")["stage"] == "shopping_budget"
    w = World(sqlite_db)
    w.ask("요즘 맛있는 거 추천해 줘")
    r = w.ask("유행은 상관없어. 간식이면 돼.")
    assert r["stage"] == "guess" and r["queries"] == []
    w = World(sqlite_db)
    w.ask("무국 끓일 무 사야 해")
    assert w.ask("잠깐, 냉장고에 반 개 있네")["stage"] == "need_have"
    r = w.ask("일단 더 사지는 않을래")
    assert r["stage"] == "need_no_buy" and r["queries"] == [] and "사지 않는 걸로" in r["text"]


_GUKBAP = [
    _cp("얼큰 순대국밥 600g", 6900, 801),
    _cp("뽀얀 돼지국밥 500g", 7900, 802),
    _cp("매운 소고기국밥 500g", 8900, 803),
]


@pytest.mark.parametrize(
    "talk",
    [
        ["국밥 추천해 줘. 너무 맵지 않게"],
        ["안 매운 국밥 추천해 줘"],
        ["국밥 추천해 줘", "너무 맵지는 않게요"],
        ["간편하게 데워 먹는 걸로 찾아줘", "국밥이요. 너무 맵지는 않게요."],
    ],
)
def test_not_hot_filters_titles(sqlite_db, monkeypatch, talk):
    """'맵지 않게'는 검색어가 아니라 거를 조건 — 전에는 버리거나 '매운'으로 검색했다 (2026-12-18)."""
    monkeypatch.setitem(world_mod.EXTRA, "국밥", _GUKBAP)
    w = World(sqlite_db)
    for t in talk:
        r = w.ask(t)
    titles = [i["title"] for i in r["items"]]
    assert titles == ["뽀얀 돼지국밥 500g"] and "상품명만 보고 뺐어요" in r["text"], r


def test_not_hot_core():
    assert need.not_hot_core("안 매운 국밥 추천해 줘") == "국밥 추천해 줘"
    assert need.not_hot_core("국밥 추천해 줘. 너무 맵지 않게") == "국밥 추천해 줘"
    assert need.not_hot_core("안 매운 김치찌개 레시피") is None
    assert need.not_hot_core("너무 맵지 않게") is None


@pytest.mark.parametrize(
    ("text", "query"),
    [
        ("무국 끓일 무 사야 해", "무"),
        ("김치찌개 끓일 돼지고기 추천해줘", "돼지고기"),
        ("잡채 만들 당면 추천해 줘", "당면"),
        ("케이크 만들 거 추천해줘", "케이크"),
    ],
)
def test_ingredient_for_dish(sqlite_db, text, query):
    """'<요리> 끓일 <재료>'는 재료를 찾는다 — 전에는 '무국'으로 찾았다."""
    assert World(sqlite_db).ask(text)["queries"] == [query]


def test_budget_after_exclude_keeps_it(sqlite_db, monkeypatch):
    """'매운 건 빼고' 뒤 '1만 원 이하.' — 전에는 '.'으로 검색했고, 고쳐도 뺀 상품이 다시 나오면 안 된다."""
    monkeypatch.setitem(world_mod.EXTRA, "국밥", _GUKBAP)
    w = World(sqlite_db)
    w.ask("국밥 추천해 줘")
    w.ask("매운 건 빼고")
    r = w.ask("1만 원 이하.")
    assert r["stage"] == "shopping_budget" and r["queries"] == []
    assert all("얼큰" not in i["title"] and "매운" not in i["title"] for i in r["items"]), r["items"]
