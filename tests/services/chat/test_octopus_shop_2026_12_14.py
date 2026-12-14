"""2026-12-14 사용자 PDF('삶은 문어 추천해 줘') · GPT 검토 — 레시피 카드·준비 재료·채팅이 같은 재료 상태를 읽고,
상품 부탁에는 레시피 설명이 아니라 상품으로 답한다. GPT 권장 연속 시험 그대로."""

import pytest

from app.services.recipe_chat import parsing
from tests.services.chat import test_kitchen_gate_2026_12_11 as KG
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat

MUNEO = {
    "title": "문어무국",
    "summary": "무와 삶은 문어로 끓이는 맑은 국",
    "servings": "2인분",
    "ingredients": [
        {"name": "삶은 문어", "amount": "300g"},
        {"name": "무", "amount": "300g"},
        {"name": "물(국물용)", "amount": "1.2L"},
        {"name": "다시마(선택)", "amount": "1장"},
        {"name": "대파(국물용)", "amount": "30g"},
        {"name": "대파(고명용)", "amount": "20g"},
        {"name": "다진 마늘", "amount": "1큰술"},
        {"name": "국간장", "amount": "1큰술"},
        {"name": "참기름", "amount": "1작은술"},
        {"name": "소금", "amount": "약간"},
    ],
    "tools": ["냄비", "칼"],
    "steps": [
        "무는 칼로 나박하게 썰어 주세요.",
        "삶은 문어는 칼로 2cm 크기로 썰고, 대파(국물용)와 대파(고명용)는 각각 어슷하게 썰어 주세요.",
        "냄비에 참기름을 두르고 무를 넣어 중불에서 2분간 볶아 주세요.",
        "물(국물용)과 다시마(선택), 대파(국물용)를 넣고 15분간 끓여 주세요.",
        "다진 마늘, 국간장, 삶은 문어를 넣고 2~3분만 끓여 주세요. 소금으로 간을 맞추고 대파(고명용)를 올려 주세요.",
    ],
    "tips": [],
}


@pytest.fixture
def muneo_svc(sqlite_db, monkeypatch):
    from app.services.recipe_chat import ai_recipe as AI

    orig = AI.AiRecipes.__init__

    def init(self, gen, *a, identifier=None, **k):
        orig(
            self,
            lambda _t: MUNEO,
            *a,
            identifier=lambda _t: {
                "known": True,
                "what": "무와 문어로 끓이는 맑은 국",
                "core_ingredients": ["문어", "무"],
                "method": "끓이기",
            },
            **k,
        )

    monkeypatch.setattr(AI.AiRecipes, "__init__", init)
    return KG.recipe_svc.__wrapped__(sqlite_db)


def test_material_words_are_not_cooking_words():
    mats = [{"name": "삶은 문어"}, {"name": "볶은 참깨"}]
    assert parsing.is_question("삶은 문어 없어요")  # 옛 판정: '삶'을 조리 질문으로
    assert not parsing.is_question(parsing.without_materials("삶은 문어 없어요", mats))
    assert not parsing.is_cooking_question(parsing.without_materials("볶은 참깨 추천해 줘", mats), [])


def test_gpt_sequence(muneo_svc):
    svc, shop = muneo_svc
    sid = svc.handle(None, message="주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘")["session_id"]
    assert svc.handle(sid, message="2인분")["stage"] == "recipe_guide"

    r = svc.handle(sid, message="삶은 문어 없어요")  # 레시피 카드 [없어요] 버튼이 보내는 말
    assert r["stage"] == "recipe_shortage_shop" and shop.calls[-1][0] == "삶은 문어"
    st = svc._load(sid)[0]
    assert "삶은 문어" in st["dish_ctx"]["none"]  # 준비 재료 기록에도 같은 '없음'

    r = svc.handle(sid, message="부족한 재료 상품 보여줘")
    s = flat(r["blocks"])
    assert r["stage"] == "recipe_products" and "알려 주신 재료가 없어요" not in s and "삶은 문어" in s
    assert "이번 검색에서 뺐어요" in s and shop.calls[-1][0] == "삶은 문어"  # 확인 전 재료는 찾지 않음
    assert {c[0] for c in shop.calls} == {"삶은 문어"}

    r = svc.handle(sid, message="삶은 문어 추천해 줘")
    assert r["stage"] == "recipe_products" and "재료표" not in flat(r["blocks"])  # 레시피 설명이 아님

    r = svc.handle(sid, message="문어는 샀어. 400g 있어.")
    assert r["stage"] == "recipe_stock_saved" and "400g" in flat(r["blocks"])

    r = svc.handle(sid, message="부족한 재료만 다시 정리해 줘")
    s = flat(r["blocks"])
    assert r["stage"] == "shortage", r["stage"]
    assert "구매 필요**: 아직 없어요" in s and "삶은 문어 (있음 400g · 필요 300g)" in s
    assert "충분하다고 하셨어요" not in s and "대파·대파" not in s and "무·대파" in s  # 미확인은 그대로, 대파는 한 번


def test_dish_card_none_is_read_by_recipe_shortage(muneo_svc):
    """준비 재료 카드에서 '없음'(옛 경로)만 적혀 있어도 '부족한 재료 상품'이 그 재료를 찾는다 (화면과 답이 모순되지 않게)."""
    svc, shop = muneo_svc
    sid = svc.handle(None, message="문어무국 2인분 레시피 알려줘")["session_id"]
    st, rev, persist = svc._load(sid)
    st = dict(st, dish_ctx=dict(st["dish_ctx"], none=["삶은 문어"]))
    svc._try_commit(sid, st, rev, persist)
    r = svc.handle(sid, message="부족한 재료 상품 보여줘")
    assert "알려 주신 재료가 없어요" not in flat(r["blocks"]) and shop.calls and shop.calls[-1][0] == "삶은 문어"


def test_split_name_joined():
    from app.services.chat import dish_ctx

    ctx = {"dish": "문어무국", "recipe_items": ["삶은 문어", "무"], "have": [], "none": [], "exclude": []}
    assert dish_ctx.known_names(ctx, ["삶은", "문어"]) == ["삶은 문어"]
