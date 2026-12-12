"""2026-12-12 화면 개편 ① 재료 행 — 레시피 카드 재료에 부족(gap)·뺌(excluded)을 서버가 붙인다."""

from types import SimpleNamespace

from app.services.chat.service import _annotate_recipe_rows


def _turn(ings, ctx=None):
    state = {"dish_ctx": ctx} if ctx else {}
    return SimpleNamespace(state=state, blocks=[{"type": "recipe_card", "data": {"ingredients": ings}}])


def test_gap_same_unit_short_and_enough():
    t = _turn(
        [
            {"name": "돼지고기", "amount": "300g", "stock": "200g", "status": "short"},
            {"name": "양파", "amount": "100g", "stock": "150g", "status": "enough"},
        ]
    )
    _annotate_recipe_rows(t)
    rows = t.blocks[0]["data"]["ingredients"]
    assert rows[0]["gap"] == "100g"
    assert rows[1]["gap"] == "enough"


def test_gap_unit_mismatch_is_held_not_guessed():
    t = _turn([{"name": "오징어", "amount": "200g", "stock": "1마리", "status": "short"}])
    _annotate_recipe_rows(t)
    assert t.blocks[0]["data"]["ingredients"][0]["gap"] == "unknown"


def test_absent_means_whole_need_and_unanswered_is_none():
    t = _turn(
        [
            {"name": "대파", "amount": "1대", "status": "absent"},
            {"name": "마늘", "amount": "2쪽", "status": None},
        ]
    )
    _annotate_recipe_rows(t)
    rows = t.blocks[0]["data"]["ingredients"]
    assert rows[0]["gap"] == "1대"
    assert rows[1]["gap"] is None


def test_excluded_from_dish_record():
    ctx = {"dish": "김치찌개", "exclude": ["두부"], "src": {"exclude:두부": 2}}
    t = _turn([{"name": "두부(부침용)", "amount": "1/2모"}, {"name": "김치", "amount": "300g"}], ctx)
    _annotate_recipe_rows(t)
    rows = t.blocks[0]["data"]["ingredients"]
    assert rows[0]["excluded"] is True and rows[1]["excluded"] is False


# ── 화면 버튼이 보내는 말 그대로 (있어요 · 없어요 · 양 입력 · 다시 넣기) ─────────

from tests.services.chat.test_kitchen_gate_2026_12_11 import _card, _open_recipe, recipe_svc  # noqa: E402,F401


def _row(res, name):
    card = _card(res) or {}
    return next((i for i in card.get("ingredients") or [] if name in i["name"]), None)


def test_row_buttons_messages_land_in_card(recipe_svc):
    svc, _ = recipe_svc
    sid, r = _open_recipe(svc)
    card = _card(r)
    assert card is not None
    names = [i["name"] for i in card["ingredients"]]
    first = names[0]
    r = svc.handle(sid, message=f"{first} 없어요")
    row = _row(r, first) or _row(svc.handle(sid, message="레시피 다시 보여줘"), first)
    if row is not None and row.get("status") == "absent":
        assert row["gap"] == (row.get("amount") or None)
    for i in (_card(r) or {}).get("ingredients") or []:
        assert "gap" in i and "excluded" in i


def test_live_rows_follow_stock_exclude_reinclude(recipe_svc):
    svc, _ = recipe_svc
    sid, r = _open_recipe(svc)
    rid = _card(r)["recipe_id"]
    r = svc.handle(sid, message="오징어 없어요")
    rows = r["recipe_rows"]
    assert rows["recipe_id"] == rid
    assert rows["rows"]["오징어"]["status"] == "absent" and rows["rows"]["오징어"]["gap"] == "150g"
    r = svc.handle(sid, message="부침가루 100g 있어요")
    assert r["recipe_rows"]["rows"]["부침가루"]["gap"] == "50g"
    r = svc.handle(sid, message="새우 빼줘")
    assert r["recipe_rows"]["rows"]["새우"]["excluded"] is True
    r = svc.handle(sid, message="새우 다시 넣을래")
    assert r["recipe_rows"]["rows"]["새우"]["excluded"] is False
    r = svc.handle(sid, message="실파 충분해요")
    assert r["recipe_rows"]["rows"]["실파"]["status"] == "enough"


def test_no_live_rows_without_open_recipe(recipe_svc):
    svc, _ = recipe_svc
    r = svc.handle(None, message="김치찌개 재료 알려줘")
    assert "recipe_rows" not in r


# ── 2026-12-12 GPT 검토 반영 ─────────────────────────────────────


def test_bare_have_records_have_not_enough(recipe_svc):
    """'부침가루 있어'는 집에 있음 · 양 미확인 — 충분으로 보지 않고, 부족량도 계산하지 않는다."""
    svc, _ = recipe_svc
    sid, _ = _open_recipe(svc)
    r = svc.handle(sid, message="부침가루는 집에 있어")
    row = r["recipe_rows"]["rows"]["부침가루"]
    assert row["status"] == "have" and row["gap"] is None and row["stock"] is None
    assert "필요 분량 미확인" in str(r["blocks"]) and "남은 양" in str(r["blocks"])
    # 양을 말하면 그때 부족량을 계산한다
    r = svc.handle(sid, message="부침가루 100g 있어요")
    assert r["recipe_rows"]["rows"]["부침가루"]["gap"] == "50g"


def test_correction_with_jjari_updates_last_stock(recipe_svc):
    """'아니, 1kg짜리 새 봉지야' — '짜리'를 '짜다' 질문으로 읽지 않고 직전 재료 보유량을 고친다."""
    svc, _ = recipe_svc
    sid, _ = _open_recipe(svc)
    svc.handle(sid, message="부침가루 100g 있어요")
    r = svc.handle(sid, message="아니, 1kg짜리 새 봉지야")
    assert r["stage"] == "recipe_stock_saved"
    row = r["recipe_rows"]["rows"]["부침가루"]
    assert row["stock"] == "1000g" and row["gap"] == "enough"


def test_sizzle_answer_does_not_claim_pan_was_fine():
    from app.services.chat import cooking_tip

    src = open(cooking_tip.__file__, encoding="utf-8").read()
    assert "팬 온도는 괜찮았던 것 같아요" not in src
