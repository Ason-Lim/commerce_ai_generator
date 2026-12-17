"""AI 가 한 질문의 답을 먼저 읽기 (2026-12-10 사용자 PDF '처음 부터 눅눅해요' · GPT 검토 4절 시험 문장)."""

from __future__ import annotations

import json

import pytest

from app.services.chat import cooking_tip as T, name_typo, product_kind as pk

PQ = T.pending("sogginess_stage", "해물파전")


def flat(x):
    return json.dumps(x, ensure_ascii=False)


@pytest.mark.parametrize(
    "text,kind,val",
    [
        ("처음 부터 눅눅해요", "answer", "from_start"),
        ("첨부터요", "answer", "from_start"),
        ("첫 번째요", "answer", "from_start"),
        ("접시에 놓으면요", "answer", "after_plating"),
        ("가운데만 축축해", "answer", "wet_center"),
        ("둘 다요", "answer", "both"),
        ("잘 모르겠어", "unsure", None),
        ("됐고 부침가루 다시 보여줘", "new", None),
        ("2번 살래", "new", None),
    ],
)
def test_gpt_sentences(text, kind, val):
    assert T.match_answer(text, PQ) == (kind, val)


def test_from_start_asks_sizzle_then_quiet():
    blocks, nxt = T.answer_pending(PQ, "answer", "from_start")
    s = flat(blocks)
    assert "굽는 초반" in s and "지글지글" in s and nxt["id"] == "sizzle"
    blocks, nxt = T.answer_pending(nxt, *T.match_answer("한동안 조용했어", nxt))
    assert "예열" in flat(blocks) and nxt is None


def test_unsure_switches_to_easier_question():
    blocks, nxt = T.answer_pending(PQ, "unsure", None)
    assert nxt["id"] == "pan_sound" and "바삭한 소리" in flat(blocks)
    blocks, nxt = T.answer_pending(nxt, *T.match_answer("팬에선 바삭했어", nxt))
    assert "수증기" in flat(blocks)


def test_both_keeps_both():
    blocks, nxt = T.answer_pending(PQ, "answer", "both")
    s = flat(blocks)
    assert "둘 다라면" in s and "철망" in s and nxt["id"] == "sizzle"


def test_typo_never_fixes_grammar_words():
    assert name_typo.fix("처음 부터 눅눅해요", ["부사"]) is None
    assert T.state_only("처음 부터 눅눅해요") and not T.state_only("눅눅하지 않은 부침가루 추천")


def test_squid_snack_other_kind():
    g = pk.split_squid(
        [
            {"title": "더주 못생겨도 맛있다 쫄쫄이오징어 6미~14미"},
            {"title": "국내산 갑오징어 특대 사이즈"},
            {"title": "곰곰 손질 통오징어"},
        ]
    )
    assert [c["title"] for c in g["keep"]] == ["곰곰 손질 통오징어"] and len(g["snack"]) == 1 and len(g["other"]) == 1
    assert "다른 종류" in pk.note_squid(g)
    assert pk.split_squid([{"title": "국내산 갑오징어 특대"}], asked="갑오징어")["keep"]


def test_chat_flow_answer_not_search(make_service, shopping):
    svc = make_service()
    shopping.items = [
        {
            "product_name": "백설 부침가루, 1kg",
            "price": 5000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        }
    ]
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    n = len(shopping.calls)
    r = svc.handle(sid, message="해물 파전을 빠삭하게 구울려고 하는데 팁을 줘")
    assert r["stage"] == "cooking_tip"
    for msg, word in [("처음 부터 눅눅해요", "지글지글"), ("한동안 조용했어", "예열")]:
        r = svc.handle(sid, message=msg)
        assert r["stage"] == "cooking_tip" and word in flat(r["blocks"]), msg
    r = svc.handle(sid, message="너무 눅눅해")  # 질문이 끝난 뒤 상태만 말해도 검색하지 않음
    # 2026-12-14 GPT 검토: 이미 말한 증상을 다시 말하면 '모르겠다'가 아니라 기록과 잇는다
    assert r["stage"] == "cooking_tip" and "눅눅한 상황으로 이어서" in flat(r["blocks"])
    assert len(shopping.calls) == n and "부사" not in flat(r["blocks"])
    r = svc.handle(sid, message="됐고 부침가루 다시 보여줘")  # 분명한 새 요청은 전환
    assert r["stage"] != "cooking_tip" and len(shopping.calls) > n


def test_flat_answer_without_pending_still_works(make_service, shopping):
    svc = make_service()
    r = svc.handle(None, message="파전을 과자처럼 빠삭하게 구울 수 있는 팁을 주세요.")
    r2 = svc.handle(r["session_id"], message="첫 번째요")
    assert r2["stage"] == "cooking_tip" and "지글지글" in flat(r2["blocks"])


def test_have_summary_lists_all_said_items():
    from app.services.chat import dish_ctx as D

    ctx = D.add({"dish": "해물파전", "have": [], "exclude": [], "only": []}, "have", ["쪽파", "식용유"], turn=3)
    card = D.card(ctx, mode="compact")
    # 2026-12-13 GPT 검토: 현황은 준비 판단에 쓰이게 — 양을 모르면 '양 확인'
    assert card["status"][0] == {"label": "양 확인", "items": ["쪽파", "식용유"]}
    # 2026-12-16: 있음만 알고 양을 모르는 재료도 확인할 재료 — 그 줄에서 [충분해요]·[양 입력]
    assert [r["name"] for r in card["rows"]] == ["쪽파", "오징어", "새우", "부침가루", "계란", "식용유"]
    # 근거(손님이 말한 차례)가 없는 옛 기록은 '있음'으로 보이지 않는다
    old = {"dish": "해물파전", "have": ["쪽파", "식용유"], "exclude": ["새우"], "only": []}
    assert not D.card(old)["status"] and all(r["state"] == "open" for r in D.card(old)["rows"])


def test_fresh_conversation_does_not_inherit_dish_memory(make_service, shopping):
    """16:44 사용자 PDF: 새 대화 첫 답에 지난 시험의 '쪽파·식용유 있음·새우 뺌'이 보였다."""
    svc = make_service()
    shopping.items = [
        {
            "product_name": "백설 부침가루, 1kg",
            "price": 5000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        }
    ]
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    svc.handle(sid, message="새우는 빼 줘")
    svc.handle(sid, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.", fresh=True)  # 새 대화
    r = svc.handle(sid, message="함께 준비하면 좋은 재료도 보여줘.")
    card = next(b["data"] for b in r["blocks"] if b["type"] == "ingredient_actions")
    assert not card["status"] and all(x["state"] == "open" for x in card["rows"])


def test_exclude_button_message():
    from app.services.chat import dish_ctx as D

    assert D.exclude_items("새우는 빼 줘") == ["새우"] and D.exclude_items("계란은 안 넣을래") == ["계란"]
    assert D.exclude_items("새우는 빼고 오징어만 넣을래") is None


def test_bulk_kept_is_labelled():
    from app.services.chat import explain

    cards = [
        {"key": "a", "title": "백설 부침가루", "price": 5500, "mall": "쿠팡"},
        {
            "key": "b",
            "title": "큐원 참부침가루 1kg X 10봉, 1kg, 10개",
            "price": 22000,
            "mall": "쿠팡",
            "weight_g": 10000,
            "per100g": 220,
        },
    ]
    out = explain.choose(cards, ask="부침가루 추천해 줘")
    b = next(c for c in out["picks"] + out["others"] if c["key"] == "b")
    assert any("큰 포장" in (w.get("text") or "") for w in b.get("why") or [])


def test_card_buttons_round_trip(make_service, shopping):
    """재료 목록 버튼이 보내는 말이 그대로 있음·뺌으로 기록된다 (그 차례 근거와 함께)."""
    from app.services.chat import dish_ctx as D

    svc = make_service()
    shopping.items = [
        {
            "product_name": "백설 부침가루, 1kg",
            "price": 5000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        }
    ]
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    card = next(
        b["data"]
        for b in svc.handle(sid, message="함께 준비하면 좋은 재료도 보여줘.")["blocks"]
        if b["type"] == "ingredient_actions"
    )
    row = {r["name"]: r for r in card["rows"]}
    have_msg = next(a["send"] for a in row["계란"]["actions"] if a["label"] == "있어요")
    ex_msg = next(a["send"] for a in row["새우"]["actions"] if a["label"] == "빼기")
    assert have_msg == "계란은 집에 있어" and ex_msg == "새우는 빼 줘"
    n = len(shopping.calls)
    r1 = svc.handle(sid, message=have_msg)
    r2 = svc.handle(sid, message=ex_msg)
    assert r1["stage"] == "dish_have" and r2["stage"] == "dish_exclude" and len(shopping.calls) == n
    c2 = next(b["data"] for b in r2["blocks"] if b["type"] == "ingredient_actions")
    assert c2["summary"] == "양 확인 1 · 뺌 1" and "새우" not in [r["name"] for r in c2["rows"]]
    state, _, _ = svc._load(sid)
    assert D.said(state["dish_ctx"], "have") == ["계란"]


def test_gpt_next_test_unhave_and_reinclude(make_service, shopping):
    """17:20 GPT 다음 시험: '쪽파 사실 없어' → '새우도 다시 넣을래' (검색 없음 · 고친 차례도 기록)."""
    from app.services.chat import dish_ctx as D

    assert D.unhave_items("쪽파 사실 없어") == ["쪽파"] and D.reinclude_items("새우도 다시 넣을래") == ["새우"]
    svc = make_service()
    shopping.items = [
        {
            "product_name": "백설 부침가루, 1kg",
            "price": 5000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        }
    ]
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    shopping.items = [
        {
            "product_name": "곰곰 손질 통오징어 (냉동) 500g",
            "price": 9000,
            "product_url": "https://s.example.com/2",
            "platform_name": "coupang",
        }
    ]
    svc.handle(sid, message="새우는 빼고 오징어만 넣을래.")
    n = len(shopping.calls)
    r = svc.handle(sid, message="쪽파 사실 없어")
    card = next(b["data"] for b in r["blocks"] if b["type"] == "ingredient_actions")
    assert r["stage"] == "dish_fix" and {x["name"]: x["state"] for x in card["rows"]}["쪽파"] == "none"
    assert "쪽파는 없음으로 고쳤어요" in card["changed"]
    r = svc.handle(sid, message="새우도 다시 넣을래")
    card = next(b["data"] for b in r["blocks"] if b["type"] == "ingredient_actions")
    st = {g["label"]: g["items"] for g in card["status"]}
    assert "뺌" not in st and st.get("해물은") == ["오징어·새우만"] and len(shopping.calls) == n
    full = D.card(svc._load(sid)[0]["dish_ctx"])
    rows = {x["name"]: x for x in full["rows"]}
    assert full["title"] == "해물파전 준비 재료" and rows["식용유"]["label"] == "있음 · 양 미확인"
    assert [a["label"] for a in rows["오징어"]["actions"]] == ["있어요", "없어요", "상품 보기", "빼기"]
    assert [a["label"] for a in rows["오징어"]["actions"] if not a.get("more")] == ["있어요", "없어요"]  # 2026-12-16 사용자 승인
