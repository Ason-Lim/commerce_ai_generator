"""2026-12-18 시험 PDF '없으면 직접 사러 갈게' — 도착·배송 말: 확인된 것과 아닌 것을 나누고 조건은 그대로."""

from __future__ import annotations

import pytest

from app.services.chat import about_us, arrive_talk as at, talk_gate
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

S = [_cp("즉석국 육개장 10개입", 19800, 1004), _cp("즉석국 소고기무국 500g", 3480, 1005)]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("빨리 받고 싶지만 로켓 상품만 보라는 뜻은 아니야.", "no_rocket_only"),
        ("실제 도착일을 모르면 가장 빠르다고 고르면 안 되겠네?", "cant_rank"),
        ("오늘 받을 수 있다고 확인된 것만 남겨줘.", "today_only"),
        ("없으면 직접 사러 갈게.", "go_store"),
        ("오늘 안 되면 내일 먹어도 돼.", "tomorrow_ok"),
        ("그럼 배송은 내가 확인할 테니 음식만 골라줘.", "i_check_ship"),
        ("이 상품은 내 화면에 오늘 도착이라고 나와.", "told_today"),
        ("편의점에서 뭘 보면 돼?", "store_what"),
        ("됐어. 내가 알아볼게.", "stop"),
        ("즉석국 추천해 줘", None),
    ],
)
def test_read(text, kind):
    assert at.read(text) == kind


def test_conditions():
    assert about_us.easy_soup("오늘 저녁에 먹을 국물 음식이 필요해. 데우기만 하는 걸로.") == "즉석국 추천해 줘"
    c = talk_gate.remember("오늘 저녁에 먹을 국물 음식이 필요해. 데우기만 하는 걸로.", {})
    assert c["deadline"] == "오늘 저녁" and c["heat_only"]
    c = talk_gate.remember("혼자 먹을 거고 큰 묶음은 필요 없어.", c)
    assert c["solo"] and c["no_big"]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "즉석국": S, "즉석국 1인분": S})
    return World(sqlite_db)


def test_pdf_flow(w):
    r = w.ask("오늘 저녁에 먹을 국물 음식이 필요해. 데우기만 하는 걸로.")
    assert r["queries"] == ["즉석국"] and "오늘 받을 수 있는지" in r["text"]
    r = w.ask("혼자 먹을 거고 큰 묶음은 필요 없어.")
    assert "10개입" not in " ".join(i["title"] for i in r["items"])
    r = w.ask("빨리 받고 싶지만 로켓 상품만 보라는 뜻은 아니야.")
    assert r["stage"] == "arrive_no_rocket_only" and "오늘 저녁 전에" in r["text"] and not r["queries"]
    r = w.ask("실제 도착일을 모르면 가장 빠르다고 고르면 안 되겠네?")
    assert r["text"].startswith("**맞아요.**")
    r = w.ask("오늘 받을 수 있다고 확인된 것만 남겨줘.")
    assert (
        "오늘 도착이 확인된 상품을 남길 수 없어요" in r["text"] and "없다는 뜻은 아니고" in r["text"] and not r["items"]
    )
    r = w.ask("없으면 직접 사러 갈게.")
    assert "온라인 추천은 여기서 멈출게요" in r["text"]
    for part in ("혼자 먹을 작은 용량", "즉석국·탕·찌개", "데우기만"):
        assert part in r["text"], part


# ── 그록 시나리오 B~E (2026-12-18): 말을 조금 바꿔도 같은 흐름으로 ──
S2 = S + [
    _cp("즉석 된장찌개 450g", 3980, 1006),
    _cp("즉석 김치찌개 2인분 600g", 5480, 1007),
    _cp("저나트륨 미역국 300g", 2980, 1008),
]


@pytest.fixture
def w2(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **{k: S2 for k in ("즉석국", "즉석찌개", "즉석")}})
    return World(sqlite_db)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("사실 내일 받아도 괜찮아. 급하진 않아.", "tomorrow_ok"),
        ("그래도 빠른 배송 위주로 보여줘.", "fast_first"),
        ("오늘 밤 안에 받을 수 있는 것만.", "today_only"),
        ("로켓 아니어도 되는데, 오늘 받을 수 있는 것만.", "today_only"),
        ("오늘 받을 수 있는 것만 보여줘.", "today_only"),
        ("온라인으로 안 되면 그냥 마트 갈게.", "go_store"),
        ("2인분 정도면 충분해.", "servings"),
        ("오늘 저녁 먹을 국 추천해 줘", None),
    ],
)
def test_read_grok(text, kind):
    assert at.read(text) == kind


def test_not_urgent_is_not_urgent():
    from app.services.chat import buy_help

    assert buy_help.read("급하진 않아") is None
    assert buy_help.read("급해") == "urgent"


def test_easy_soup_names():
    assert (
        about_us.easy_soup("오늘 저녁 국물 요리 먹고 싶은데, 된장찌개나 김치찌개 같은 거. 데우기만 하면 되는 거.")
        == "즉석찌개 추천해 줘"
    )
    assert about_us.easy_soup("오늘 저녁에 먹을 즉석 국물 요리 필요해.") == "즉석국 추천해 줘"
    assert about_us.easy_soup("데우기만 하는 국물 요리, 미역국 같은 거") == "즉석 미역국 추천해 줘"


def test_scenario_b(w2):
    r = w2.ask("오늘 저녁 국물 요리 먹고 싶은데, 된장찌개나 김치찌개 같은 거. 데우기만 하면 되는 거.")
    assert r["queries"] == ["즉석찌개"]
    r = w2.ask("2인분 정도면 충분해.")
    assert r["stage"] == "arrive_servings" and "2인분 정도" in r["text"]
    assert "10개입" not in " ".join(i["title"] for i in r["items"])
    r = w2.ask("오늘 밤 안에 받을 수 있는 것만.")
    assert r["stage"] == "arrive_today_only" and not r["items"]


def test_scenario_c(w2):
    r = w2.ask("오늘 저녁에 가볍게 먹을 국물 음식 추천해줘. 나트륨 낮은 걸로, 데우기만 하면 되는 거.")
    assert r["queries"] == ["즉석국"]
    w2.ask("혼자 먹을 거야.")
    r = w2.ask("로켓 아니어도 되는데, 오늘 받을 수 있는 것만.")
    assert r["stage"] == "arrive_today_only"
    r = w2.ask("없으면 직접 사러 갈게.")
    assert "나트륨이 낮은 것" in r["text"] and "건강" not in r["text"] and "지도 앱" in r["text"]


def test_scenario_d(w2):
    w2.ask("오늘 저녁 국물 음식 먹고 싶은데, 데우기만 하는 걸로.")
    r = w2.ask("사실 내일 받아도 괜찮아. 급하진 않아.")
    assert r["stage"] == "arrive_tomorrow_ok" and "급하시군요" not in r["text"] and "오늘 도착 조건은 풀고" in r["text"]
    r = w2.ask("그래도 빠른 배송 위주로 보여줘.")
    assert r["stage"] == "arrive_fast_first" and "빠른 순으로 고를 근거가 없어요" in r["text"] and not r["queries"]


def test_scenario_e(w2):
    r = w2.ask("오늘 저녁에 먹을 즉석 국물 요리 필요해.")
    assert r["queries"] == ["즉석국"]
    r = w2.ask("오늘 받을 수 있는 것만 보여줘.")
    assert r["stage"] == "arrive_today_only"
    r = w2.ask("온라인으로 안 되면 그냥 마트 갈게.")
    assert r["stage"] == "arrive_go_store" and "즉석국·탕·찌개" in r["text"] and not r["items"]
