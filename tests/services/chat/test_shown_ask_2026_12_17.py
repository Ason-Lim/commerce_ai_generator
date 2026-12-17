"""2026-12-17 사용자 PDF 3개 — 보여 준 상품을 두고 한 말을 '추천한'·'모른다고'·'가격'·'양념'으로 새로 검색했다."""

from __future__ import annotations

import pytest

from app.services.chat import followup, shown_ask
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md, titles
from tests.services.chat.test_shop_ask_2026_12_16 import chips, svc

SUJEBI = [
    _cp("한칼식품 찐멸치수제비 밀키트 1인분", 6900, 1),
    _cp("프레시밀 감자수제비 밀키트 2~3인분", 9900, 2),
    _cp("마녀바스켓 떼어먹는 엄마손수제비 밀키트(1인분), 173g, 10개", 14690, 3),
]
GALBI = [
    _cp("삼형제갈비 LA갈비 (기름제거) 초이스등급, 1kg, 1개", 29900, 1),
    _cp("임성근 LA갈비 400g * 10팩", 25200, 2),
    _cp("일품나라 LA갈비 호주산, 1kg, 1개", 33400, 3),
]
GALBI_MIX = [*GALBI, _cp("명가 양념 LA갈비 1kg", 31000, 4), _cp("미국산 LA 생갈비 1kg", 32000, 5)]
HANWOO = [
    _cp("농협안심한우 숙성등심 1등급 구이용 (냉장)", 17680, 1),
    _cp("무항생제 인증 한우 등심 1++등급 (7) 구이용 (냉장), 4개, 200g", 112600, 2),
]


def start(db, first, query, items):
    # 시험에는 낱말 추출 AI 가 없어 첫 낱말로도 찾는다
    s, shop = svc(db, {query: items, query.split()[0]: items})
    r = s.handle(None, message=first)
    assert titles(r), md(r)
    return s, shop, r["session_id"], len(shop.calls)


def test_sujebi_pdf(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "수제비 밀키트 추천해 줘", "수제비 밀키트", SUJEBI)
    r = s.handle(sid, message="추천한 거 중에서 가장 매운 거랑 순한 거 알려줘\\")
    assert "모르겠어요" in md(r) and "찐멸치수제비" in md(r) and "고춧가루" in md(r)
    r = s.handle(sid, message="매운 정도가 확인 안 되면 추측하지 말고 모른다고 해")
    assert "추측하지 않고" in md(r) and "모르겠어요" in md(r) and not titles(r)
    r = s.handle(sid, message="그중에서 가격 낮은 순으로 다시 정렬해 줘")
    assert r["stage"] == "shopping_followup"
    assert [t[:4] for t in titles(r)] == ["한칼식품", "프레시밀", "마녀바스"]
    assert len(shop.calls) == n  # 세 번 모두 새로 찾지 않는다


def test_galbi_pdf_without_marks(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "LA갈비 추천해 줘", "LA갈비", GALBI)
    r = s.handle(sid, message="추천한 제품 중에 양념이 포함된 거랑 생갈비 비율이 어떻게 돼?")
    assert "모르겠어요" in md(r) and "양념육" in md(r)
    r = s.handle(sid, message="양념이 포함된 것만 다시 보여줘")
    assert "표기가 있는 상품은 없어요" in md(r) and not titles(r) and "양념 LA갈비 추천해 줘" in chips(r)
    r = s.handle(sid, message="쿠팡이랑 다른 쇼핑몰 가격도 비교해 줄 수 있어?")
    assert "쿠팡 상품만" in md(r) and "일반 정보" not in md(r)
    assert len(shop.calls) == n


def test_galbi_with_marks(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "LA갈비 추천해 줘", "LA갈비", GALBI_MIX)
    m = md(s.handle(sid, message="추천한 제품 중에 양념이 포함된 거랑 생갈비 비율이 어떻게 돼?"))
    assert "**양념** 표기 1개" in m and "**양념 안 함** 표기 1개" in m and "**모름** 3개" in m
    r = s.handle(sid, message="양념이 포함된 것만 다시 보여줘")
    assert titles(r) == ["명가 양념 LA갈비 1kg"] and len(shop.calls) == n


def test_hanwoo_trace_pdf(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "한우 등심 추천해 줘", "한우 등심", HANWOO)
    r = s.handle(sid, message="첫번째 히로우 상품 카드에 있는 상품에서 축산물 이력번호를 조사해 주실 수 있나요?")
    assert "①" in md(r) and "지금 확인할 수 없어요" in md(r) and "사기 전에는" in md(r)
    first = md(r)
    r = s.handle(sid, message="아직 구매하지 않아서 이력번호가 없어요")
    assert "괜찮아요" in md(r) and md(r) != first and len(shop.calls) == n


def test_trace_number_after_still_works(sqlite_db):
    s, *_, sid, _n = start(sqlite_db, "한우 등심 추천해 줘", "한우 등심", HANWOO)
    assert s.handle(sid, message="이력번호로 조회해 줘")["stage"] == "trace_ask"  # 상품을 짚지 않으면 번호를 묻는다
    assert "괜찮아요" in md(s.handle(sid, message="번호가 없어요"))


def test_unknown_question_about_shown_is_not_searched(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "수제비 밀키트 추천해 줘", "수제비 밀키트", SUJEBI)
    r = s.handle(sid, message="추천한 거 중에서 나트륨이 가장 적은 거 알려줘")
    assert "모르겠어요" in md(r) and len(shop.calls) == n


def test_no_guess_before_any_product(sqlite_db):
    s, shop = svc(sqlite_db, {})
    r = s.handle(None, message="확인 안 되면 추측하지 말고 모른다고 해")
    assert "모른다고" in md(r) and not shop.calls


@pytest.mark.parametrize(
    "say,by",
    [
        ("그중에서 가격 낮은 순으로 다시 정렬해 줘", "price"),
        ("가격 낮은 순으로 정렬해줘", "price"),
        ("이 중에서 100g당 싼 순으로 보여줘", "per100g"),
        ("추천한 거 중에서 제일 싼 거 알려줘", "price"),
    ],
)
def test_sort_words(say, by):
    assert followup.parse(say) == {"kind": "sort", "by": by}


@pytest.mark.parametrize(
    "say", ["그중에서 하나 골라줘", "그중 2개", "가격 낮은 사과 보여줘", "사과 정렬해 줘", "이 중 2kg짜리"]
)
def test_sort_words_do_not_overreach(say):
    assert followup.parse(say) is None


@pytest.mark.parametrize(
    "title,want", [("안매운 순한 떡볶이", "순한맛"), ("얼큰 수제비", "매운맛"), ("감자수제비", None)]
)
def test_spicy_is_read_from_title_only(title, want):
    assert shown_ask.side("spicy", title) == want


@pytest.mark.parametrize(
    "say",
    [
        "매운 떡볶이 추천해 줘",
        "양념 LA갈비 추천해 줘",
        "매운 거 추천해 줘",
        "사과 상품만 보여줘",
        "싼 것만 보여줘",
        "추천한 거 말고 매운 떡볶이 추천해 줘",
        "두 번째 거 살래",
    ],
)
def test_new_requests_are_left_alone(say):
    st = {"mode": "shopping", "seen": [{"query": "LA갈비", "cards": [{"title": "LA갈비 1kg", "rank": 1}]}]}
    assert shown_ask.detect(say, st) is None and not shown_ask.unanswerable(say, st)


def test_grade_number_in_brackets_after_word():
    """'1++등급 (7)' 을 '근내지방도 표기 없음'으로 답했다."""
    from app.services.chat import meat_grade

    assert meat_grade.marbling("무항생제 인증 한우 등심 1++등급 (7) 구이용") == {"exact": "7"}
    assert meat_grade.marbling("한우 1++등급 등심 구이용 (냉장)") is None
    assert meat_grade.marbling("한우 1++등급 (700g)") is None


def test_domestic_only_of_shown(sqlite_db):
    s, shop, sid, n = start(sqlite_db, "LA갈비 추천해 줘", "LA갈비", GALBI)
    r = s.handle(sid, message="국내산인 것만 보여줘")
    assert r["stage"] == "shopping_followup" and len(shop.calls) == n
