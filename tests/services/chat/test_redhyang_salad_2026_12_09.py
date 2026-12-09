"""2026-12-09 사용자 PDF '레드향으로 셀러드를 만들는 방법을 알려주세요. 그리고 레드향에는 어떤 소스가 어울릴까요?' + GPT 검토.

- 재료 + 샐러드처럼 조합으로 만드는 요리는 '검색 제목에서 확인된 재료는 레드향뿐'이라고 묻고 멈추지 않는다 — 제안으로 바로 만든다
- 질문이 남는 경우에도 내부 사정('검색 결과 제목에서 확인된…·AI가 짐작한…')은 말하지 않는다
- 샐러드 생성 지시: 드레싱 두 가지(분량)·먹기 직전에 조금씩·치즈 g·단정 표현 금지 — 어기면 다시 만든다
- 흔한 오타(셀러드 → 샐러드)
"""

from __future__ import annotations

from app.services.recipe_chat import cook_knowledge
from app.services.recipe_chat import service as RS
from tests.services.chat.test_recipe_discover import make_ai, md  # noqa: F401 — 픽스처

SALAD = {"title": "레드향 샐러드", "summary": "레드향을 잎채소에 올린 샐러드예요.", "servings": "2인분",
         "ingredients": [{"name": "레드향", "amount": "2개"}, {"name": "샐러드 채소", "amount": "2줌"},
                         {"name": "리코타 치즈", "amount": "60g"}, {"name": "올리브유", "amount": "1큰술"},
                         {"name": "레몬즙", "amount": "1작은술"}, {"name": "꿀", "amount": "1/2작은술"}],
         "tools": ["볼"],
         "steps": ["샐러드 채소를 씻어 물기를 충분히 빼 주세요.",
                   "레드향은 껍질을 벗겨 먹기 좋게 나눠 주세요. 흰 속껍질은 식감에 따라 떼어 내세요.",
                   "볼에 올리브유, 레몬즙, 꿀을 섞어 드레싱을 만들어 주세요.",
                   "채소에 레드향과 리코타 치즈를 올리고, 먹기 직전에 드레싱을 조금씩 넣어 버무려 주세요."],
         "tips": ["부드러운 드레싱: 무가당 플레인 요거트 3큰술 + 꿀 1/2작은술 + 소금 약간 (레몬즙은 맛보며)"]}


def test_typo_and_combo_rules():
    assert RS._TYPO.sub(lambda m: RS._TYPO_FIX[m.group(0)], "레드향으로 셀러드를 만들는 방법") == "레드향으로 샐러드를 만들는 방법"
    m = RS._COMBO.match("레드향 샐러드")
    assert m and m.group("ing") == "레드향" and m.group("kind") == "샐러드"
    assert RS._COMBO.match("두쫀쿠") is None


def test_salad_guidance_and_check():
    g = " ".join(cook_knowledge.guidance("레드향 샐러드"))
    assert "드레싱 두 가지" in g and "팁에 다른 선택으로" in g and "먹기 직전에 조금씩" in g and "가장 좋다" in g
    assert cook_knowledge.problems(SALAD, "레드향 샐러드") == []
    bad = dict(SALAD, steps=SALAD["steps"][:2], tips=[])
    assert any("드레싱" in p for p in cook_knowledge.problems(bad, "레드향 샐러드"))


def test_combo_dish_is_made_without_the_question(make_ai):  # noqa: F811
    svc, calls = make_ai(draft=SALAD, known=False, core=["레드향", "샐러드 채소"])
    res = svc.handle(None, message="레드향 샐러드 AI 제안 레시피로 만들기")
    assert res["stage"] != "recipe_ai_question"
    assert any(b["type"] == "recipe_card" for b in res["blocks"])
    text = md(res)
    assert "여쭤볼게요" not in text and "검색 결과 제목" not in text and "짐작" not in text
    assert "**레드향 샐러드** 제안 레시피예요(AI 작성 · 일반 조리 지식의 기본 조합)" in text
    assert "소스(드레싱)는 카드의 팁을 보세요" in text and "집에 있는 채소나 치즈를 알려 주시면" in text


def test_unknown_dish_question_has_no_internal_note(make_ai):  # noqa: F811
    svc, _calls = make_ai(known=False)
    res = svc.handle(None, message="두쫀쿠 AI 제안 레시피로 만들기")
    assert res["stage"] == "recipe_ai_question"
    assert "검색 결과 제목에서 확인된" not in md(res) and "AI가 짐작한" not in md(res)


def test_full_sentence_with_typo_reaches_the_salad_recipe(make_ai):  # noqa: F811
    svc, _calls = make_ai(draft=SALAD, known=False, core=["레드향", "샐러드 채소"])
    res = svc.handle(None, message="레드향으로 셀러드를 만들는 방법을 알려주세요. 그리고 레드향에는 어떤 소스가 어울릴까요?")
    assert res["stage"] != "recipe_ai_question" and "여쭤볼게요" not in md(res)
