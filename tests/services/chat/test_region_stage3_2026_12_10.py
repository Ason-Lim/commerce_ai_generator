"""2026-12-10 지역 엔진 3단계 — GPT 검토(전국·북한·옛 지명 사전, 권역 질문, 판매처 ≠ 산지, 음식 방식 이름 ≠ 원산지).

GPT가 '이렇게 되면 안 된다'고 꼽은 것: 함흥식 → 북한산 원재료 검색 · 봉화 → 경상도 상품 모두 허용 · 특산물 → 김치 필수 재료 추가.
"""

from __future__ import annotations

from app.services.chat import convo_ctx
from app.services.region import engine
from tests.services.chat.test_convo_ctx_2026_12_08 import BAECHU, _md, _svc


def test_forbidden_cases():
    # 함흥식·평양냉면 → 북한 산지 조건으로 검색하지 않는다
    for q in ("함흥식으로 할게", "함흥냉면 추천해줘", "평양냉면 찾아줘", "개성식으로 만들되 재료는 국내산으로", "개성 인삼 추천해줘"):
        assert engine.product_condition(q) is None, q
    # 봉화 → 봉화만 (경상북도·경상도 전체 허용 아님)
    cond = engine.product_condition("봉화 송이 추천해줘")
    assert cond["kind"] == "origin" and set(cond["words"]) == {"봉화", "봉화군"}
    assert engine.check_card("경북 영덕 송이 1kg", cond)[0] == "확인 필요"
    # 특산물이라고 김치 재료로 넣지 않는다
    ki = engine.answer("순창 김치 특징이 있나요?")["md"]
    assert "꼭 들어간다고 볼 수는 없어요" in ki
    # 지명이 붙은 상표·지리적 표시 이름은 산지 조건으로 읽는다
    assert engine.product_condition("횡성한우 추천해줘")["place"] == "횡성"


def test_region_groups_and_food_places():
    ch = engine.answer("충청도 특산물 알려줘")
    assert ch["kind"] == "specialty_group" and "**충청북도**" in ch["md"] and "**충청남도**" in ch["md"]
    assert "영동(포도)" in ch["md"]
    gs = engine.answer("경상도 마늘 산지 알려줘")
    assert gs["kind"] == "food_places" and "의성(경상북도) — 마늘: 지리적 표시 등록" in gs["md"]
    assert "단양" not in gs["md"] and "삼척" not in gs["md"]                       # 경상도 밖은 빼고
    assert "그 지역 상품만 좋다는 뜻은 아니고" in gs["md"]
    assert "단양(충청북도)" in engine.answer("마늘 주산지 어디야?")["md"]            # 권역 없이 물으면 전국
    multi = engine.answer("양양 송이랑 봉화 송이는 어디 거야?")
    assert "**양양군**은 강원특별자치도" in multi["md"] and "**봉화군**은 경상북도" in multi["md"]


def test_seller_location_is_not_origin():
    a = engine.answer("횡성에서 파는 한우면 횡성한우야?")
    assert a["kind"] == "seller" and "**횡성산 한우**는 달라요" in a["md"]
    assert "축산물 이력번호" in a["md"] and "지리적 표시 등록" in a["md"]
    assert "파는 것만으로 그 지역산이라고 보지는 않아요" in a["md"]


def test_north_and_old_names():
    ks = engine.answer("개성 특산물")
    assert ks["kind"] == "north" and "황해도" in ks["md"] and "고려인삼" in ks["md"]
    assert "문헌·과거 자료상 특산물" in ks["md"] and "상품으로 찾지는 않아요" in ks["md"]
    assert ks["chips"] == ["국내산 고려인삼 추천해 줘"]
    assert engine.answer("북청 사과는 함경도야?")["md"].startswith("네. **북청**은 전통적으로 함경도")
    assert engine.answer("북청 사과는 황해도야?")["md"].startswith("아니요.")
    dh = engine.answer("대홍단 감자")
    assert dh["kind"] == "north" and "양강도" in dh["md"] and "재확인 전" in dh["md"]
    py = engine.answer("평양냉면이면 북한에서 만든 거야?")
    assert py["kind"] == "dish_style" and "북한에서 만들었거나 북한산 재료를 썼다는 뜻이 아니에요" in py["md"]
    # 흔한 말과 겹치는 북한 지명은 지역으로 보지 않는다
    for q in ("개성 있는 맛 추천해줘", "만들어 해주세요", "정주행 할 때 먹을 간식", "신포시장 닭강정 추천"):
        assert not any(p.level == "북한" for m in engine.find(q) for p in m.places), q


def test_ambiguous_words():
    sd = engine.answer("송도 특산물 알려줘")
    assert sd["kind"] == "ask" and "인천 송도" in sd["md"] and "개성의 옛 지명" in sd["md"]
    assert engine.answer("개성 옛 지명 송도 특산물 알려줘")["kind"] == "north"
    bk = engine.answer("북한산 고사리 추천해줘")
    assert bk["kind"] == "ask" and "산 이름 북한산" in bk["md"]
    assert engine.answer("북한산 등산 코스 알려줘") is None
    assert engine.answer("송도에 살아요") is None


def test_cooking_with_origin_is_not_search_condition():
    assert engine.product_condition("보은 대추로 대추차 할게") is None
    assert engine.answer("보은 대추로 대추차 할게") is None
    assert convo_ctx.kimchi_intent("서산 마늘은 집에 있어", {}) == {"kind": "have", "items": ["마늘"], "origins": {"마늘": "서산"}}
    assert convo_ctx.kimchi_intent("의성산 마늘 있어", {})["origins"] == {"마늘": "의성"}


def test_kimchi_have_with_origin(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    sid = svc.handle(None, message="절임배추 20kg 사서 김장하려고 해")["session_id"]
    res = svc.handle(sid, message="서산 마늘은 집에 있어")
    md = _md(res)
    assert res["stage"] == "kimchi_have" and "마늘 서산산은 말씀하신 산지로 기억만 해 둘게요" in md
    assert "이 김치 재료 목록에 없어" not in md                                      # '서산'을 모르는 재료로 보지 않음
    cond = next(b for b in res["blocks"] if b["type"] == "conditions")
    assert any("서산 마늘 있음" in c for c in cond["data"]["items"])


def test_chat_routes_stage3(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    for q in ("평양냉면이면 북한에서 만든 거야?", "대홍단 감자", "충청도 특산물 알려줘", "횡성에서 파는 한우면 횡성한우야?"):
        res = svc.handle(None, message=q)
        assert res["stage"] == "region_info", q
    assert shop.calls == []
