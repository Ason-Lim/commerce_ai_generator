"""처음 만드는 레시피가 오래 걸리던 것 (2026-12-25): 멀쩡한 초안을 떨어뜨려 다시 쓰게 하지 않기, 작성 AI 의 생각 정도."""

from __future__ import annotations

import json

import pytest

from app.services.nlu.llm_client import LLMClient
from app.services.recipe_chat import ai_recipe, cook_knowledge

DRAFT = {
    "title": "김치볶음밥",
    "summary": "집에서 만드는 김치볶음밥",
    "servings": "2인분",
    "ingredients": [
        {"name": "밥", "amount": "2공기"},
        {"name": "대파", "amount": "1대"},
        {"name": "김치", "amount": "200g"},
        {"name": "식용유", "amount": "2큰술"},
    ],
    "tools": ["프라이팬", "주걱"],
    "steps": [
        "대파를 썰어 주세요.",
        "프라이팬에 식용유와 대파를 넣고 중불에서 볶아 주세요.",
        "김치와 밥을 넣고 5분 볶아 주세요.",
    ],
    "tips": ["찬밥을 쓰면 고슬고슬해요."],
}


def ok(**change) -> dict:
    record, problems = ai_recipe.validate({**DRAFT, **change}, change.get("title", "김치볶음밥"))
    assert problems == []
    return record


def test_everyday_units_and_an_unused_tool_do_not_send_the_draft_back():
    record = ok()
    assert [i["amount"] for i in record["ingredients"]][:2] == ["2공기", "1대"]
    assert record["tools"] == ["프라이팬"] and "주걱" not in record["tip"]


def test_a_tool_the_steps_use_is_added_to_the_list():
    record = ok(steps=[*DRAFT["steps"][:2], "볼에 김치를 담고 가위로 자른 뒤 밥과 함께 넣어 5분 볶아 주세요."])
    assert set(record["tools"]) == {"프라이팬", "볼", "가위"}


@pytest.mark.parametrize("tip", ["180도로 예열한 오븐을 쓰면 더 바삭해요.", "마지막에 90℃로 익혀 주세요."])
def test_a_tip_that_contradicts_the_steps_is_dropped(tip):
    assert ok(tips=[tip, DRAFT["tips"][0]])["tips"] == DRAFT["tips"]


def test_a_long_note_in_the_name_is_cut_and_the_steps_follow():
    long = "손질 새우(중하 크기, 껍질 벗긴 것)"
    record = ok(
        ingredients=[*DRAFT["ingredients"], {"name": long, "amount": "8마리"}],
        steps=[*DRAFT["steps"], f"{long}를 넣고 속까지 익혀 주세요."],
    )
    assert record["ingredients"][-1] == {"name": "손질 새우", "amount": "8마리"}
    assert record["steps"][-1]["text"] == "손질 새우를 넣고 속까지 익혀 주세요."


def test_plain_words_before_a_name_do_not_make_another_ingredient():
    def problems(name, step):
        steps = [*DRAFT["steps"], step]
        return ai_recipe.validate(
            {**DRAFT, "ingredients": [*DRAFT["ingredients"], {"name": name, "amount": "2큰술"}], "steps": steps},
            "김치볶음밥",
        )[1]

    assert problems("무가당 코코아 가루", "코코아 가루를 뿌려 주세요.") == []
    assert problems("잘 익은 묵은지", "묵은지를 썰어 넣어 주세요.") == []
    assert problems("닭볶음탕용 닭", "닭을 넣고 끓여 주세요.") == []
    assert problems("삶지 않고 쓰는 라자냐 면", "라자냐 면을 깔아 주세요.") == []
    assert problems("닭볶음탕용 닭", "고기를 넣고 끓여 주세요.")
    assert problems("라자냐 시트", "라자냐 시트를 깔아 주세요.") == []
    assert problems("무가당 코코아 가루", "설탕을 뿌려 주세요.")  # 정말 안 쓰면 그대로 돌려보낸다
    assert problems("케이크 시트", "케이크 시트를 깔아 주세요.")  # 만들어야 하는 것은 그대로


def test_loose_minced_meat_is_not_judged_as_a_patty():
    def done(name, step):
        return cook_knowledge.problems(
            {"name": name, "ingredients": [{"name": "다진 돼지고기"}], "steps": [{"text": step}]}, name
        )

    assert not done("마파두부", "다진 돼지고기를 넣고 익을 때까지 볶아 주세요.")
    assert not done("마파두부", "다진 돼지고기를 볶다가 소스를 붓고 5분 끓여 주세요.")
    assert done("마파두부", "다진 돼지고기를 넣고 볶아 주세요.")
    assert done("햄버그스테이크", "다진 돼지고기를 치대 빚고 익을 때까지 구워 주세요.")
    assert not done("햄버그스테이크", "빚은 고기를 굽고 중심이 75°C인지 확인해 주세요.")


def test_the_second_draft_starts_from_the_first_one():
    asked = []

    def writer(text):
        asked.append(json.loads(text))
        return DRAFT if len(asked) > 1 else {**DRAFT, "steps": ["볶아 주세요."]}

    record, problems = ai_recipe.AiRecipes(writer, references=lambda dish: []).create("김치볶음밥")
    assert record and problems == [] and len(asked) == 2
    assert asked[1]["이전 초안(문제만 고치고 나머지는 그대로 둔다)"]["steps"] == ["볶아 주세요."]


@pytest.mark.parametrize(
    ("effort", "sent"),
    [(None, {}), ("low", {"output_config": {"effort": "low"}}), ("off", {"thinking": {"type": "between_tools"}})],
)
def test_how_long_the_writer_thinks_is_sent_to_claude(effort, sent):
    bodies = []

    class Reply:
        def raise_for_status(self): ...

        def json(self):
            return {"content": [{"type": "text", "text": '{"a": 1}'}], "usage": {}}

    def post(url, json, **_k):
        bodies.append(json)
        return Reply()

    LLMClient("p", provider="anthropic", env={"ANTHROPIC_API_KEY": "k"}, http_post=post, effort=effort).chat_json("x")
    assert {k: v for k, v in bodies[0].items() if k in ("output_config", "thinking")} == sent


@pytest.mark.parametrize(
    ("setting", "effort"),
    [({}, "low"), ({"RECIPE_AI_EFFORT": "medium"}, "medium"), ({"RECIPE_AI_EFFORT": "default"}, None)],
)
def test_the_recipe_writer_thinks_little_unless_told_otherwise(monkeypatch, setting, effort):
    from app.services.nlu import llm_client

    seen = {}
    real = llm_client.LLMClient.__init__

    def init(self, *a, **k):
        real(self, *a, **k)
        seen[k.get("cache")] = self.effort

    monkeypatch.setattr(llm_client.LLMClient, "__init__", init)
    ai_recipe.from_env({"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k", **setting})
    assert seen["ai_recipe"] == effort and seen["ai_recipe_review"] is None
