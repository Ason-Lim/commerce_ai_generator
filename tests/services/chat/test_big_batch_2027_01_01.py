"""레시피를 본 뒤 '30인분 만드는 방법' — 2인분 카드가 그대로 다시 나오던 것 (2027-01-01 사용자 PDF)."""

from __future__ import annotations

import pytest

from app.services.chat import carry_dish as cd
from app.services.chat import cook_follow as cf
from app.services.recipe_chat import ai_recipe, big_batch
from app.services.recipe_chat import servings as sv
from tests.services.chat import carbonara_world as world
from tests.services.chat.test_carry_dish_2026_12_26 import md

DISH = "크로와상 샌드위치"
SANDWICH = {
    "title": "치즈 계란 크로와상 샌드위치",
    "summary": "스크램블드에그와 치즈를 끼운 샌드위치입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "크로와상", "amount": "2개"},
        {"name": "슬라이스 치즈", "amount": "2장"},
        {"name": "계란", "amount": "3개"},
        {"name": "우유", "amount": "2큰술"},
        {"name": "버터", "amount": "1작은술"},
        {"name": "소금", "amount": "약간"},
    ],
    "steps": [
        "볼에 계란 3개, 우유, 소금을 넣고 20번 정도 저어 주세요.",
        "프라이팬에 버터를 넣고 약불에서 녹여 주세요. 버터가 갈색으로 타지 않게 해 주세요.",
        "계란물을 붓고 주걱으로 저어 완전히 익혀 주세요.",
        "크로와상에 슬라이스 치즈를 1장씩 깔고, 스크램블드에그를 절반씩 올려 주세요.",
    ],
    "tools": ["볼", "프라이팬", "주걱"],
    "tips": [],
}


@pytest.fixture
def talk(sqlite_db):
    def run(*says, recipe=SANDWICH, dish=DISH):
        s, shop = world.service(sqlite_db)
        record, problems = ai_recipe.validate(recipe, dish, generated_at="2027-01-01 00:59")
        assert record, problems
        s.recipe.ai_recipes._memory[ai_recipe.recipe_id(dish)] = record
        sid, out = None, []
        for say in (f"{dish} 만드는 법", *says):
            shop.calls.clear()
            out.append(s.handle(sid, message=say))
            sid = out[-1]["session_id"]
        return out, shop, s._load(sid)[0]

    return run


def card(res):
    return next((b["data"] for b in res["blocks"] if b["type"] == "recipe_card"), None)


def amounts(res):
    return {i["name"]: i["amount"] for i in card(res)["ingredients"]}


def chips(res):
    return [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


@pytest.mark.parametrize(
    "say, n",
    [
        ("30인분 만드는 방법", 30),
        ("30인분은 어떻게 만들어?", 30),
        ("삼십인분 만드는 법", 30),
        ("서른 명 먹을 건데 만드는 법", 30),
        ("4인분 만드는 방법", 4),
        ("100인분 만드는 법", 100),
        ("크로와상 샌드위치 30인분 만드는 법", 30),
    ],
)
def test_the_open_recipe_is_shown_at_the_servings_asked(talk, say, n):
    out, shop, state = talk(say)
    c = card(out[1])
    assert shop.calls == [] and state["servings"] == n
    assert (c["title"], c["servings"], c["servings_source"]) == (SANDWICH["title"], f"{n}인분", "2인분")
    assert amounts(out[1])["크로와상"] == f"{n}개" and amounts(out[1])["소금"] == "약간"
    assert f"**{n}인분**으로 계산했어요. AI 제안 2인분" in md(out[1])


def test_the_steps_and_the_guide_go_with_the_thirty(talk):
    out, _, _ = talk("30인분 만드는 방법")
    steps = [s["text"] for s in card(out[1])["steps"]]
    assert "계란 45개" in steps[0] and "20번" in steps[0]
    assert "1장씩" in steps[3] and "1인분씩 올려" in steps[3]
    said = md(out[1])
    assert "8번(마지막은 2인분)" in said and "크로와상 4개, 슬라이스 치즈 4장, 계란 6개" in said
    assert "약 450mL" in said and "**소금**: '약간'이라" in said
    assert chips(out[1])[0] == "2인분으로 바꿔 줘"


def test_a_small_change_has_no_batch_guide(talk):
    out, _, _ = talk("30인분 만드는 방법", "4인분 만드는 방법")
    assert card(out[2])["servings"] == "4인분" and big_batch.TITLE not in md(out[2])


def test_asking_again_without_a_number_keeps_the_servings(talk):
    out, _, state = talk("30인분 만드는 방법", "만드는 법 알려줘")
    assert card(out[2])["servings"] == "30인분" and state["servings"] == 30


def test_back_to_the_recipe_servings(talk):
    out, _, state = talk("30인분 만드는 방법", "2인분 만드는 방법")
    assert card(out[2])["servings"] == "2인분" and state["servings"] is None
    assert "계란 3개" in card(out[2])["steps"][0]["text"]


@pytest.mark.parametrize("say", ["30인분으로 바꿔 줘", "30명이 먹을 거야", "30인분"])
def test_a_change_gives_the_list_and_a_way_to_the_steps(talk, say):
    out, shop, state = talk(say, "30인분 만드는 순서 보여 줘")
    assert out[1]["stage"] == "recipe_servings" and state["servings"] == 30 and shop.calls == []
    assert "계란 **45개**" in md(out[1]) and big_batch.TITLE in md(out[1])
    assert chips(out[1])[0] == "30인분 만드는 순서 보여 줘"
    assert card(out[2])["servings"] == "30인분"


def test_too_many_is_said_not_ignored(talk):
    out, _, state = talk("200인분 만드는 방법")
    assert "200인분은 한 번에 계산하지 못해요" in md(out[1]) and not state.get("servings")


def test_pieces_for_a_recipe_written_in_servings(talk):
    out, _, _ = talk("30개 만드는 방법", "30인분 만드는 방법")
    assert "**2인분** 기준" in md(out[1]) and chips(out[1]) == ["30인분 만드는 방법"]
    assert card(out[2])["servings"] == "30인분"


def test_pieces_for_a_recipe_written_in_pieces(talk):
    out, _, _ = talk("30개 만드는 방법", recipe=dict(SANDWICH, servings="10개 분량"))
    assert card(out[1])["servings"] == "30개 분량" and amounts(out[1])["계란"] == "9개"
    assert "인분" not in md(out[1]).replace("인분쯤", "")


def test_how_many_eggs_for_thirty(talk):
    out, _, state = talk("30인분이면 계란 몇 개 필요해?")
    assert "45개" in md(out[1]) and not state.get("servings")


@pytest.mark.parametrize(
    "text, n",
    [
        ("30인분 만드는 방법", 30),
        ("스무 명 먹을 레시피", 20),
        ("백이십 명 먹을 레시피", 120),
        ("네 명 레시피", 4),
        ("2인분 말고 30인분 만드는 법", 30),
        ("3~4인분 만드는 법", None),
        ("1인분씩 소분하는 법", None),
        ("이십 분 만에 만드는 법", None),
        ("만드는 법", None),
    ],
)
def test_wanted(text, n):
    assert sv.wanted(text) == n


@pytest.mark.parametrize(
    "text, want",
    [
        ("간장 1큰술과 물 200mL를 붓고", "간장 15큰술과 물 3000mL를 붓고"),
        ("치즈 1장씩 올려", "치즈 1장씩 올려"),
        ("물 1컵당 간장 1큰술을", "물 1컵당 간장 15큰술을"),
        ("계란물 3개", "계란물 3개"),
        ("물을 붓고 10분 끓여", "물을 붓고 10분 끓여"),
        ("반죽을 절반씩 넣어 볶아", "반죽을 절반씩 넣어 볶아"),
    ],
)
def test_only_total_amounts_in_a_step_grow(text, want):
    items = [{"name": n} for n in ("간장", "물", "치즈", "계란")]
    assert big_batch.step(text, items, 2, 30) == want


def test_a_source_recipe_keeps_its_own_steps(make_service):
    service = make_service()
    sid = service.handle(None, message="크림파스타 만드는 법")["session_id"]
    before = card(service.handle(sid, message="만드는 법 알려줘"))
    after = card(service.handle(sid, message="30인분 만드는 방법"))
    assert after["servings"] == "30인분" and [s["text"] for s in after["steps"]] == [s["text"] for s in before["steps"]]
    assert "순서에 적힌 양은 2인분 기준" in after["notes"][0]


def test_reading():
    assert cf.people("30명이 먹을 거야") == (30, "") and cf.people("200명이야") is None
    assert cf.pieces("30개 만드는 방법") == 30 and cf.pieces("쿠키 30개 만드는 방법") is None
    assert cd.asks("100인분 만드는 법") and not cd.asks("김치찌개 30인분 만드는 법")
