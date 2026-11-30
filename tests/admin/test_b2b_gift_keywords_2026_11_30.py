"""기념품 키워드 학습 ①~⑥ (2026-11-30)."""
from datetime import date

import pytest

from app.admin.b2b import gift_keywords as K


@pytest.fixture(autouse=True)
def _iso(tmp_path, monkeypatch):
    from collections import Counter

    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    K._MEMO.update(key=None, val=None)
    monkeypatch.setattr(K, "adoption", lambda: Counter())


def test_dictionary_groups_words_and_custom():
    d = K.dictionary()
    assert set(d["groups"]) == {"신선식품", "가공식품", "건강식품", "생활용품", "주방용품", "가전제품", "레포츠용품", "기타"}
    assert K.group_by_words("스탠리 보온컵 591ml") == "주방용품" and K.group_by_words("나주 신고배 7.5kg") == "신선식품"
    assert K.group_by_words("무료배송 이벤트") is None                       # '배'는 낱말 하나일 때만
    assert K.excluded("국산 참나무 장작 10kg") and not K.excluded("텀블러")
    K.add_keyword("핸드드립세트", "주방용품", ["드립포트"])
    K.add_exclude("시험지")
    assert K.group_by_words("하리오 드립포트") == "주방용품" and K.excluded("모의 시험지")
    with pytest.raises(ValueError):
        K.add_keyword("x", "없는군")


def test_refresh_demand_normalizes_by_anchor_and_seasons():
    calls = []

    def post(body):
        calls.append(body)
        names = [k["name"] for k in body["keyword"]]
        scale = 1.0 if len(calls) == 1 else 0.5                   # 둘째 요청은 값이 반으로 (상대값) → 기준 키워드로 맞춘다
        res = []
        for i, n in enumerate(names):
            v = (100 - i * 10) * scale
            res.append({"title": n, "keyword": [n], "data": [{"period": "2026-01-26", "ratio": v * 2}, {"period": "2026-11-16", "ratio": v}]})
        return {"results": res}

    r = K.refresh_demand(date(2026, 11, 30), post=post, groups=["주방용품"])
    assert r["calls"] == 3 and calls[0]["category"] == "50000008" and len(calls[0]["keyword"]) == 5
    assert calls[1]["keyword"][0]["name"] == "텀블러"                      # 기준 키워드가 매 요청에
    kw = K.demand()["주방용품"]["kw"]
    assert kw["텀블러"]["recent"] == 100 and kw["보온병"]["recent"] == 80      # 둘째 요청(×0.5)도 기준에 맞춰 되돌림 (40 × 2)
    assert kw["텀블러"]["설날"] == 200
    rk = K.ranked("주방용품", "설날")
    assert rk[0]["kw"] == "텀블러" and rk[0]["season"] == 200
    assert K.queries(["주방용품"], "설날") == ["텀블러"]


def test_queries_default_order_and_classify_cache():
    assert K.queries(["신선식품", "가전제품"]) == ["사과 선물세트", "무선청소기"]
    seen = []

    def call(system, user):
        seen.append(user)
        return {"items": [{"n": 1, "group": "가전제품", "gift": True}, {"n": 2, "group": "기타", "gift": False}]}

    got = K.classify(["샤오미 미지아 전동칫솔", "운전면허 학과 시험 대비"], call=call)
    assert got["샤오미 미지아 전동칫솔"]["group"] == "가전제품" and K.not_gift_cached("운전면허 학과 시험 대비")
    K.classify(["샤오미 미지아 전동칫솔"], call=call)
    assert len(seen) == 1                                           # 저장된 판정은 다시 묻지 않음
    from app.admin.b2b.evidence import group_of

    assert group_of("샤오미 미지아 전동칫솔") == "가전제품"


def test_labels_accuracy_and_suggestions(monkeypatch):
    K.add_label("스탠리 텀블러 591ml", "주방용품", True)
    K.add_label("박문각 운전면허 필기문제집", None, False)
    K.add_label("필립스 전동칫솔", "생활용품", True)
    a = K.accuracy()
    assert a["n"] == 3 and a["gift_acc"] == 1.0 and a["group_n"] == 2 and a["group_acc"] == 0.5
    from app.admin.b2b.models import Candidate

    cs = [Candidate(candidate_id=str(i), supplier="s", name=n, observed_date=date.today())
          for i, n in enumerate(["락앤락 텀블러 스테인리스", "써모스 텀블러 스테인리스", "캠핑 장작 참나무", "참나무 장작 박스"])]
    monkeypatch.setattr("app.admin.b2b.evidence.all_candidates", lambda: cs)
    sg = K.suggestions()
    assert "스테인리스" in sg["add"].get("주방용품", []) and "참나무" in sg["exclude"]


def test_occasion_from():
    assert K.occasion_from(None, "2027년 설 명절 임직원 선물") == "설날"
    assert K.occasion_from(None, "추석 선물세트") == "추석" and K.occasion_from(None, "창립기념품") is None


def test_adoption_counts_picked(monkeypatch):
    import importlib
    import json

    from app.admin.b2b import proposal_review

    real = importlib.reload(K).adoption           # 자동 고정(fixture)을 쓰지 않은 원래 함수
    d = proposal_review.ws_dir()
    (d / "w1.json").write_text(json.dumps({"picked": ["m1", "m2"], "manual": [{"candidate_id": "m1", "name": "스탠리 텀블러"},
                                                                              {"candidate_id": "m2", "name": "정관장 홍삼정 선물세트"}]}), encoding="utf-8")
    monkeypatch.setattr("app.admin.b2b.evidence.all_candidates", lambda: [])
    c = real()
    assert c["텀블러"] == 1 and c["홍삼"] == 1


def test_user_keywords_1130():
    """2026-11-30 사용자 키워드 — 과일 신품종·이색과일·전통 공예·사무문구·수건 꾸밈말."""
    g = K.group_by_words
    assert g("제주 애플망고 2kg") == "신선식품" and g("블랙사파이어 포도 2kg") == "신선식품" and g("알프스오토메 미니사과") == "신선식품"
    assert g("베트남 용과 5kg") == "신선식품" and g("다용도 사용과 보관") is None            # '용과'는 낱말일 때만
    assert g("자개 보석함 나전") == "기타" and g("하회탈 열쇠고리") == "기타" and g("냉장고 자석 마그넷") == "기타"
    assert g("레이저 각인 볼펜") == "기타" and g("C타입 충전케이블 1m") == "가전제품" and g("방짜유기 수저세트") == "주방용품"
    assert g("송월타월 답례품 2매") == "생활용품" and g("핸드워시 세트") == "생활용품" and g("히말라야 핑크솔트") == "가공식품"
    m = K.modifiers_in("송월타월 호텔 수건 180g 자수 인쇄 2매 세트 돌잔치 답례품")
    assert "자수 인쇄" in m["제작"] and "180g" in m["재질·스펙"] and "2매 세트" in m["포장"] and "돌잔치 답례품" in m["행사"]
    d = K.dictionary()
    assert next(x for x in d["groups"]["생활용품"] if x["kw"] == "샴푸")["cid"] == "50000002"


def test_refresh_demand_splits_categories():
    seen = []

    def post(body):
        seen.append(body["category"])
        return {"results": [{"title": k["name"], "data": [{"period": "2026-11-16", "ratio": 50}]} for k in body["keyword"]]}

    r = K.refresh_demand(date(2026, 11, 30), post=post, groups=["생활용품"])
    assert {"50000008", "50000002", "50000004", "50000001"} <= set(seen) and r["calls"] == len(seen)


def test_misclassification_exceptions_1130():
    """④ 오분류 예외 (GPT 사전 설계 6절) — 머리 명사·긴 복합어 우선, 성분·모양·증정 말은 보조."""
    from app.admin.b2b.evidence import group_of

    cases = {"비타민 볼펜 10개입": "기타", "비타민 정수필터 샤워기": "생활용품", "리얼 비타민C 아이크림 40ml": "생활용품",
             "케이크 타월 선물세트": "생활용품", "텀블러 모양 가습기": "가전제품", "천일염 치약 3종": "생활용품",
             "사과 모양 메모지": "기타", "상품권 증정 텀블러": "주방용품", "사과향 핸드크림": "생활용품",
             "한우 선물세트 보냉백 포함": "신선식품", "텀블러 증정 커피 세트": "가공식품", "홍삼정 선물세트": "건강식품",
             "필립스 전동칫솔": "가전제품", "비가림 황금향": "신선식품"}
    for name, want in cases.items():
        assert group_of(name) == want, name
    pad = K.resolve("[화장품] 붙이는 홍삼한방건강패드 20장")
    assert pad["group"] is None and "용도" in pad["check"] and group_of("인삼 홍삼 패드 찜질패드") is None
    toner = K.resolve("신도 리코 재생토너 LP4044")
    assert toner["group"] is None and "토너" in toner["check"] and K.excluded("신도 리코 재생토너 LP4044")
    assert "건강기능식품 여부" in K.resolve("정관장 홍삼정 에브리타임")["check"]          # 낱말만으로 확정하지 않음
    assert K.resolve("텀블러 모양 가습기")["why"]
