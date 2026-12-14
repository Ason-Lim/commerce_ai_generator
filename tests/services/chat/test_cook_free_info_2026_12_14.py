"""2026-12-14 사용자 PDF '지금 조건 정리해 줘'(2) · GPT 검토 — 질문을 기다린다고 모든 말을 그 답으로 읽지 않는다.
완성 상태 · 다른 질문의 답 · 앞 답 정정 · 증상 다시 말함을 먼저 가려 기록하고, '반죽' 낱말로 상품을 찾지 않는다."""

from app.services.chat import explain
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def test_pdf_flow(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.")["session_id"]
    r = svc.handle(sid, message="이미 다 구웠어.")
    assert (
        r["stage"] == "cooking_tip"
        and "지금 완성된 해물파전" in flat(r["blocks"])
        and "잘 모르겠어요" not in flat(r["blocks"])
    )
    assert svc._load(sid)[0]["cook_tip"]["state"] == "done"
    r = svc.handle(sid, message="가루는 바꾸지 않고 해결하고 싶어.")
    assert "다음에 부칠 때" in flat(r["blocks"])  # 완성 뒤 첫 요령에 한 번만 나눠 말함
    r = svc.handle(sid, message="소스 말고 굽는 방법만 알려줘.")
    assert "다음에 부칠 때" not in flat(r["blocks"])  # 같은 안내를 반복하지 않음 (2026-12-14 GPT 검토)
    svc.handle(sid, message="접시에 놓으면 더 눅눅해져.")
    svc.handle(sid, message="지금 조건 정리해 줘")
    r = svc.handle(sid, message="해물파전이 눅눅")
    assert "눅눅한 상황으로 이어서" in flat(r["blocks"]) and "잘 모르겠어요" not in flat(r["blocks"])
    r = svc.handle(sid, message="팬에 반죽을 넣자마자 바로 지글지글했어")
    assert r["stage"] == "cooking_tip" and "바로 소리가 났군요" in flat(r["blocks"])
    r = svc.handle(sid, message="아까 잘못 말했어. 반죽을 넣고 한동안 조용했어.")
    assert r["stage"] == "cooking_tip" and "판단을 바꿔 볼게요" in flat(r["blocks"]) and "예열" in flat(r["blocks"])
    assert svc._load(sid)[0]["cook_tip"]["answers"]["sizzle"] == "quiet"
    r = svc.handle(sid, message="지금 조건 정리해 줘.")
    md = flat(r["blocks"])
    for want in [
        "처음부터 눅눅",
        "가운데 축축",
        "접시에서 눅눅",
        "이미 다 구움",
        "지금 가루 그대로",
        "굽는 방법만",
        "한동안 조용",
    ]:
        assert want in md, want
    assert "마지막으로 본 상품" not in md and not any(b["type"] == "ingredient_actions" for b in r["blocks"])
    assert not shop.calls  # 끝까지 상품 검색 없음


def test_sizzle_statement_with_buy_request_still_searches(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    svc.handle(sid, message="부침가루 추천해 줘")
    assert shop.calls


def test_ea_count_is_not_priced():
    c = explain.enrich(
        {"key": "a", "title": "쌀잉어반죽5kg (3ea)", "price": 39000},
        {"product_name": "쌀잉어반죽5kg (3ea)", "price": 39000},
    )
    assert c.get("weight_g") is None
