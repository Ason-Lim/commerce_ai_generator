"""2026-12-12 화면 개편 ③ 지난 답 버튼 — 질문 표지(요리·회차·질문)를 서버가 확인한다 (GPT 검토 반영)."""

from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _ask(res):
    return next(b["data"]["ask"] for b in res["blocks"] if b["type"] == "chips" and b["data"].get("ask"))


def _ref(ask):
    return {k: ask[k] for k in ("qid", "dish", "round")}


def test_question_chips_carry_ask_ref(recipe_svc):
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전 바삭하게 굽는 팁 알려줘")
    ask = _ask(r)
    assert ask["qid"] == "sogginess_stage" and ask["dish"] == "해물파전" and ask["round"].startswith("해물파전@")
    assert "처음부터 눅눅해" in ask["answers"] and "가루는 지금 있는 걸 쓸 거야" not in ask["answers"]


def test_click_dup_change_and_stale(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="해물파전 바삭하게 굽는 팁 알려줘")
    sid, ask1 = r["session_id"], _ask(r)
    n = len(shop.calls)
    r = svc.handle(sid, message="처음부터 눅눅해", ask_ref=_ref(ask1))  # 정상 답 → 다음 질문(지글)
    assert r["stage"] == "cooking_tip"
    ask2 = _ask(r)
    assert ask2["qid"] == "sizzle" and ask2["round"] == ask1["round"]
    r = svc.handle(sid, message="처음부터 눅눅해", ask_ref=_ref(ask1))  # 같은 답 연속 클릭 → 한 번만
    assert r["stage"] == "cook_dup" and "네, " in flat(r["blocks"])   # 2026-12-14: 같은 답은 그 조건으로 이어 감
    r = svc.handle(sid, message="바로 지글지글했어", ask_ref=_ref(ask2))
    assert r["stage"] == "cooking_tip" and "괜찮았던 것 같아요" not in flat(r["blocks"])
    tip = svc._load(sid)[0]["cook_tip"]
    assert tip["answers"]["sizzle"] == "sizzled"
    # 지난 질문의 답을 바꿈 → 허용, 뒤 질문(지글) 답은 지우고 다시 판단
    r = svc.handle(sid, message="접시에 놓으면 눅눅해", ask_ref=_ref(ask1))
    assert r["stage"] == "cooking_tip" and "판단을 바꿔 볼게요" in flat(r["blocks"])
    tip = svc._load(sid)[0]["cook_tip"]
    assert tip["answers"].get("sogginess_stage") == "after_plating" and "sizzle" not in tip["answers"]
    assert tip["answers"].get("stages") == ["after_plating"]
    # 다른 회차(같은 요리 이름)의 버튼 → 반영하지 않음
    r = svc.handle(sid, message="한동안 조용했어", ask_ref=dict(_ref(ask2), round="해물파전@999"))
    assert r["stage"] == "cook_stale" and "반영하지 않았어요" in flat(r["blocks"])
    assert svc._load(sid)[0]["cook_tip"]["answers"].get("sizzle") is None
    # 다른 요리의 버튼 → 반영하지 않음
    r = svc.handle(sid, message="한동안 조용했어", ask_ref=dict(_ref(ask2), dish="김치전"))
    assert r["stage"] == "cook_stale" and "김치전" in flat(r["blocks"])
    assert len(shop.calls) == n  # 상품 검색 없음


def test_bad_ref_is_ignored(recipe_svc):
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전 바삭하게 굽는 팁 알려줘")
    r = svc.handle(r["session_id"], message="처음부터 눅눅해", ask_ref={"qid": "nope", "dish": "해물파전"})
    assert r["stage"] == "cooking_tip"  # 평소처럼 질문의 답으로 읽음
