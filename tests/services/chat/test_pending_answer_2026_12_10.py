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
    assert r["stage"] == "cooking_tip" and "어느 쪽" in flat(r["blocks"])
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

    ctx = D.add({"dish": "해물파전", "have": [], "exclude": [], "only": []}, "have", ["쪽파", "식용유"])
    md, _ = D.related_md(ctx)
    assert "있음: 쪽파 · 식용유" in md and "은(는)" not in D.have_md(ctx, ["쪽파", "식용유"])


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
