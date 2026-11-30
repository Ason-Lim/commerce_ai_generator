"""기념품 공고 사전 (2026-11-30, GPT 사전 설계) — ② 행사·대상 ① 공고 수집어·분리 문맥 ⑤ 수량 단위."""
from __future__ import annotations

from app.admin.b2b import gift_lexicon as L


def test_purposes_and_targets():
    p = L.purposes("2027년 설 임직원 선물세트 통합구매 대행", "퇴직금 규정 준수")
    assert [x["purpose"] for x in p] == ["설"] and p[0]["where"] == "공고명"            # '퇴직금'은 퇴직 목적 아님
    assert L.purposes("시설 설치 및 설계 용역") == []                                  # '설' 단독 부분일치 금지
    assert [x["purpose"] for x in L.purposes("한가위 맞이 거래처 선물")] == ["추석", "고객·거래처 감사"]
    assert [x["purpose"] for x in L.purposes("신규임용 교원 웰컴키트 제작")] == ["신규 입사·임용"]
    assert [x["purpose"] for x in L.purposes("정년퇴직자 기념품 구매")] == ["퇴직"]
    assert [x["purpose"] for x in L.purposes("입시홍보용 기념품 제작")] == ["홍보·캠페인", "입학·졸업"]     # 목적은 여러 개
    assert [t["target"] for t in L.targets("2027년 설 임직원 선물세트")] == ["임직원"]
    assert [t["target"] for t in L.targets("신입생 입학기념품")] == ["학생"]


def test_search_terms_skip_contained_words():
    t = L.search_terms()
    assert "기념품" in t and "홍보 기념품" not in t and "홍보기념품" not in t           # '기념품'이 이미 찾는다
    assert "직원 선물" in t and "임직원 선물" not in t
    assert {"판촉물", "사은품", "답례품", "웰컴키트", "굿즈", "폐쇄몰", "구매대행"} <= set(t)
    assert "선물세트" in t and "선물 세트" in t                                         # 띄어쓰기만 다르면 둘 다
    from app.admin.b2b.gift_monitor import collectors

    assert collectors.GIFT_KEYWORDS == t


def test_gift_signal_and_contexts():
    assert L.gift_signal("2027 홍보 기념품 구입")["level"] == "strong"
    assert L.gift_signal("시설 관리 용역", "참가자 기념품 제공")["level"] == "weak"     # 본문 한 번은 확정하지 않음
    assert L.gift_signal("행사 운영", "기념품 배포 · 기념품 포장")["level"] == "medium"
    assert L.gift_signal("27-29년도 복지몰 위탁운영 사업자 선정")["level"] == "strong"       # 관련 서비스
    lab = lambda t, x="": [c["label"] for c in L.contexts(t, x)]  # noqa: E731
    assert lab("2026 시민의날 현수막 및 배너 제작") == ["인쇄 홍보물"]
    assert lab("홍보 기념품 및 리플릿 제작") == []                                     # 기념품이 공고명에 있으면 기념품 공고
    assert lab("2026 과학축제 운영 대행 용역", "참가자 기념품 500개") == ["행사 용역·기념품 포함"]
    assert lab("독립운동 기념관 건립 설계") == ["기념시설"]
    assert lab("공항 기념품 판매점 임대 운영자 모집") == ["판매점·매장 임대"]
    assert "결과·취소 공고" in lab("임직원 명절선물 구매 낙찰결과")
    assert L.negatives("공동수급 불허, 샘플 불필요, 분할납품 가능") == ["공동수급 불허", "샘플 불필요", "분할납품 가능"]


def test_quantity_roles_are_not_mixed():
    t = "임직원 1,200명 대상. 상담원 2명 상주, 평가위원 5명. 상품 800개, 개별배송 800건, 연간 6회, 배송지 30곳. 평가 90점, 계약기간 3개월, 1인당 5만원"
    got = [(q["n"], q["unit"], q["role"]) for q in L.quantities(t)]
    assert got == [(1200, "명", "recipients"), (2, "명", "staff"), (5, "명", "staff"), (800, "개", "goods"),
                   (800, "건", "deliveries"), (6, "회", "times"), (30, "곳", "places")]
    assert L.quantities("총 1,200명 임직원 대상")[0]["role"] == "recipients"
    assert L.quantities("주문 300건")[0]["role"] == "orders"
    assert L.quantities("80,000 매 월(상시)") == [] and L.quantities("2인 이상 공동수급") == []      # 매월·'n인'은 수량 아님
    assert L.quantities("수건 5매 세트")[0]["role"] == "goods"


def test_monitor_and_console_use_the_lexicon():
    from app.admin.b2b import gift_keywords as K
    from app.admin.b2b import request_parser
    from app.admin.b2b.gift_monitor.checkpoints import checkpoints

    c = checkpoints("2027년 설 임직원 선물 구매", "상담원 2명 배치. 지급 대상 임직원 850명. 공동수급 불허")
    assert c["scale"] == "850명" and c["lexicon"]["negatives"] == ["공동수급 불허"]
    assert c["lexicon"]["purposes"][0]["purpose"] == "설"
    assert checkpoints("2027년 홍보기념품 구매", "식중독 환자가 10명 이상 발생하면 · 예시 50개, 100개")["scale"] is None
    r = request_parser.parse("운영 인력: 상담원 2명 상주. 직원 1,200명에게 선물 지급")
    assert r.headcount == 1200
    assert K.occasion_from(None, "노동절 기념품") == "근로자의날" and K.occasion_from(None, "설치 공사") is None
