"""같은 요리면 직접 정리한 레시피(cook_recipebook)가 먼저, 공공 레시피는 예비 후보 (2026-12-21 사용자 결정)."""

import pytest

from app.services.recipe_chat.catalog import RecipeResolver
from app.services.recipe_chat.catalog_store import RecipeCatalog, StaticCatalog, preferred_for
from app.services.recipe_chat.service import RecipeChat


def _r(rid, name, source, ings=("재료",)):
    return {
        "id": rid,
        "name": name,
        "source": source,
        "servings": "2인분",
        "ingredients": [{"name": i, "amount": "10g"} for i in ings],
        "steps": [{"text": "물에 넣고 끓여요."}],
    }


ROWS = [
    _r("epis-1", "떡국", "epis", ("떡", "소고기")),
    _r("epis-2", "맑은떡국", "epis", ("떡", "소고기")),
    _r("c-1", "떡국", "cook_recipebook", ("떡", "계란")),
    _r("epis-3", "떡볶이", "epis", ("떡", "고추장")),
    _r("c-2", "쫄깃쫄깃 매콤한 떡볶이", "cook_recipebook", ("떡", "고추장")),
    _r("c-3", "라면 끓이기", "cook_recipebook", ("라면",)),
    _r("epis-4", "해장라면", "epis", ("라면",)),
    _r("epis-5", "잡채밥", "epis", ("밥",)),
    _r("c-4", "밥 만들기", "cook_recipebook", ("쌀",)),
    _r("epis-6", "국물떡볶이", "epis", ("떡", "고추장")),
    _r("epis-8", "야채볶음", "epis", ("양파",)),
    _r("c-5", "소시지 야채볶음", "cook_recipebook", ("비엔나 소시지", "소시지", "양파")),
    _r("epis-7", "김치전", "epis", ("김치",)),
]


@pytest.fixture
def resolver():
    return RecipeResolver(StaticCatalog(RecipeCatalog(ROWS)))


@pytest.mark.parametrize(
    "say,first",
    [("떡국 만드는 법", "c-1"), ("떡볶이 레시피", "c-2"), ("라면 레시피", "c-3"), ("김치전 만드는 법", "epis-7")],
)
def test_our_recipe_comes_first(resolver, say, first):
    got = resolver.find(say)
    assert got.kind == "card" and got.recipe.recipe_id == first


def test_public_recipe_of_the_same_name_stays_as_candidate(resolver):
    assert ("epis-1", "떡국 (공공 레시피)") == resolver.find("떡국 만드는 법").alternatives[0]
    assert "epis-3" in [rid for rid, _t in resolver.find("떡볶이 레시피").alternatives]


def test_more_specific_dish_is_not_replaced(resolver):
    assert resolver.find("국물떡볶이 레시피").recipe.recipe_id == "epis-6"
    assert resolver.find("맑은떡국 레시피").recipe.recipe_id == "epis-2"


def test_same_dish_rule():
    row = _r("x", "소고기 미역국", "cook_recipebook")
    assert preferred_for(row, "미역국") and preferred_for(row, "소고기미역국") and not preferred_for(row, "국")
    assert not preferred_for(dict(row, source="epis"), "미역국")


def test_reference_names_and_opens_the_right_one(resolver):
    chat = RecipeChat(statement_factory=str, catalog_provider=resolver.provider)
    first, blocks = chat._public_reference("떡국")
    assert first.recipe_id == "c-1"
    text, chips = blocks[0]["data"]["md"], [str(x) for x in blocks[1]["data"]["items"]]
    assert "공공 레시피**" not in text and "오늘은 나도 요리사" in text and "농식품정보누리" in text
    assert any("떡국 참고 레시피 보기" in c for c in chips) and any("떡국 공공 레시피 보기" in c for c in chips)
    for say, name in (("떡국 참고 레시피 보기", "오늘은 나도 요리사"), ("떡국 공공 레시피 보기", "농식품정보누리")):
        turn = chat.handle(say, None, {}, "s", None)
        card = next(b for b in turn.blocks if b["type"] == "recipe_card")["data"]
        assert card["source"]["provider"] == name


def test_one_kind_of_the_dish_is_offered_first_but_not_forced(resolver):
    got = resolver.find("야채볶음 레시피")
    assert got.kind == "choose" and [rid for rid, _t in got.alternatives[:2]] == ["c-5", "epis-8"]


def test_reference_keeps_a_name_ending_with_a_verb(resolver):
    chat = RecipeChat(statement_factory=str, catalog_provider=resolver.provider)
    assert chat._public_reference("라면")[0].recipe_id == "c-3"


def test_public_recipes_stay_listed_below_ours(resolver):
    chat = RecipeChat(statement_factory=str, catalog_provider=resolver.provider)
    text = chat._public_reference("떡볶이")[1][0]["data"]["md"]
    assert text.index("쫄깃쫄깃 매콤한 떡볶이") < text.index("「떡볶이」")
    assert "해장라면" in chat._public_reference("라면")[1][0]["data"]["md"]
