"""2026-12-14 사용자 PDF '지금 먹을 국을 어떻게 하면 좋을까?' · GPT 검토 —
해물파전 상담 뒤 '마른오징어무국을 만들었는데 눅눅해'로 요리가 바뀌면 새 요리로 상담하고,
'이미 다 끓였어'·'지금 먹을 국을…'을 상품 검색('이미 끓였어'·'지금')으로 보내지 않는다. 답은 새 정보를 받아 이어 간다."""

from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _pajeon(svc):
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.")["session_id"]
    for m in [
        "이미 다 구웠어.",
        "가루는 바꾸지 않고 해결하고 싶어.",
        "접시에 놓으면 더 눅눅해져.",
        "바로 지글지글했어",
    ]:
        svc.handle(sid, message=m)
    return sid


def test_switch_to_soup_and_done(recipe_svc):
    svc, shop = recipe_svc
    sid = _pajeon(svc)
    r = svc.handle(sid, message="마른오징어무국을 만들었는데 눅눅해")
    s = flat(r["blocks"])
    assert "이번에는 **마른오징어무국** 이야기군요" in s and "해물파전" not in s and "무가 너무 물러졌다" in s
    r = svc.handle(sid, message="무가 너무 물러졌다는 뜻이야.")
    assert "무의 식감" in flat(r["blocks"]) and "해물파전" not in flat(r["blocks"])
    r = svc.handle(sid, message="이미 다 끓였어.")
    assert r["stage"] == "cooking_tip" and "지금 먹을 국" in flat(r["blocks"])
    assert svc._load(sid)[0]["cook_note"]["state"] == "done"
    r = svc.handle(sid, message="지금 먹을 국을 어떻게 하면 좋을까?")
    assert r["stage"] == "cooking_tip" and "짧게" in flat(r["blocks"]) and "다음번 조리" in flat(r["blocks"])
    assert not shop.calls


def test_pan_wording_is_natural(recipe_svc):
    svc, _ = recipe_svc
    sid = _pajeon(svc)
    r = svc.handle(sid, message="팬에 반죽을 넣자마자 바로 지글지글했어.")
    s = flat(r["blocks"])
    assert "소리가 났던 조건으로 볼게요" in s and "(으)로" not in s and "다시 반영하지 않았어요" not in s
    r = svc.handle(sid, message="아까 잘못 말했어. 반죽을 넣고 한동안 조용했어.")
    s = flat(r["blocks"])
    assert "반죽을 넣고 한동안 소리가 없었던 것**으로 고쳤어요" in s and "(이)라고" not in s
    assert "상품은 찾지 않았어요" not in s and "조리 팁만 드렸어요" not in s


def test_done_answer_does_not_ask_next_time_question(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.")["session_id"]
    r = svc.handle(sid, message="이미 다 구웠어.")
    s = flat(r["blocks"])
    assert "지금 있는 전은" in s and "다음 장을 위해" not in s and "해물을 많이 넣었나요" not in s


def test_time_word_query_is_not_searched(recipe_svc):
    from app.services.chat.service import _not_a_product

    assert _not_a_product("지금") and _not_a_product("이미 끓였어") and not _not_a_product("지금 사과")
