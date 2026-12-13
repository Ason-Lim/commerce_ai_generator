"""2026-12-13 사용자 PDF '지금 조건 정리해 줘' · GPT 검토 — 준비 중 긴 말·질문을 검색·새 레시피로 보내지 않고
상태 변경 · 지금 요리 재료 질문 · 하지 말라는 말로 나눠 읽는다. 답·저장 상태·검색 호출을 함께 본다."""

from app.services.chat import dish_ctx, product_compare, product_kind
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _ctx(svc, sid):
    return svc._load(sid)[0]["dish_ctx"]


def test_pdf_flow_states_and_no_search(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 2인분 준비할래.")["session_id"]
    svc.handle(sid, message="쪽파랑 식용유는 집에 있어")
    r = svc.handle(sid, message="쪽파 사실 집에 없어")
    assert "살지 뺄지는 정하지 않았어요" in flat(r["blocks"])
    r = svc.handle(sid, message="식용유는 한 병 있는데 얼마나 남았는지는 몰라")
    assert r["stage"] == "dish_update" and "남은 양은 미확인" in flat(r["blocks"])
    assert _ctx(svc, sid)["amount"]["식용유"] == "한 병"
    r = svc.handle(sid, message="식용유는 이번에 만들 만큼 충분해")
    assert r["stage"] == "dish_update" and "해물파전 2인분에 쓸 식용유는 **충분한 것으로**" in flat(r["blocks"])
    assert "식용유" in dish_ctx.said(_ctx(svc, sid), "enough")
    svc.handle(sid, message="부침가루는 100g 있어.")
    svc.handle(sid, message="아니, 부침가루는 1kg짜리 새 봉지야")
    assert _ctx(svc, sid)["amount"]["부침가루"] == "1kg"
    r = svc.handle(sid, message="오징어는 집에 없어. 그렇지만 아직 상품은 고르지 마.")
    assert r["stage"] == "dish_update" and "상품은 찾거나 고르지 않았어요" in flat(r["blocks"])
    assert "오징어" in dish_ctx.said(_ctx(svc, sid), "none")
    svc.handle(sid, message="새우는 빼 줘.")
    svc.handle(sid, message="새우도 다시 넣을래")
    r = svc.handle(sid, message="달걀은 선택 재료야? 안 넣어도 돼?")
    assert r["stage"] == "dish_update" and "선택 재료예요 — 넣지 않아도 만들 수 있어요" in flat(r["blocks"])
    assert not dish_ctx.said(_ctx(svc, sid), "exclude")  # 질문은 변경이 아니다
    r = svc.handle(sid, message="지금 조건 정리해 줘.")
    md = flat(r["blocks"])
    for want in [
        "해물파전**",
        "2인분",
        "있음: 부침가루 1kg",
        "충분: 식용유 (말씀하신 판단)",
        "없음(구매 미정): 쪽파·오징어",
        "보유 미확인: 새우",
        "선택 재료: 계란",
    ]:
        assert want in md, want
    assert not shop.calls  # 끝까지 상품 검색 없음


def test_optional_then_exclude(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전 준비할래")["session_id"]
    svc.handle(sid, message="달걀은 선택 재료야? 안 넣어도 돼?")
    r = svc.handle(sid, message="달걀은 안 넣을게")
    assert r["stage"] == "dish_exclude" and dish_ctx.said(_ctx(svc, sid), "exclude")


def test_main_ingredient_question_explains_not_excludes(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전 준비할래")["session_id"]
    r = svc.handle(sid, message="오징어 안 넣어도 돼?")
    assert r["stage"] == "dish_update" and "기본 재료예요" in flat(r["blocks"])
    assert not dish_ctx.said(_ctx(svc, sid), "exclude")


def test_explicit_search_still_searches(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 준비할래")["session_id"]
    svc.handle(sid, message="오징어는 집에 없어. 오징어 추천해 줘")
    assert shop.calls  # 손님이 찾아 달라고 했으면 찾는다


def test_bbq_squid_snack_is_not_cooking_squid():
    g = product_kind.split_squid(
        [{"title": "리프레쉬 바베큐 페스츄리 오징어 BBQ 갈비오징어"}, {"title": "국내산 손질 통 오징어 (냉동)"}]
    )
    assert [c["title"] for c in g["snack"]] == ["리프레쉬 바베큐 페스츄리 오징어 BBQ 갈비오징어"]


def test_oil_compare_unit_is_ml_even_for_messy_titles():
    cards = [{"title": "해표 콩기름 식용유"}, {"title": "대두유 18L 콩기름100% 식용유 업소용 대용량, 4.5L, 4개"}]
    assert "100ml당 가격" in str(product_compare.cta("식용유", 2, None, cards=cards))


def test_restaurant_bulk_held_even_with_few_candidates():
    from app.services.chat import explain

    cards = [
        explain.enrich({"key": k, "title": t, "price": p}, {"product_name": t, "price": p})
        for k, t, p in [("a", "해표 콩기름 식용유", 5220), ("b", "대두유 18L 콩기름100% 식용유 업소용 대용량, 4.5L, 4개", 59900)]
    ]
    got = explain.choose(cards, ask="식용유")
    assert [c["title"] for c in got["picks"]] == ["해표 콩기름 식용유"] and got["bulk_held"] == 1
