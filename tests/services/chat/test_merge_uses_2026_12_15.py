"""2026-12-15 사용자 화면: '대파(국물용)'·'대파(마무리용)' — 대파는 따로 있지 않다. 한 줄로."""

from app.services.recipe_chat.ai_recipe import merge_uses


def test_merge_same_ingredient_by_use():
    rec = {"ingredients": [{"name": "무", "amount": "150g"}, {"name": "대파(국물용)", "amount": "30g"},
                           {"name": "대파(마무리용)", "amount": "20g"}, {"name": "물(국물용)", "amount": "600mL"}],
           "steps": [{"text": "대파(국물용)는 크게, 대파(마무리용)는 송송 썰어 주세요.", "image": None}],
           "tips": ["대파(마무리용)는 불을 끄고 올려 주세요."]}
    out = merge_uses(rec)
    assert [(i["name"], i["amount"]) for i in out["ingredients"]] == [("무", "150g"), ("대파", "50g"), ("물(국물용)", "600mL")]
    assert out["steps"][0]["text"] == "국물용 대파는 크게, 마무리용 대파는 송송 썰어 주세요."
    assert out["tips"] == ["마무리용 대파는 불을 끄고 올려 주세요."]


def test_different_units_are_listed_not_summed():
    rec = {"ingredients": [{"name": "간장(양념용)", "amount": "2큰술"}, {"name": "간장(국물용)", "amount": "30mL"}], "steps": []}
    assert merge_uses(rec)["ingredients"] == [{"name": "간장", "amount": "2큰술 + 30mL"}]


def test_single_use_row_untouched():
    rec = {"ingredients": [{"name": "다시마(선택)", "amount": "1장"}, {"name": "대파(고명용)", "amount": "20g"}], "steps": []}
    assert merge_uses(rec) is rec
