"""2026-12-10 사용자: 고객이 축산물 이력번호를 넣고 물으면 이력 기록으로 답한다.

경우: 번호만 · 번호+질문(한우 맞아? · 횡성산이야? · 등급 · 언제 도축 · 검사 · 수입) · 묶음번호 · 번호 없이 물음(번호를 물음 →
다음 턴 번호) · 이어 묻기('등급은?') · 형식 오류 · 계란 껍데기 · 기록 없음 · 조회 불가(인증 전) · 주문번호·전화번호는 아님 ·
개인 정보(농장 경영자·소유주·농장번호) 숨김 · 업체 상품 이력번호로 산지 확인.
응답 XML은 공공데이터포털 명세(15058923)의 항목 이름으로 만든 가짜 — 실제 인증 후 한 번 호출해 구조를 다시 확인할 것.
"""

from __future__ import annotations

import pytest

from app.services.livestock import trace
from app.services.region import engine
from tests.services.chat.test_convo_ctx_2026_12_08 import BAECHU, _md, _svc

COW = "002123456789"
PIG = "170003000058"
LOT = "L01709271277007"


def _xml(items: list[dict], code="00", msg="NORMAL SERVICE.") -> str:
    body = "".join("<item>" + "".join(f"<{k}>{v}</{k}>" for k, v in it.items()) + "</item>" for it in items)
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><response><header><resultCode>{code}</resultCode><resultMsg>{msg}</resultMsg>'
        f"</header><body><items>{body}</items></body></response>"
    )


DB = {
    (COW, 1): [
        {
            "infoType": "1",
            "traceNoType": "CATTLE|CATTLE_NO",
            "cattleNo": "410" + COW,
            "birthYmd": "20240105",
            "lsTypeNm": "한우",
            "sexNm": "거세",
            "farmAddr": "강원특별자치도 횡성군 우천면 어딘가로 12",
            "farmerNm": "홍길동",
            "farmNo": "778899",
        }
    ],
    (COW, 2): [
        {"regType": "출생", "regYmd": "20240105", "farmAddr": "경상북도 경주시 안강읍 1", "farmerNm": "김철수"},
        {"regType": "양수", "regYmd": "20240720", "farmAddr": "강원특별자치도 횡성군 우천면 2", "farmerNm": "홍길동"},
    ],
    (COW, 3): [
        {
            "butcheryYmd": "20261120",
            "butcheryPlaceNm": "횡성축협 도축장",
            "gradeNm": "1++(9)",
            "insfat": "9",
            "inspectPassYn": "합격",
            "weight": "452",
        }
    ],
    (COW, 4): [{"processYmd": "20261123", "processPlaceNm": "강원 한우 가공센터"}],
    (COW, 5): [{"vaccineorder": "6차", "injectionYmd": "20260410"}],
    (COW, 7): [{"inspectDt": "20251201", "inspectYn": "음성"}],
    (PIG, 1): [{"traceNoType": "PIG|PIG_NO", "farmAddr": "충청남도 홍성군 은하면 3", "mngrNm": "이영희"}],
    (PIG, 3): [
        {
            "butcheryYmd": "20261201",
            "gradeNm": "1+",
            "butcheryPlaceNm": "홍성 도축장",
            "inspectPassYn": "Y",
            "weight": "3278",
        }
    ],
    (PIG, 4): [],
    (LOT, 8): [{"lotNo": LOT, "processYmd": "20261125", "processPlaceNm": "가공센터"}],
    (LOT, 9): [
        {
            "cattleNo": "410" + COW,
            "lsTypeNm": "한우",
            "farmAddr": "강원특별자치도 횡성군 우천면 2",
            "farmerNm": "홍길동",
            "butcheryYmd": "20261120",
            "gradeNm": "1++(9)",
            "traceNoType": "CATTLE|LOT_NO",
        },
        {
            "cattleNo": "410002999999999",
            "lsTypeNm": "한우",
            "farmAddr": "전북특별자치도 정읍시 1",
            "butcheryYmd": "20261119",
            "gradeNm": "1+",
            "traceNoType": "CATTLE|LOT_NO",
        },
    ],
}


def fake(no, op):
    return _xml(DB.get((no, op), []))


def unauthorized(no, op):
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><response><header><resultCode>99</resultCode>'
        "<resultMsg>등록되지 않은 서비스키</resultMsg></header></response>"
    )


@pytest.fixture(autouse=True)
def _clear():
    trace._CACHE.clear()
    yield
    trace._CACHE.clear()


@pytest.mark.parametrize(
    "text,no,kind",
    [
        ("002123456789", COW, "소"),
        ("0021 2345 6789 한우 맞아?", COW, "소"),
        ("이력번호 002-123-456-789", COW, "소"),
        ("410002123456789", COW, "소"),
        (PIG, PIG, "돼지"),
        ("L01709271277007 묶음이야", LOT, "묶음"),
        ("l 01709271277007", LOT, "묶음"),
    ],
)
def test_find_number(text, no, kind):
    n = trace.find_number(text)
    assert n.no == no and n.kind == kind


def test_not_a_trace_number():
    assert trace.find_number("주문번호 123456789012 배송 언제 와요?") is None
    assert trace.find_number("010-1234-5678로 연락 주세요") is None
    assert trace.find_number("이력번호 12345678901234").kind == "형식 오류"
    assert trace.find_number("계란 껍데기에 1205M3FDS2 라고 써 있어").kind == "계란 껍데기"


def test_summary_hides_private_and_shows_record():
    r = trace.handle(COW, fetch=fake)
    md = r["md"]
    assert r["kind"] == "found" and "**소 이력번호 002123456789** 기록이에요." in md
    assert (
        "**한우**(거세)로 기록돼 있어요" in md and "사육지: **강원특별자치도 횡성군**" in md and "기록된 이동 2건" in md
    )
    assert "출생 2024-01-05 · 도축 2026-11-20 (34개월령) · 포장 2026-11-23" in md and "**1++등급**(근내지방도 9)" in md
    assert "품질·안전을 저희가 보증하는 건 아니에요" in md
    for private in ("홍길동", "김철수", "778899", "우천면", "어딘가로"):
        assert private not in md and private not in str(r["record"])
    assert "API" not in md


def test_question_focus():
    md = trace.handle(f"{COW} 한우 맞아?", fetch=fake)["md"]
    assert "네, **한우**(거세)로 기록돼 있어요." in md and "등급" not in md
    yes = trace.handle(f"이 고기 {COW} 횡성산이야?", fetch=fake)["md"]
    assert "네, 기록상 마지막 사육지가 **강원특별자치도 횡성군**" in yes and "판단하지 않아요" in yes
    no = trace.handle(f"이 고기 {COW} 경주산이야?", fetch=fake)["md"]
    assert no.split("\n")[1].startswith("- 아니요, 기록상 마지막 사육지는 **강원특별자치도 횡성군**")
    gr = trace.handle(f"{COW} 등급 뭐야?", fetch=fake)["md"]
    assert "**1++등급**(근내지방도 9) · 도체중 452kg" in gr and "사육지" not in gr
    fr = trace.handle(f"{COW} 신선한 거야? 언제 잡은 거야", fetch=fake)["md"]
    assert "도축 2026-11-20" in fr and "소비기한과 보관 상태로 확인" in fr
    sf = trace.handle(f"{COW} 검사는 받았어?", fetch=fake)["md"]
    assert "도축검사 합격" in sf and "구제역 백신 6차 (2026-04-10)" in sf and "브루셀라 검사 2025-12-01 · 음성" in sf
    assert "보증하는 건 아니에요" in sf


def test_pig_and_lot():
    pg = trace.handle(f"돼지고기 이력번호 {PIG}", fetch=fake)
    assert "**돼지 이력번호 170003000058**" in pg["md"] and "충청남도 홍성군" in pg["md"] and "이영희" not in pg["md"]
    assert "3278" not in pg["md"] and "**1+등급**" in pg["md"]
    lot = trace.handle(f"{LOT} 횡성산이야?", fetch=fake)["md"]
    assert "**2개 개체**의 고기" in lot and "002999999999" in lot and "홍길동" not in lot
    assert "묶음 전체를 그 지역산으로 볼 수 없어요" in lot


def test_unavailable_not_found_and_formats():
    un = trace.handle(COW, fetch=unauthorized)
    assert un["kind"] == "unavailable" and "mtrace.go.kr" in un["md"] and "API" not in un["md"]
    nf = trace.handle("002000000001", fetch=fake)
    assert nf["kind"] == "not_found" and "다시 확인" in nf["md"]
    assert trace.handle("계란 껍데기 1205M3FDS2 조회해줘", fetch=fake)["kind"] == "egg"
    assert trace.handle("한우 이력번호로 확인하고 싶어", fetch=fake)["kind"] == "ask"
    assert trace.handle("등급은?", prev=None, fetch=fake) is None


def test_chat_flow(sqlite_db, monkeypatch):
    monkeypatch.setattr(trace, "_call", lambda no, op, fetch=None, env=None: trace._items(fake(no, op)))
    svc, shop = _svc(sqlite_db, BAECHU)
    res = svc.handle(None, message="한우 맞는지 이력 확인하고 싶어")
    sid = res["session_id"]
    assert res["stage"] == "trace_ask" and "12자리" in _md(res)
    res = svc.handle(sid, message="0021 2345 6789")
    assert res["stage"] == "trace" and "네, **한우**" in _md(res)  # 앞 턴 질문을 이어서
    res = svc.handle(sid, message="등급은 어떻게 돼?")
    assert res["stage"] == "trace" and "1++등급" in _md(res)  # 다시 조회하지 않고 기록으로
    assert shop.calls == []


def test_partner_trace_confirms_region(monkeypatch):
    monkeypatch.setattr(trace, "_call", lambda no, op, fetch=None, env=None: trace._items(fake(no, op)))
    cond = engine.product_condition("횡성 한우 추천해줘")
    card = {"title": "한우 등심 1++ 300g", "trace_no": COW, "partner": "x", "pid": "1"}
    card["trace_region"] = trace.farm_region(COW)
    assert engine.check_card(card["title"], cond, card) == (
        "확인됨",
        "축산물 이력 기록상 사육지: 강원특별자치도 횡성군",
    )
    cond2 = engine.product_condition("경주 한우 추천해줘")
    assert engine.check_card(card["title"], cond2, card)[0] == "불일치"
    assert trace.farm_region(LOT) is None  # 묶음은 사육지가 둘 — 하나로 말하지 않음
