"""2026-12-14 사용자 PDF('오징어, 부침가루로 반죽을 만들고…') · GPT 검토 — 부정 조건과 조리 이력을 레시피 만들기로 보내지 않고
지금 상담(완성된 음식 보완)을 이어 간다. 답 문구보다 저장 상태·검색·레시피 생성 여부를 본다."""

from app.services.chat import cooking_tip
from app.services.recipe_chat.service import plausible_dish
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def test_negation_scope():
    assert cooking_tip.constraints("가루를 바꾸거나 재료를 더 넣고 싶지는 않아.") == {
        "keep_flour": True,
        "no_add": True,
    }
    assert cooking_tip.constraints("가루 바꾸고 싶어") == {}  # 부정 꼬리 없음 = 요청일 수 있음
    assert cooking_tip.constraints("재료를 더 넣기는 싫어") == {"no_add": True}


def test_history_is_not_inventory():
    h = cooking_tip.history("오징어, 부침가루로 반죽을 만들고, 식용유로 팬에 넉넉하게 두르고 만들었어", "해물파전")
    assert h["oil"] == "plenty" and {"오징어", "부침가루", "식용유"} <= set(h["used"]) and "만들고" not in h["used"]


def test_dish_name_validation():
    assert not plausible_dish("가루 바꾸거나") and not plausible_dish("넣고 싶지") and plausible_dish("해물파전")


def test_pdf_flow(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.")["session_id"]
    svc.handle(sid, message="이미 다 구웠어. 지금 먹으려고 해.")
    r = svc.handle(sid, message="가루를 바꾸거나 재료를 더 넣고 싶지는 않아.")
    s = flat(r["blocks"])
    assert (
        r["stage"] == "cooking_tip" and "가루도 바꾸지 않고 다른 재료도 추가하지 않는 조건" in s and "레시피" not in s
    )
    r = svc.handle(sid, message="오징어, 부침가루로 반죽을 만들고, 식용유로 팬에 넉넉하게 두르고 만들었어")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "기름 부족부터 원인으로 잡지는 않을게요" in s and "겉면" in s
    assert not any(b["type"] == "recipe_card" for b in r["blocks"])
    st = svc._load(sid)[0]
    tip = st["cook_tip"]
    assert tip["dish"] == "해물파전" and tip["state"] == "done"
    assert tip["cond"].get("keep_flour") and tip["cond"].get("no_add")
    assert tip["history"]["oil"] == "plenty" and "오징어" in tip["history"]["used"]
    assert not (st.get("dish_ctx") or {}).get("have")  # 쓴 재료를 '있음'으로 기록하지 않음
    r = svc.handle(sid, message="겉은 노릇해")
    assert "중약불" in flat(r["blocks"])
    md = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    for want in [
        "해물파전",
        "목적: 완성된 음식 보완",
        "이미 다 구움",
        "재료 추가 없음",
        "지금 가루 그대로",
        "기름 넉넉히",
    ]:
        assert want in md, want
    assert not shop.calls
