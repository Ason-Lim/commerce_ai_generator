"""상품과 함께 질문 하나를 먼저 (ask_first.py) — 선물 · 여럿이 먹는 식사 · 처음 사는 식품 · '첫 번째 걸로'."""

from __future__ import annotations

import pytest

from app.services.chat import ask_first as af
from app.services.chat import idea_say
from app.services.chat.first_read import _WHO_BLANK
from app.services.chat.service import _shortlist
from app.services.chat.state_store import new_state
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


def st(food="한우", **more):
    return dict(new_state(), seen=[{"query": food, "cards": []}], **more)


def resp(stage="shopping", prices=(99700, 45800, 76900, 102000)):
    rows = [{"title": f"상품{i}", "price": p} for i, p in enumerate(prices)]
    return {"stage": stage, "blocks": [{"type": "product_list", "data": {"items": rows}}] if rows else []}


def kind(text, state=None, response=None):
    got = af.question(text, state or st(), response or resp())
    return got and got["kind"]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("한우 선물 추천해 줘", "gift_who"),
        ("한우를 선물하려고 해. 받는 분과 예산, 전달 시점을 확인해서 후보를 좁혀 줘.", "gift_who"),
        ("어버이날에 드릴 한우 선물 추천해 줘", "gift_budget"),
        ("부모님께 드릴 한우 선물 골라줘", "gift_budget"),
        ("어른께 드릴 한우 선물, 5만 원 안에서 골라줘", None),
        ("한우 선물, 묻지 말고 골라줘", None),
        ("선물 받은 한우랑 먹을 쌈채소 찾아줘", None),
        ("선물 말고 집에서 먹을 한우", None),
        ("주말에 가족이 먹을 갈비탕 추천해 줘", "people"),
        ("가족 4명이 먹을 갈비탕 추천해 줘", None),
        ("네 식구 먹을 갈비탕", None),
        ("요즘 뜨는 전복, 처음 사 보는데 어떤 걸 추천해?", "first"),
        ("처음 말한 예산으로 다시 찾아줘", None),
        ("한우 추천해 줘", None),
    ],
)
def test_question(text, want):
    assert kind(text) == want


def test_known_answers_are_not_asked_again():
    assert kind("한우 선물", st(cond_who={"who": "부모님"}, buy_conds={"budget": "5만원 이하"})) is None
    assert kind("가족이 먹을 갈비탕", st(talk_read={"people": 4})) is None
    assert kind("한우 선물", st(ask_first=["gift_who"])) is None  # 답하지 않아도 같은 질문을 되풀이하지 않는다


def test_answering_who_leads_to_budget_once():
    s = st(ask_first=["gift_who"], cond_who={"who": "직장 동료", "gift": False})
    assert kind("직장 동료에게 줄 거야", s) == "gift_budget"
    assert kind("직장 동료에게 줄 거야", dict(s, ask_first=["gift_who", "gift_budget"])) is None


def test_budget_buttons_never_point_at_nothing():
    got = af.question("부모님께 드릴 한우 선물", st(), resp(prices=(99700, 45800)))
    assert got["chips"] == ["5만원 이하", "10만원 이하", "20만원 이하"]
    assert af.question("부모님께 드릴 한우 선물", st(), resp(prices=(900000,))) is None


def test_only_with_products_and_no_open_form():
    assert kind("한우 선물 추천해 줘", response=resp(prices=())) is None
    assert kind("한우 선물 추천해 줘", response=resp(stage="shopping_hot")) is None
    form = resp()
    form["blocks"].append({"type": "clarify_form", "data": {}})
    assert kind("한우 선물 추천해 줘", response=form) is None


def test_explain_then_products():
    r = resp(stage="fr_explain", prices=())
    got = af.question("매생이가 어떤 식품인지 설명하고 처음 먹는 사람이 고르기 쉽게 알려 줘", new_state(), r)
    assert got["chips"] == ["매생이 찾아줘"]
    assert kind("전복 고르는 법 알려줘", st("전복", ask_first=["first"]), r) == "first_buy"
    assert kind("전복 고르는 법 알려줘", st("전복"), r) is None


def test_attach_puts_one_question_above_three_products():
    r = resp()
    r["blocks"].insert(0, {"type": "text", "data": {"md": "예산이 있으면", "refine": True}})
    out = af.attach(r, {"md": "누구께?", "chips": ["가"]}, _shortlist)["blocks"]
    assert [b["type"] for b in out] == ["text", "chips", "product_list", "product_list"]
    assert out[0]["data"]["md"] == "누구께?"
    assert len(out[2]["data"]["items"]) == 3 and out[3]["data"]["collapsed"]


MENU = {
    "menu_plan": {"dishes": ["버섯된장국", "버섯불고기볶음", "버섯부추무침"]},
    "dish_purchase": {"dishes": ["버섯된장국"]},
    "turns": [{"text": "버섯 메뉴 세 가지", "stage": "recipe_dish_purchase"}],
}


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("첫 번째 걸로 할게", "버섯된장국"),
        ("그럼 두 번째로", "버섯불고기볶음"),
        ("세번째 메뉴 만드는 법 알려줘", "버섯부추무침"),
        ("2번 메뉴로 할래", "버섯불고기볶음"),
        ("2번", None),
        ("네 번째", None),
        ("첫 번째 상품 살래", None),
        ("첫 번째는 빼줘", None),
        ("첫 번째 메뉴에 두부 넣어도 돼?", None),
    ],
)
def test_ordinal_menu(text, want):
    assert af.dish(text, dict(new_state(), **MENU)) == want


def test_ordinal_only_right_after_the_menu():
    assert af.dish("첫 번째 걸로 할게", dict(new_state(), **{**MENU, "turns": [{"stage": "shopping"}]})) is None


@pytest.mark.parametrize("who", ["받는 분", "드릴 분", "누구"])
def test_unknown_receiver_is_not_a_person(who):
    assert _WHO_BLANK.search(who)
    assert not _WHO_BLANK.search("부모님")


def test_abalone_is_not_boknal():
    rx = idea_say._FEST if hasattr(idea_say, "_FEST") else None
    assert rx is not None
    assert not rx.search("전복 추천해 줘")
    assert rx.search("복날 음식 추천해 줘") and rx.search("말복에 뭐 먹지")


BEEF = [_cp(f"한우 선물세트 {i}호 1kg", p, 3000 + i) for i, p in enumerate((45800, 67800, 76900, 93300, 99700))]


def test_gift_talk_end_to_end(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "한우": BEEF})
    w = World(sqlite_db)
    first = w.ask("한우 선물 추천해 줘")
    assert "누구께 드리는" in str(first) and "예산이 있으면" not in str(first)
    second = w.ask("부모님께 드릴 선물이야")
    assert "누구께 드리는" not in str(second)
