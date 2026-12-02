"""2026-12-02 사용자: '시세' 문구는 시세를 보여 줄 수 있을 때만 — 홈 카드·채팅 답 모두.

* 홈 카드 '○○ 요즘 시세랑 같이 가격 보여줘' 는 KAMIS 시세가 있는 식품(kinds 'market')에만 붙는다.
* 채팅에서 '시세'를 물으면 상품 카드 위에 품목 시세 요약을 먼저 보여 주고, 없으면 없다고 밝힌다.
* 식품 일반 정보 안내 문구는 사용자 문구로 ('일반 정보 · AI 정리 — 확인된 사실이 아니에요'·저장 날짜 빼기).
"""
from __future__ import annotations

import pytest

from app.services.chat import food_tips
from app.services.public_price import kamis
from app.services.trends import card_plan as cp

DAILY = {"price": [
    {"product_cls_code": "01", "productName": "블루베리/수입(냉동)", "unit": "1kg", "dpr1": "12,131",
     "dpr2": "12,214", "dpr3": "11,538", "dpr4": "[]", "lastest_day": "2026-12-01"},
    {"product_cls_code": "01", "productName": "사과/후지", "unit": "10개", "dpr1": "18,202", "lastest_day": "2026-12-01"},
    {"product_cls_code": "02", "productName": "사과/후지", "unit": "10kg", "dpr1": "56,100", "dpr3": "52,360",
     "dpr4": "89,168", "lastest_day": "2026-12-01"},
]}


@pytest.fixture
def rows(monkeypatch):
    parsed = kamis.parse(DAILY)
    monkeypatch.setattr(kamis, "entries", lambda allow_fetch=True: parsed)
    return parsed


def test_summary_retail_first_then_wholesale(rows):
    s = kamis.summary("냉동블루베리")
    assert s["cls"] == "소매" and s["rows"][0]["kind"] == "수입(냉동)"
    md = kamis.summary_md(s)
    assert "12,131원" in md and "한 달 전 11,538원보다 5% 올랐어요" in md and "1년 전" not in md
    apple = kamis.summary_md(kamis.summary("사과"))
    assert "도매" in apple and "1년 전 89,168원보다 37% 내렸어요" in apple


def test_no_summary_for_unknown_or_processed(rows):
    assert kamis.summary("방어") is None and kamis.summary("사과즙") is None


def test_market_template_only_when_kamis_has_the_food(rows):
    t = cp.BY_ID["f_kamis"]
    assert all(x.kinds == frozenset({"market"}) for x in cp.TEMPLATES if "시세" in x.text)
    assert cp.fits(t, cp.kinds_of("냉동블루베리", tags=["fruit"]))
    assert not cp.fits(t, cp.kinds_of("방어", tags=["seafood"]))


def test_market_template_off_when_prices_unreadable(monkeypatch):
    def boom(allow_fetch=True):
        raise OSError("no file")

    monkeypatch.setattr(kamis, "entries", boom)
    assert not cp.has_market("냉동블루베리")


def test_food_tips_label_is_users_wording():
    assert food_tips.LABEL == "식품 상태와 판매처 안내를 함께 확인해 주세요."


def test_chat_shows_market_summary_when_asked(rows, sqlite_db, monkeypatch):
    monkeypatch.setenv("KAMIS_REFERENCE", "1")
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat
    from tests.services.chat.conftest import FakeShopping

    items = [{"product_name": "곰곰 냉동 블루베리 1kg", "price": 13500, "product_url": "https://www.coupang.com/a",
              "is_coupang": True},
             {"product_name": "칠레산 냉동 블루베리 2kg", "price": 24000, "product_url": "https://www.coupang.com/b",
              "is_coupang": True}]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    out = svc.handle(None, message="냉동블루베리 요즘 시세랑 같이 가격 보여줘")
    text = str(out)
    assert "요즘 시세" in text and "12,131원" in text
    out2 = svc.handle(None, message="냉동블루베리 가격 보여줘")
    assert "요즘 시세" not in str(out2)
    assert "일반 정보예요" not in text          # '냉동블루베리'의 냉동은 보관 질문이 아니다 (상품 비교로 바로)


def test_chat_says_when_there_is_no_market_price(rows, sqlite_db, monkeypatch):
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat
    from tests.services.chat.conftest import FakeShopping

    monkeypatch.setenv("KAMIS_REFERENCE", "1")
    items = [{"product_name": "제주 대방어 2kg", "price": 59000, "product_url": "https://www.coupang.com/a", "is_coupang": True}]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    text = str(svc.handle(None, message="방어 요즘 시세랑 같이 가격 보여줘"))
    assert "시세는 공공 시세(KAMIS) 조사 품목에서 찾지 못해" in text


def test_frozen_product_name_is_not_a_storage_question():
    assert not food_tips.is_food_question("냉동블루베리 추천해줘")
    assert not food_tips.is_food_question("냉동고등어 추천")
    for q in ("블루베리 냉동해도 돼?", "고기 냉동 보관 며칠", "냉장고에 둬도 돼?", "굴 냉동하면 맛 변해?",
              "영광 모시송편 냉동으로 사도 맛있는 곳 알려줘"):
        assert food_tips.is_food_question(q), q
