"""2026-12-13 사용자 PDF '해물파전 2인분 준비할래' → 냉동 해물파전 상품 검색 · 다음 말 '쪽파랑 식용유는 집에 있어' 연결 실패.
표에 재료가 있는 요리를 '준비할래·만들래'라고 하면 상품을 찾지 않고 준비를 시작한다 (GPT 시험 대화표 순서)."""

from app.services.chat import dish_ctx
from tests.services.chat.test_kitchen_gate_2026_12_11 import _card, flat, recipe_svc  # noqa: F401


def test_wants_prep_words():
    for t in ["해물파전 2인분 준비할래.", "해물파전 만들래", "해물파전 2인분 만들 거야", "해물파전 준비하려고"]:
        assert dish_ctx.wants_prep(t), t
    for t in [
        "해물파전 레시피 알려줘",
        "해물파전 만드는 법",
        "해물파전 추천해 줘",
        "해물파전 바삭하게 굽는 팁",
        "해물파전 사려고",
    ]:
        assert not dish_ctx.wants_prep(t), t


def test_have_with_amount_without_particle():
    assert (
        dish_ctx.have_items("부침가루 100g 있어.") == ["부침가루"]
        and dish_ctx.have_amount("부침가루 100g 있어.") == "100g"
    )
    assert dish_ctx.have_items("쪽파 있어") is None  # 조사도 양도 없으면 예전처럼 받지 않는다


def test_gpt_dialog_table_order(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="해물파전 2인분 준비할래.")
    sid = r["session_id"]
    assert r["stage"] == "dish_start" and "해물파전 2인분**을 준비할게요" in flat(r["blocks"])
    assert any(b["type"] == "ingredient_actions" for b in r["blocks"])
    assert svc._load(sid)[0]["dish_ctx"]["servings"] == 2
    r = svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    assert r["stage"] == "dish_have" and "충분한지는 확인하지 않았어요" in flat(r["blocks"])
    r = svc.handle(sid, message="쪽파 사실 집에 없어.")
    assert r["stage"] == "dish_fix" and "사실" not in svc._load(sid)[0]["dish_ctx"]["have"]
    r = svc.handle(sid, message="부침가루 100g 있어.")
    assert r["stage"] == "dish_have" and "부침가루 100g 있음으로 기록했어요" in flat(r["blocks"])
    r = svc.handle(sid, message="아니, 1kg짜리 새 봉지야")
    assert r["stage"] == "dish_have" and "부침가루 1kg 있음으로 기록했어요" in flat(r["blocks"])
    r = svc.handle(sid, message="새우는 빼 줘.")
    assert r["stage"] == "dish_exclude"
    assert not shop.calls  # 여기까지 상품 검색 없음
    r = svc.handle(sid, message="해물파전 레시피 알려줘")  # 레시피를 열면 앞서 말한 것이 카드에
    rows = {i["name"]: i for i in _card(r)["ingredients"]}
    assert rows["부침가루"]["stock"] == "1kg" and rows["부침가루"]["gap"] == "enough"
    assert rows["실파"]["status"] == "absent" and rows["식용유"]["status"] == "have"
    assert rows["새우"]["excluded"] is True and rows["오징어"]["status"] is None
