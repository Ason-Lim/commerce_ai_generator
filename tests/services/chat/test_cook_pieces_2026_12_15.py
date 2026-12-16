"""2026-12-15 GPT 검토 9문장 — 관찰 정정 → 요리 전환 → 복귀 → 두 번째 장 분리. 답 문장뿐 아니라 저장 상태와 검색 호출도 대조."""

from tests.services.chat import test_kitchen_gate_2026_12_11 as KG


def _md(r):
    return " ".join(b["data"].get("md", "") or "" for b in r["blocks"] if b["type"] in ("text", "notice"))


def test_nine_sentences(sqlite_db):
    svc, shop = KG.recipe_svc.__wrapped__(sqlite_db)

    def say(sid, m):
        n = len(shop.calls)
        r = svc.handle(sid, message=m)
        assert len(shop.calls) == n, m                                   # 아홉 문장 모두 상품을 찾지 않는다
        return r, svc._load(r["session_id"])[0].get("cook_tip") or {}

    r, tip = say(None, "해물파전 첫 번째 장을 굽는 중인데 처음부터 눅눅해.")
    sid = r["session_id"]
    assert tip["when"] == "cooking" and "지금 팬에 있는 전은" in _md(r)
    assert "다음 장은" not in _md(r) and "다음 장은" in r["blocks"][0]["data"]["more"]             # 다음 장 요령은 접어 둔다 (12-16)
    r, tip = say(sid, "반죽을 넣었을 때는 바로 지글지글했어.")
    assert tip["answers"]["sizzle"] == "sizzled" and "굽는 중인가요" not in _md(r)                  # 굽는 중을 다시 묻지 않음
    r, tip = say(sid, "아까 바로 지글지글했다고 한 건 잘못 말했어. 첫 번째 장은 한동안 조용했어.")
    assert tip["answers"]["sizzle"] == "quiet" and not tip.get("pieces")                          # 정정 — 새 장 아님
    r, tip = say(sid, "첫 번째 장에 대해 내가 말한 상태만 정리해 줘.")
    assert "처음부터 눅눅함" in _md(r) and "한동안 조용했음" in _md(r) and "고치신 순서" in _md(r)
    r, tip = say(sid, "이제 마른오징어무국 2인분 준비할래. 해물파전 기록은 남겨 둬.")
    assert r["stage"] == "dish_start" and "해물파전 기록은 남겨 두고" in _md(r) and tip["answers"]["sizzle"] == "quiet"
    r, tip = say(sid, "해물파전 조리 상담으로 돌아갈게.")
    assert r["stage"] == "cooking_tip" and "첫 번째 장" in _md(r) and "고치셨" not in _md(r)
    r, tip = say(sid, "지금 어떤 요리의 몇 번째 장 이야기를 하고 있어?")
    assert "해물파전 첫 번째 장" in _md(r)
    r, tip = say(sid, "이번에는 두 번째 장을 부쳤는데 한동안 조용했어.")
    assert tip["piece"] == 2 and [p["n"] for p in tip["pieces"]] == [1, 2]
    assert tip["pieces"][0]["answers"]["stages"] == ["from_start"]                                # 첫 장 기록 유지
    r, tip = say(sid, "첫 번째 장과 두 번째 장의 기록을 나눠서 보여 줘.")
    md = _md(r)
    assert "**첫 번째 장**" in md and "**두 번째 장**: 반죽을 넣고 한동안 조용했음" in md


def test_observation_does_not_drop_open_state_question(sqlite_db):
    """'지금도 굽는 중인가요?'에 반죽 넣을 때의 관찰로 답함 — 상태를 모를 때만 질문을 유지한다."""
    svc, _shop = KG.recipe_svc.__wrapped__(sqlite_db)
    sid = svc.handle(None, message="해물파전 부쳤는데 처음 부터 눅눅해요.")["session_id"]
    r = svc.handle(sid, message="바로 지글지글했어.")
    tip = svc._load(sid)[0]["cook_tip"]
    assert tip["answers"]["sizzle"] == "sizzled"
    if svc._load(sid)[0].get("pending", {}).get("id") == "cook_when":
        assert "굽는 중인가요" in _md(r)


def test_button_answer_then_next_piece_question(sqlite_db):
    """2026-12-16 사용자 PDF: 질문 버튼 '바로 지글지글했어' 뒤 '다음 장은 어떻게 해?'가 '다음 장' 상품 찾기로 갔다."""
    svc, shop = KG.recipe_svc.__wrapped__(sqlite_db)
    r = svc.handle(None, message="해물파전 굽는 중인데 처음부터 눅눅해.")
    sid = r["session_id"]
    ask = next(b["data"]["ask"] for b in r["blocks"] if b["type"] == "chips")
    n = len(shop.calls)
    r = svc.handle(sid, message="바로 지글지글했어", ask_ref={k: ask[k] for k in ("qid", "dish", "round")})
    assert r["stage"] == "cooking_tip"
    r = svc.handle(sid, message="다음 장은 어떻게 해?")
    assert r["stage"] == "cooking_tip" and len(shop.calls) == n and "얇게" in _md(r)
    assert svc._load(sid)[0]["cook_tip"]["answers"]["sizzle"] == "sizzled"          # 기록한 답은 그대로


def test_same_piece_is_merged_and_correction_chain_reads_once():
    """2026-12-16 사용자 PDF: 두 번째 장이 두 줄로 · '처음엔 …; 처음엔 …' 겹침."""
    from app.services.chat import cook_flow
    from app.services.chat.service import cook_piece_md

    tip = {"dish": "해물파전", "answers": {"stages": ["from_start"], "sizzle": "sizzled"},
           "corrected": [{"n": 1, "qid": "sizzle", "from": "sizzled", "to": "quiet"},
                         {"n": 1, "qid": "sizzle", "from": "quiet", "to": "sizzled"}]}
    tip = cook_flow.record(tip, 2, "stages", "wet_center")
    tip = cook_flow.record(tip, 2, "sizzle", "quiet")
    md = cook_piece_md(dict(tip, pieces=cook_flow.pieces(tip)))
    assert md.count("**두 번째 장**") == 1 and "가운데가 축축함" in md and "한동안 조용했음" in md
    assert md.count("고치신 순서") == 1
    assert "'반죽을 넣자마자 소리가 남' → '반죽을 넣고 한동안 조용했음' → '반죽을 넣자마자 소리가 남'" in md
