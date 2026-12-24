"""2026-12-04 사용자: '필렛'을 검색했는데 썰어서 파는 상품이 대부분 — 필렛 검색엔 덩어리(필렛)로 파는 상품이 먼저."""
from __future__ import annotations

import pytest

from app.services.chat import fillet
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, titles

SLICED = "대방어회 필렛 썰어서 보내드려요 500g"
SLICED2 = "제철 대방어 모둠회 필렛 400g"
WHOLE = "자연산 대방어 필렛 10kg이상 특대 회 세트 500g"
WHOLE2 = "대방어 필렛 500g 원물 8kg 이상 초장 세트"


@pytest.mark.parametrize("title", [SLICED, SLICED2, "방어회 슬라이스 300g", "참돔 세꼬시", "방어 회 접시 2인"])
def test_sliced(title):
    assert fillet.is_sliced(title)


@pytest.mark.parametrize("title", [WHOLE, WHOLE2, "연어 필렛 1kg", "참돔 필렛 껍질 있음"])
def test_not_sliced(title):
    assert not fillet.is_sliced(title)


def test_order_only_for_fillet_query():
    res = {"items": [{"product_name": SLICED}, {"product_name": WHOLE}, {"product_name": SLICED2}, {"product_name": WHOLE2}]}
    got = fillet.order("대방어 필렛", res)
    assert [i["product_name"] for i in got["items"]] == [WHOLE, WHOLE2, SLICED, SLICED2]
    assert got["items"][2]["sliced"] is True and "sliced" not in got["items"][0]
    assert fillet.order("대방어회", res) is res          # 필렛 말이 없으면 그대로
    assert fillet.order("방어 필레", res)["items"][0]["product_name"] == WHOLE


class _Shop:
    def __init__(self):
        self.calls = []

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        return {"items": [_cp(SLICED, 30000, 1), _cp(SLICED2, 28000, 2), _cp(WHOLE, 39910, 3), _cp(WHOLE2, 30900, 4)],
                "recommendation_path": "canonical_provider"}


def test_chat_shows_whole_fillet_first_and_marks_sliced(sqlite_db):
    shop = _Shop()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="대방어 필렛 추천해줘")
    assert any("필렛" in q for q in shop.calls)
    shown = titles(res)
    assert shown.index(WHOLE) < shown.index(SLICED) and shown.index(WHOLE2) < shown.index(SLICED2)
    cards = {i["title"]: i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]}
    assert cards[SLICED].get("sliced") is True and not cards[WHOLE].get("sliced")


# ── '필레' 표기 · 수산물 가격 지표 (2026-12-04 사용자 PDF '대방어 필레 1kg' — 0건, 시세 없음) ─────────────


@pytest.mark.parametrize(("raw", "want"), [("대방어 필레 1kg", "대방어 필렛 1kg"), ("연어 필레트", "연어 필렛"),
                                           ("방어 휠렛", "방어 필렛"), ("대방어 필렛", "대방어 필렛")])
def test_spelling(raw, want):
    assert fillet.spelling(raw) == want


def test_fillet_spelling_searched_and_fish_price_shown(sqlite_db, monkeypatch):
    from app.services.chat import blocks as B
    from app.services.chat import service as S

    seen = []
    monkeypatch.setattr(S, "_market_block", lambda q, cards=None: seen.append(q) or [B.text("**요즘 시세** 시험")])
    shop = _Shop()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="대방어 필레 1kg")
    assert shop.calls and all("필레 " not in q and "필렛" in q for q in shop.calls)
    assert seen and "요즘 시세" in "\n".join(str(b.get("data")) for b in res["blocks"])
    assert titles(res)                                             # 0건이 아니다


def test_non_fish_price_only_when_asked(sqlite_db, monkeypatch):
    from app.services.chat import service as S

    seen = []
    monkeypatch.setattr(S, "_market_block", lambda q, cards=None: seen.append(q) or [])
    assert not S._is_fish("사과") and S._is_fish("대방어 필렛") and S._is_fish("참돔회")


# ── GPT 검토 (12-04): 생선 크기·수율 표기를 중량 옵션으로 읽지 않는다 · 내부 점검 문구 숨김 ──────────────


@pytest.mark.parametrize(("title", "kind", "weight"), [
    ("자연산 숭어회 원물 1kg → 손질 후 350g", "yield", None),
    ("[행사가] 자연산 제철 대방어 8kg 이상급 방어 회 필렛 초장세트 증정, 1개, 500g", "single", 500.0),
    ("자연산 대방어 필렛 10kg이상 특대 회 세트, 1개, 대방어 필렛 500g", "single", 500.0),
    ("대방어 필렛 500g 원물 8kg 이상 초장 세트", "single", 500.0),
    ("부사 사과 5kg 10kg", "ambiguous", None),                 # 생선이 아니면 예전 그대로
    ("사과 3kg 이상", "single", 3000.0),
])
def test_fish_size_and_yield(title, kind, weight):
    from app.services.chat import explain

    p = explain.parse_weight(title)
    assert (p["kind"], p["weight"]) == (kind, weight)


def test_yield_note():
    from app.services.chat import explain

    note = explain.weight_note("자연산 숭어회 원물 1kg → 손질 후 350g")
    assert note == {"kind": "yield", "label": "원물·손질 후 중량", "detail": "원물 1kg 기준 · 손질 후 약 350g"}


def test_internal_reason_hidden():
    from app.services.recommendation_pipeline import present_recommendation_reason as pr

    assert pr("식품 카테고리 신호가 제한적입니다. 인증 정보는 아직 확인되지 않았습니다.") == ""
    assert pr("수산 카테고리로 분류되었습니다. 속성: 국산 인증 신호: MSC") == ""
    assert pr("가격 대비 100g당 가장 저렴해요") == "가격 대비 100g당 가장 저렴해요"


def test_internal_attribute_words_do_not_reach_the_card():
    """2026-12-24 실제 AI 확인: 비상식량 후보의 추천 이유가 '속성: gift' 로 보였다."""
    from app.services.food_intelligence.food_intelligence_engine import build_food_intelligence_reason
    from app.services.recommendation_pipeline import present_recommendation_reason

    for item in ({"food_attributes": ["gift"]}, {"food_attributes": ["gift"], "food_certification_labels": ["HACCP"]}):
        assert present_recommendation_reason("가격이 좋아요. " + build_food_intelligence_reason(item)) == "가격이 좋아요."
