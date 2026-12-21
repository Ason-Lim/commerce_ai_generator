"""AI 추천 레시피가 직접 정리한 레시피(cook_recipebook)도 참고본으로 쓴다 (2026-12-21 사용자 요청)."""

import json

import pytest

from app.services.recipe_chat import ai_recipe as AI
from app.services.recipe_chat import reference_recipes as R
from app.services.recipe_chat.catalog_store import RecipeCatalog, StaticCatalog
from app.services.recipe_chat.service import RecipeChat


def _r(rid, name, ings, source="cook_recipebook"):
    return {
        "id": rid,
        "name": name,
        "source": source,
        "servings": "1인분",
        "tip": "약한 불에서 해요.",
        "ingredients": [{"name": i, "amount": "10g"} for i in ings],
        "steps": [{"text": "냄비에 넣고 끓여요."}],
    }


ROWS = [
    _r("c-1", "떡국", ["떡국 떡", "계란"]),
    _r("c-2", "쫄깃쫄깃 매콤한 떡볶이", ["떡볶이 떡", "고추장"]),
    _r("c-3", "라면 끓이기", ["라면", "물"]),
    _r("c-4", "참치마요 덮밥", ["참치캔", "밥"]),
    _r("c-5", "만두와 핫도그", ["만두", "핫도그"]),
    _r("c-6", "김치볶음", ["김치", "식용유"]),
    _r("p-1", "계란찜", ["계란"], source="epis"),
]
OWN = R.from_catalog(ROWS)
DRAFT = {
    "title": "떡국",
    "summary": "맑은 국물 떡국이에요.",
    "servings": "2인분",
    "ingredients": [
        {"name": "떡국 떡", "amount": "300g"},
        {"name": "계란", "amount": "1개"},
        {"name": "물", "amount": "800mL"},
    ],
    "tools": ["냄비"],
    "steps": [
        "냄비에 물을 넣고 끓여 주세요.",
        "떡국 떡을 넣고 5분 끓여 주세요.",
        "계란을 풀어 넣고 1분 더 끓여 주세요.",
    ],
    "tips": ["떡이 떠오르면 익은 거예요."],
}


def _ids(dish):
    return [r["id"] for r in R.find(dish, own=OWN)]


@pytest.mark.parametrize("dish,rid", [("떡국", "c-1"), ("떡볶이", "c-2"), ("라면", "c-3"), ("참치마요 덮밥", "c-4")])
def test_our_recipe_is_the_first_reference(dish, rid):
    assert _ids(dish)[0] == rid


def test_existing_references_stay_beside_ours():
    assert "떡국" in [r["title"] for r in R.find("떡국", own=OWN)[1:]]
    assert _ids("안동찜닭") == [r["id"] for r in R.find("안동찜닭")]


@pytest.mark.parametrize("dish", ["장어덮밥", "만두", "핫도그", "김치", "계란찜"])
def test_other_dishes_do_not_borrow_ours(dish):
    assert not [i for i in _ids(dish) if i.startswith(("c-", "p-"))]


def _ai(generator, known=True):
    ai = AI.AiRecipes(
        generator,
        model="t",
        identifier=lambda _t: {
            "known": known,
            "what": "떡을 끓인 국",
            "core_ingredients": ["떡국 떡", "계란"],
            "method": "끓이기",
        },
    )
    RecipeChat(statement_factory=str, catalog_provider=StaticCatalog(RecipeCatalog(ROWS)), ai_recipes=ai)
    return ai


def test_the_writer_gets_ours_and_the_record_names_it():
    asked = []
    record, problems = _ai(lambda t: asked.append(json.loads(t)) or DRAFT).create("떡국")
    assert not problems
    refs = next(v for k, v in asked[0].items() if k.startswith("참고 레시피"))
    assert refs[0]["요리"] == "떡국" and "오늘은 나도 요리사" in refs[0]["출처"] and "떡국 떡 10g" in refs[0]["재료"]
    cited = record["generated"]["references"][0]
    assert cited["id"] == "c-1" and cited["public"] is False


def test_stored_recipe_is_made_again_once_and_kept_when_it_fails():
    old = {"name": "떡국", "generated": {"references": [{"id": "lkk-1"}]}}
    ai = _ai(lambda _t: DRAFT)
    assert ai.needs_refresh(old)
    new = ai.refresh(old, "떡국")
    assert new is not old and not ai.needs_refresh(new)
    assert not ai.needs_refresh({"name": "두쫀쿠", "generated": {"references": []}})

    broken = _ai(lambda _t: {})
    assert broken.refresh(old, "떡국") is old and not broken.needs_refresh(old)


def test_without_a_catalogue_nothing_changes():
    assert AI.AiRecipes(None)._refs("라면") == R.find("라면")
