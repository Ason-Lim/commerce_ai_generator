"""2026-12-10 지역 엔진 — 사용자 PDF('경상도식 김치 소개해 주세요' · '순창 김치 특징이 있나요?') + GPT 설계 검토.

GPT 검수 대화표를 그대로 시험으로: 소속 질문 · 특산물(근거 등급) · 순창 김치 ≠ 고추장 · 동명 지역 · 흔한 말과 겹치는 지명 ·
순창식으로 할게(권역 기준이라고 밝힘) · 순창 고춧가루로 할게(그 재료 산지 조건만) · 식당 안내 안 함.
"""

from __future__ import annotations

from app.services.recipe_chat import recipe_research as rr
from app.services.region import engine
from tests.services.chat.test_convo_ctx_2026_12_08 import BAECHU, _md, _svc


def test_find_and_common_words():
    assert [m.place.name for m in engine.find("순창 고추장")] == ["순창군"]
    assert engine.find("예산이 3만원이야") == [] and engine.find("장수 비결 알려줘") == []
    assert [m.place.name for m in engine.find("예산 사과 추천")] == ["예산군"]
    assert engine.find("고성 특산물")[0].ambiguous
    assert [p.province_short for p in engine.find("경남 고성 특산물")[1].places] == ["경남"]
    assert engine.find("제주 특산물")[0].place.name == "제주시"
    assert engine.food_region_of("순창식으로 할게") == "전라도" and engine.food_region_of("봉화") == "경상도"
    assert rr.region_of("순창식으로 할게")[0] == "전라도"


def test_answers():
    assert engine.answer("순창은 전라도야?")["md"].startswith("네. **순창군**은 전북특별자치도에 속하고")
    assert engine.answer("순창은 경상도야?")["md"].startswith("아니요.")
    assert engine.answer("봉화는 경상도야?")["md"].startswith("네. **봉화군**은 경상북도")
    assert engine.answer("전북 순창 어디야?")["md"].startswith("**순창군**")
    sp = engine.answer("순창 특산물 알려줘")["md"]
    assert "고추장·전통 장류" in sp and "언론 보도" in sp and "공식 확인 전" in sp and "원산지·제조지를 확인한 건 아니라서" in sp
    assert "감홍 사과 — 품종 전문 생산단지 (공공·연구 자료" in engine.answer("문경 특산물 뭐가 유명해?")["md"]
    amb = engine.answer("고성 특산물 알려줘")
    assert amb["kind"] == "ask" and "강원 고성군" in amb["md"] and "경남 고성군" in amb["md"]
    ki = engine.answer("순창 김치 특징이 있나요?")
    assert "순창만의 김치 배합**을 확인한 공식 자료는 없어서" in ki["md"]
    assert "고추장으로 알려져 있다고 해서 김치에 그 재료가 꼭 들어간다고 볼 수는 없어요" in ki["md"]
    assert "전라도 김치" in ki["md"] and "세계김치연구소" in ki["md"] and ki["shop"] is None
    gy = engine.answer("경상도식 김치 소개해 주세요. 그리고 상품도 추천해 주세요.")
    assert "경상도 김치" in gy["md"] and gy["shop"] == "경상도식 김치"
    assert engine.answer("봉화에서 먹을 음식 알려줘")["kind"] == "dining"
    assert engine.answer("청송 사과 맛있는 거야?") is None                 # 상품 질문은 지역 답으로 가로채지 않음
    assert engine.answer("순창 고추장 추천해 줘") is None


def test_chat_routes(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    res = svc.handle(None, message="순창 김치 특징이 있나요?")
    assert res["stage"] == "region_info" and shop.calls == [] and "전라도 김치" in _md(res)
    res = svc.handle(None, message="경상도식 김치 소개해 주세요. 그리고 상품도 추천해 주세요.")
    assert res["stage"] == "shopping" and "경상도 김치" in _md(res)
    assert any("경상도식 김치" in q[0] for q in shop.calls)


def test_kimchi_style_by_county_and_origin(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    sid = svc.handle(None, message="절임배추 20kg 사서 김장하려고 해")["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message="순창식으로 할게")
    md = _md(res)
    assert res["stage"] == "kimchi_region" and len(shop.calls) == n
    assert "순창은 전라도 권역이라, 순창만의 고유 배합을 확인한 자료가 없어" in md and "**전라도식**" in md
    res = svc.handle(sid, message="순창 고춧가루로 할게")
    md = _md(res)
    assert res["stage"] == "kimchi_origin" and len(shop.calls) == n
    assert "**고춧가루**는 **순창산** 표기 상품으로 찾을게요" in md and "특산물을 재료로 더하지는 않아요" in md
    conds = next(b["data"]["items"] for b in res["blocks"] if b["type"] == "conditions")
    assert "고춧가루 순창산 표기" in conds and "전라도식" in conds
    res = svc.handle(sid, message="김치 속재료도 추천해 줘")
    assert any(q[0] == "순창 고춧가루" for q in shop.calls) and "**순창 고춧가루**로 찾았어요" in _md(res)
