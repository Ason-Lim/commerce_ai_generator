"""2026-12-13 GPT 검토 — 준비 시작 때 기준 배합(이미 만든 레시피가 있을 때만)으로 필요량·부족량, 팁 버튼 한 번만."""

from app.services.chat import dish_ctx
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _ia(res):
    return next(b["data"] for b in res["blocks"] if b["type"] == "ingredient_actions")


def test_no_base_no_invented_need(recipe_svc):
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전 2인분 준비할래.")
    assert "필요량은" not in r["blocks"][0]["data"]["md"]      # 없으면 지어내지도, 없는 사정을 늘어놓지도 않는다 (12-16)
    assert _ia(r)["basis"] is None and all(row["need"] is None for row in _ia(r)["rows"])
    r = svc.handle(r["session_id"], message="부침가루는 100g 있어.")
    assert "기준 레시피가 없어 충분한지는 판단하지 않았어요" in flat(r["blocks"])


def test_base_from_made_recipe_gives_need_and_gap(recipe_svc):
    svc, shop = recipe_svc
    svc.handle(None, message="해물파전 레시피 알려줘")  # AI 제안 레시피를 한 번 만들어 둔 뒤
    n = len(shop.calls)
    r = svc.handle(None, message="해물파전 4인분 준비할래.")
    sid, ia = r["session_id"], _ia(r)
    assert "AI 제안 레시피 기준 4인분" in flat(r["blocks"]) and "4인분" in ia["basis"]
    rows = {row["name"]: row for row in ia["rows"]}
    assert rows["쪽파"]["need"] == "200g" and rows["부침가루"]["need"] == "300g"  # 2인분 → 4인분 (쪽파 ↔ 실파)
    r = svc.handle(sid, message="부침가루는 100g 있어.")
    assert "필요 300g 기준으로 200g 부족해요" in flat(r["blocks"])
    assert any(
        row["name"] == "부침가루" and "200g 부족" in row["label"] for row in _ia(r)["rows"]
    )  # 방금 기록한 재료 보임
    r = svc.handle(sid, message="아니, 부침가루는 1kg짜리 새 봉지야")
    assert "기준으로 충분해요" in flat(r["blocks"]) and dish_ctx.gap_of(svc._load(sid)[0]["dish_ctx"], "부침가루") == "enough"
    r = svc.handle(sid, message="지금 조건 정리해 줘.")
    assert "부침가루 1kg (충분)" in flat(r["blocks"]) and "필요량 기준: AI 제안 레시피 4인분" in flat(r["blocks"])
    assert len(shop.calls) == n


def test_tip_button_once(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전 준비할래")["session_id"]
    r = svc.handle(sid, message="지금 조건 정리해 줘.")
    tip = _ia(r)["tip"]
    assert tip and tip not in flat([b for b in r["blocks"] if b["type"] == "chips"])
