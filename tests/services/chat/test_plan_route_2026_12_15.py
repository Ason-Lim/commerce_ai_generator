"""2026-12-15 3단계 — 계획이 경로를 고른다 (조건 정리 → 살 재료 정리 → 상품 찾기 → 조리 상담 순서로 옮김).
옮긴 목적마다: 계획 목적 = 실제 경로 · 계획이 골랐다는 표시(kitchen_last.routed) · 전에 틀리던 곳이 고쳐졌는지."""

from app.services.chat import service as S
from app.services.kitchen import plan as kplan
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _turn(svc, sid, text):
    r = svc.handle(sid, message=text)
    kl = svc._load(r["session_id"])[0].get("kitchen_last") or {}
    return r, kl


def _md(r):
    return flat([b["data"].get("md") for b in r["blocks"] if b["type"] == "text"])


def test_routed_purposes():
    assert S.PLAN_ROUTED == {"summary", "shortage_list", "product_search", "consult", "recipe"}
    assert S.PLAN_FOLLOW == {"answer", "tried", "cond", "fix"}
    assert S.PLAN_PREP == {"state_update", "ingredient_question", "prep_start", "prep_plan"}


# ── 1. 조건 정리 ──
def test_summary_closes_waiting_question(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    assert (svc._load(sid)[0].get("pending") or {}).get("kind") == "cook_q"
    r, kl = _turn(svc, sid, "지금 조건 정리해 줘")
    assert r["stage"] == "summary" and kl["routed"] == "plan" and svc._load(sid)[0].get("pending") is None
    assert "해물파전" in _md(r) and not shop.calls


# ── 2. 살 재료 정리 ──
def test_shortage_without_prep_names_dish(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="된장찌개가 너무 짜")["session_id"]
    assert not svc._load(sid)[0].get("dish_ctx")
    r, kl = _turn(svc, sid, "부족한 재료만 보여줘")
    s = _md(r)
    assert r["stage"] == "shortage" and kl["routed"] == "plan" and "어떤 요리의 재료를 볼까요" not in s
    assert "**된장찌개** 준비 기록이 아직 없어요" in s


def test_shortage_with_prep(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 2인분 준비할래")["session_id"]
    svc.handle(sid, message="오징어랑 쪽파는 집에 없어")
    r, kl = _turn(svc, sid, "부족한 재료만 다시 정리해 줘")
    assert r["stage"] == "shortage" and kl["routed"] == "plan" and "오징어" in _md(r) and not shop.calls


# ── 3. 상품 찾기 ──
def test_shortage_products_without_recipe(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 2인분 준비할래")["session_id"]
    svc.handle(sid, message="오징어랑 쪽파는 집에 없어")
    r, kl = _turn(svc, sid, "부족한 재료 상품 보여줘")
    s = _md(r)
    assert kl["routed"] == "plan" and [c[0] for c in shop.calls] == ["쪽파"]  # 전에는 '부족한'으로 검색
    assert "쪽파·오징어" in s and "찾지 않았어요" in s
    chips = [b for b in r["blocks"] if b["type"] == "chips"][-1]["data"]["items"]
    assert "오징어 추천해 줘" in chips


def test_shortage_products_nothing_missing(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 2인분 준비할래")["session_id"]
    r, _ = _turn(svc, sid, "부족한 재료 상품 보여줘")
    assert r["stage"] == "shortage" and "알려 주신 재료가 없어요" in _md(r) and not shop.calls


def test_named_product_query_without_noise_word(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 2인분 준비할래")["session_id"]
    _turn(svc, sid, "부침가루 상품 찾아줘")
    assert shop.calls[-1][0] == "부침가루"  # 전에는 '부침가루 상품'


def test_general_shopping_untouched(recipe_svc):
    svc, shop = recipe_svc
    svc.handle(None, message="부침가루 상품 찾아줘")  # 준비 기록 없음 → 옛 쇼핑 경로
    assert shop.calls[-1][0] == "부침가루 상품"


# ── 4. 조리 상담 (시작만) ──
def test_consult_start_routed(recipe_svc):
    svc, shop = recipe_svc
    for text in ["해물파전이 눅눅", "된장찌개가 너무 짜", "볶음밥이 질어"]:
        r, kl = _turn(svc, None, text)
        assert r["stage"] == "cooking_tip" and kl["routed"] == "plan", text
        assert kplan.aligned(kl["plan"], r["stage"]) is True
    assert not shop.calls


def test_consult_continuation_routed(recipe_svc):
    """이어지는 말도 계획 경로가 받는다 — 질문의 답 → 해 본 조치 → 조건·이력 → 정정 (같은 전용 처리 결과)."""
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    for text, want in [
        ("바로 지글지글했어", None),  # 질문의 답
        ("가루를 바꾸거나 재료를 더 넣고 싶지는 않아.", "가루도 바꾸지 않고"),  # 조건
        ("오징어, 부침가루로 반죽을 만들고, 식용유로 팬에 넉넉하게 두르고 만들었어", "기름 부족"),  # 이력
        ("아까 잘못 말했어. 반죽을 넣고 한동안 조용했어.", "고쳤어요"),  # 정정
        ("이미 다 구웠어", None),
        ("다시 구웠는데 겉만 딱딱해졌어", "또 권하지는 않을게요"),
    ]:  # 해 본 조치
        r, kl = _turn(svc, sid, text)
        assert r["stage"] == "cooking_tip" and kl.get("routed") in ("plan", "cook_flow"), text
        if want:
            assert want in _md(r), (text, _md(r))
    assert not shop.calls


# ── 5. 준비 재료: 재료 기록 → 재료 질문 → 준비 시작·계획 → 레시피 ──
def test_prep_dialog_all_routed(recipe_svc):
    svc, shop = recipe_svc
    sid = None
    for text, stage in [
        ("해물파전 2인분 준비할래.", "dish_start"),
        ("쪽파랑 식용유는 집에 있어.", "dish_have"),
        ("쪽파 사실 집에 없어.", "dish_fix"),
        ("새우는 빼 줘.", "dish_exclude"),
        ("달걀은 선택 재료야? 안 넣어도 돼?", "dish_update"),
    ]:
        r = svc.handle(sid, message=text)
        sid = r["session_id"]
        kl = svc._load(sid)[0]["kitchen_last"]
        assert r["stage"] == stage and kl.get("routed") == "plan", (text, r["stage"])
        assert kplan.aligned(kl["plan"], r["stage"]) is True
    assert not shop.calls


def test_plan_then_servings_then_recipe_routed(recipe_svc):
    svc, shop = recipe_svc
    r, kl = _turn(svc, None, "주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘")
    assert r["stage"] == "dish_plan" and kl["routed"] == "plan"
    r, kl = _turn(svc, r["session_id"], "2인분")
    assert r["stage"] == "recipe_guide" and kl["routed"] == "plan" and kl["plan"]["purpose"] == "recipe"
    assert not shop.calls
