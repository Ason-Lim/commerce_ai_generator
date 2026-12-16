"""2026-12-15 사용자 PDF('해물파전 2인분 준비' 연속 시험) · GPT 검토 — 검색을 기본값으로 쓰지 않는다."""

from app.services.chat.explain import parse_weight, weight_note
from tests.services.chat import test_kitchen_gate_2026_12_11 as KG


def _md(r):
    return " ".join(b["data"].get("md", "") or b["data"].get("changed", "") or ""
                    for b in r["blocks"] if b["type"] in ("text", "notice", "ingredient_actions"))


def test_prep_sequence_does_not_search(sqlite_db):
    svc, shop = KG.recipe_svc.__wrapped__(sqlite_db)
    sid = svc.handle(None, message="해물파전 2인분 준비할래.")["session_id"]
    svc.handle(sid, message="식용유는 이번에 만들 만큼 충분해.")
    svc.handle(sid, message="부침가루는 100g 있어.")

    def say(m):
        n = len(shop.calls)
        r = svc.handle(sid, message=m)
        return r, shop.calls[n:]

    r, calls = say("니, 부침가루는 1kg짜리 새 봉지야.")
    assert not calls and "부침가루 1kg" in _md(r)                              # '아니'의 앞 글자가 빠진 정정
    r, calls = say("4인분으로 바꿔 줘.")
    assert not calls and r["stage"] == "guard_servings" and "4인분" in _md(r)
    assert "다시 확인해 주세요" in _md(r)                                        # 2인분에 충분 ≠ 4인분에 충분
    assert svc._load(sid)[0]["dish_ctx"]["servings"] == 4
    r, calls = say("그건 빼 줘.")
    assert not calls and "아무것도 빼지 않았어요" in _md(r)
    r, calls = say("쪽파는 빼지 말고, 양만 미확인으로 둬.")
    assert not calls and r["stage"] == "guard_keep_unknown"
    r, calls = say("다시 2인분으로 할게.")
    assert not calls and svc._load(sid)[0]["dish_ctx"]["servings"] == 2
    r, calls = say("반쎄오 믹스를 같은 양으로 넣으면 돼?")
    assert not calls and r["stage"] == "guard_substitute"
    r, calls = say("상품 카드의 [이 상품으로 선택] 클릭")
    assert not calls and r["stage"] == "guard_ui"


def test_compare_within_shown_candidates(sqlite_db):
    svc, shop = KG.recipe_svc.__wrapped__(sqlite_db)
    sid = svc.handle(None, message="부침가루 추천해 줘")["session_id"]
    n = len(shop.calls)
    r = svc.handle(sid, message="용량이 확인되는 상품끼리 100g당 가격을 비교해 줘.")
    assert len(shop.calls) == n and r["stage"] == "guard_compare_seen" and "새로 찾지 않았어요" in _md(r)
    r = svc.handle(sid, message="용량 모르는 상품이 제일 싼 거야?")
    assert len(shop.calls) == n and r["stage"] == "guard_unknown_cheap"
    r = svc.handle(sid, message="방금 고른 부침가루 선택 취소해 줘.")
    assert len(shop.calls) == n and "취소할 선택이 없어요" in _md(r)
    r = svc.handle(sid, message="다른 상품으로 바꿀래")
    assert len(shop.calls) == n and r["stage"] == "guard_swap" and "교환" in _md(r)


def test_two_items_search_first_and_offer_second(sqlite_db):
    svc, shop = KG.recipe_svc.__wrapped__(sqlite_db)
    r = svc.handle(None, message="반쎄오나 오코노미야키 믹스도 보여 줘.")
    assert shop.calls and shop.calls[0][0] == "반쎄오 믹스"
    chips = [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "오코노미야키 믹스 추천해 줘" in chips


def test_second_piece_is_new_observation(sqlite_db):
    svc, _shop = KG.recipe_svc.__wrapped__(sqlite_db)
    sid = svc.handle(None, message="해물파전 2인분 만들고 있는데 처음 부터 눅눅해요.")["session_id"]
    svc.handle(sid, message="바로 지글지글했어.")
    r = svc.handle(sid, message="이번에는 두 번째 장을 부쳤는데 한동안 조용했어.")
    assert "**두 번째 장은" in _md(r) and "따로 적어 둘게요" in _md(r)
    tip = svc._load(sid)[0]["cook_tip"]
    assert tip["answers"]["sizzle"] == "sizzled"                                  # 첫 장 기록은 그대로
    assert tip["pieces"][-1] == {"n": 2, "answers": {"sizzle": "quiet"}}


def test_pack_count_and_mixed_set_weights():
    w = parse_weight("육수한포 분말 스틱형 다시팩 80포, 1개, 4g")
    assert w["weight"] is None and w["kind"] == "count_unclear"                    # 4g 이 포당인지 모름
    w = parse_weight("부침가루 1kg x 2개+튀김가루 1kg x 2개, 4kg, 1세트")
    assert w["weight"] is None and w["mixed"] == ["부침가루", "튀김가루"]
    assert weight_note("부침가루 1kg x 2개+튀김가루 1kg x 2개, 4kg, 1세트")["label"] == "여러 상품 묶음"


def test_changed_amount_shown_first_and_vague_amount_needs_check(sqlite_db):
    from app.services.chat import dish_ctx

    svc, _shop = KG.recipe_svc.__wrapped__(sqlite_db)
    sid = svc.handle(None, message="해물파전 2인분 준비할래.")["session_id"]
    svc.handle(sid, message="부침가루는 100g 있어.")
    r = svc.handle(sid, message="아니, 부침가루는 1kg짜리 새 봉지야.")
    assert _md(r).startswith("부침가루 보유량을 100g → 1kg으로 고쳤어요. 부침가루 1kg 있음으로 기록했어요")
    svc.handle(sid, message="식용유는 한 병 있는데 얼마나 남았는지는 몰라.")
    card = dish_ctx.card(svc._load(sid)[0]["dish_ctx"], mode="full")
    labels = {s["label"]: s["items"] for s in card.get("status") or []}
    assert "부침가루 1kg" in labels.get("있음", []) and any("식용유" in x for x in labels.get("양 확인", []))
