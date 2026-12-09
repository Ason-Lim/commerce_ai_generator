"""2026-12-03 과일 모찌 유행 — 품종 답에서 만드는 법·완제품·재료로 잇고, 모찌엔 단단한 품종을 먼저."""

from __future__ import annotations

import pytest

from app.services.ai import facts
from app.services.chat.service import ChatService, dessert_use, firm_first, use_chips
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping
from tests.services.chat.test_food_knowledge import Gen

ANSWER = {
    "food": "딸기",
    "tips": ["모찌엔 단단하고 크기가 고른 중소과가 좋아요."],
    "season": "",
    "varieties": [{"name": "설향", "note": "달고 과즙이 많아요"}, {"name": "장희", "note": "길쭉하고 달아요"}, {"name": "금실", "note": "향이 좋고 달아요"}],
}


@pytest.fixture
def real_facts(monkeypatch):
    monkeypatch.setenv("VERIFIED_FACTS_FILE", str(facts.DEFAULT_FILE))


def test_use_words_and_chips():
    assert dessert_use("딸기 모찌 만들때 사용하는 딸기 품종을 알려주세요") == "모찌"
    assert dessert_use("딸기 보관법") is None
    assert use_chips("딸기", "모찌") == [
        "딸기 모찌 만드는 법",
        "딸기모찌 추천해줘",
        "찹쌀가루 추천해줘",
        "흰앙금 추천해줘",
        "옥수수전분 추천해줘",
    ]


def test_firm_varieties_first(real_facts):
    vs = [{"name": "설향"}, {"name": "장희"}, {"name": "금실"}, {"name": "매향"}]
    assert [v["name"] for v in firm_first("딸기", vs)] == ["금실", "매향", "장희", "설향"]


def test_food_answer_leads_to_recipe_products_and_ingredients(sqlite_db, real_facts):
    items = [
        {
            "product_name": "금실 딸기 500g",
            "price": 19900,
            "product_url": "https://www.coupang.com/g",
            "is_coupang": True,
        },
        {
            "product_name": "설향 딸기 500g",
            "price": 15900,
            "product_url": "https://www.coupang.com/s",
            "is_coupang": True,
        },
    ]
    svc = ChatService(
        sqlite_db,
        shopping=FakeShopping(items=items),
        recipe_chat=RecipeChat(statement_factory=str),
        food_tips=Gen(ANSWER),
        food_review=lambda c, its: [{"ok": True, "note": ""} for _ in its],
    )
    res = svc.handle(None, message="딸기 모찌 만들때 사용하는 딸기 품종을 알려주세요")
    chips = [b["data"]["items"] for b in res["blocks"] if b["type"] == "chips"]
    assert any("딸기 모찌 만드는 법" in c and "찹쌀가루 추천해줘" in c for c in chips)
    texts = "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))
    assert texts.index("**금실**") < texts.index("**설향**")  # 모찌엔 단단한 품종 먼저
    assert "과육은 조금 무른 편이에요" in texts and "g·mm⁻²" in texts  # 쉬운 말 + 작은 근거 줄
