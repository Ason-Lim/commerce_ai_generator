"""어울리는 조합 — '무엇에 대해'와 '무엇을 알고 싶은가' 나누기 (2026-12-10 사용자 PDF 블루베리 소스 · GPT 검토)."""

from __future__ import annotations

import json

from app.services.chat import pairing as P, purpose


def flat(x):
    return json.dumps(x, ensure_ascii=False)


Q = "샐러드에 넣어서 먹을때 블루베리와 어울리는 소스는 어떤건가요?"


def test_detect_separates_topic_and_target():
    f = P.detect(Q, "냉동블루베리")
    assert f == {"target": "소스", "topic": "블루베리", "form": "냉동", "usage": "샐러드", "buy": False}
    assert P.detect("블루베리랑 어울리는 소스는?", None)["topic"] == "블루베리"
    assert P.detect("샐러드 드레싱 추천해 줘", None) is None or P.detect("샐러드 드레싱 추천해 줘", None)["target"]
    assert P.detect("냉동블루베리 2만원 안으로 추천해 줘", None) is None


def test_purpose_tips_for_frozen_berry():
    tips = purpose.tips_for("샐러드", "냉동블루베리", ["생으로 썰어 넣으니"])
    assert not any("썰어" in t and "생으로" in t for t in tips) and "해동" in " ".join(tips)


def _svc(make_service, shopping):
    svc = make_service()
    shopping.items = [
        {
            "product_name": "냉동 블루베리 세척완료 1kg 냉동과일",
            "price": 9000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        },
        {
            "product_name": "곰곰 냉동 블루베리 500g",
            "price": 13700,
            "product_url": "https://s.example.com/2",
            "platform_name": "coupang",
        },
    ]
    sid = svc.handle(None, message="냉동블루베리 2만 원 안쪽으로 추천해 줘")["session_id"]
    return svc, sid


def test_gpt_dialogue(make_service, shopping):
    svc, sid = _svc(make_service, shopping)
    n = len(shopping.calls)
    r = svc.handle(sid, message=Q)
    b = flat(r["blocks"])
    assert r["stage"] == "pairing" and len(shopping.calls) == n  # 정보 질문 — 검색 없음
    assert "레몬 오일 소스" in b and "플레인 요거트 소스" in b and "발사믹" in b and "해동" in b
    r = svc.handle(sid, message="부드러운 걸로.")
    assert r["stage"] == "pairing" and "플레인 요거트 소스" in flat(r["blocks"])
    r = svc.handle(sid, message="요거트는 없어.")
    b = flat(r["blocks"])
    assert "없다고 기록" in b and len(shopping.calls) == n  # 자동 구매·교체 없음
    r = svc.handle(sid, message="그럼 오일 소스로 할래.")
    assert "레몬 오일 소스" in flat(r["blocks"])
    r = svc.handle(sid, message="꿀 안 넣어도 돼?")
    assert "빼도 돼요" in flat(r["blocks"]) and "아직 뺀 것으로 기록하지는" in flat(r["blocks"])
    r = svc.handle(sid, message="꿀은 빼 줘.")
    assert "빼기로 했어요" in flat(r["blocks"])
    r = svc.handle(sid, message="소스만 다시 정리해 줘.")
    b = flat(r["blocks"])
    assert "레몬 오일 소스" in b and "뺀 재료: 꿀" in b and "없는 재료: 요거트" in b and "product_list" not in b
    r = svc.handle(sid, message="아까처럼 2만원 안으로.")
    assert "블루베리까지 합친" in flat(r["blocks"]) and len(shopping.calls) == n  # 모호하면 확인
    r = svc.handle(sid, message="만드는 것 말고 파는 제품 찾아줘.")
    assert len(shopping.calls) > n and shopping.calls[-1][0].startswith("레몬드레싱")  # 구매 요청 뒤에만 검색
    assert "옮기지 않았어요" in flat(r["blocks"])


def test_fresh_closes_pair_ctx(make_service, shopping):
    svc, sid = _svc(make_service, shopping)
    svc.handle(sid, message=Q)
    svc.handle(sid, message="냉동블루베리 추천해 줘", fresh=True)
    state, _, _ = svc._load(sid)
    assert not state.get("pair_ctx")
