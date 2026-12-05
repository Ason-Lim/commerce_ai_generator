"""2026-12-02 사용자: '시세' 문구는 시세를 보여 줄 수 있을 때만 — 홈 카드·채팅 답 모두.

* 홈 카드 '○○ 요즘 시세랑 같이 가격 보여줘' 는 시세가 있는 식품(kinds 'market')에만, '냉동○○' 이름에는 안 붙는다.
* 채팅에서 '시세'를 물으면 상품 카드 위에 품목 시세 요약을 먼저 — 시세가 없으면 아무것도 붙이지 않는다.
* 시세는 KAMIS 오늘 파일 → KAMIS 이력(도매·소매) → 수산물(위판·노량진 중 최근) 순서, 70일 넘은 값은 안 씀.
* 식품 일반 정보 안내 문구는 사용자 문구로 ('일반 정보 · AI 정리 — 확인된 사실이 아니에요'·저장 날짜 빼기).
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import food_tips
from app.services.public_price import kamis, market
from app.services.trends import card_plan as cp

DAILY = {
    "price": [
        {
            "product_cls_code": "01",
            "productName": "블루베리/수입(냉동)",
            "unit": "1kg",
            "dpr1": "12,131",
            "dpr2": "12,214",
            "dpr3": "11,538",
            "dpr4": "[]",
            "lastest_day": "2026-12-01",
        },
        {
            "product_cls_code": "01",
            "productName": "사과/후지",
            "unit": "10개",
            "dpr1": "18,202",
            "lastest_day": "2026-12-01",
        },
        {
            "product_cls_code": "02",
            "productName": "사과/후지",
            "unit": "10kg",
            "dpr1": "56,100",
            "dpr3": "52,360",
            "dpr4": "89,168",
            "lastest_day": "2026-12-01",
        },
    ]
}


@pytest.fixture
def rows(monkeypatch):
    parsed = kamis.parse(DAILY)
    monkeypatch.setattr(kamis, "entries", lambda allow_fetch=True: parsed)
    monkeypatch.setattr(kamis, "all_entries", lambda allow_fetch=False: kamis.parse(DAILY, keep_counts=True))
    from app.services.trends.forecast import price_link

    monkeypatch.setattr(price_link, "rows", lambda cls: ())  # 흐름 줄은 따로 시험한다
    monkeypatch.setattr(market, "_today", lambda: dt.date(2026, 12, 2))
    return parsed


def test_summary_retail_first_then_wholesale(rows):
    s = kamis.summary("냉동블루베리")
    assert s["cls"] == "소매" and s["rows"][0]["kind"] == "수입(냉동)"
    today = dt.date(2026, 12, 2)
    md = market.summary_md(market.summary("냉동블루베리", today=today))
    assert md.startswith("**요즘 시세** KAMIS 소매 가격 (12/01 기준)")
    assert "블루베리 수입(냉동) 1kg **12,131원** · 한 달 전보다 5% 올랐어요" in md and "1년 전" not in md
    apple = market.summary_md(market.summary("사과", today=today))
    assert "도매" in apple and "1년 전보다 37% 내렸어요" in apple


def test_no_summary_for_processed(rows, no_history):
    assert market.summary("사과즙", today=dt.date(2026, 12, 2)) is None
    assert market.summary("방어", today=dt.date(2026, 12, 2)) is None


@pytest.fixture
def no_history(monkeypatch):
    from app.services.trends.forecast import fish_price, price_link

    monkeypatch.setattr(price_link, "price_series", lambda kw, **k: {"status": "none", "why": ""})
    monkeypatch.setattr(fish_price, "fish_for", lambda kw: None)


def test_history_and_fish_fallbacks(rows, monkeypatch):
    from app.services.trends.forecast import fish_price, price_link

    ser = [["2025-12-01", 40000], ["2026-11-01", 50000], ["2026-12-01", 46000]]
    monkeypatch.setattr(
        price_link,
        "price_series",
        lambda kw, **k: {
            "status": "ok",
            "item": "딸기",
            "kind": "설향(2kg)",
            "rank": "상품",
            "unit": "2kg",
            "cls": "02",
            "cls_label": "도매",
            "series": ser,
        },
    )
    md = market.summary_md(market.summary("딸기", today=dt.date(2026, 12, 2)))
    assert md == (
        "**요즘 시세** KAMIS 도매 가격 (12/01 기준)\n\n"
        "- 딸기 설향 2kg (상품 등급) **46,000원** · 한 달 전보다 8% 내렸어요 · 1년 전보다 15% 올랐어요"
    )
    # 수산물: 위판(10/31)이 노량진(2월)보다 최근이면 위판, 70일 넘은 값은 안 씀
    monkeypatch.setattr(fish_price, "wipan_series", lambda item, states, a, b: ("활어", [["2026-10-31", 12000]]))
    monkeypatch.setattr(fish_price, "noryang_series", lambda item, spec, a, b: [["2026-02-28", 10900]])
    monkeypatch.setattr(price_link, "price_series", lambda kw, **k: {"status": "none", "why": ""})
    fish = market.summary("대방어", today=dt.date(2026, 12, 2))
    assert fish["day"] == "2026-10-31"
    assert market.summary_md(fish).startswith(
        "**시세 참고** 수협 산지 위판 평균 (10/31 기준)\n\n- 방어 활어 1kg **12,000원**"  # 12-06: 늦은 자료는 '요즘' 아님
    )
    assert market.summary("대방어", today=dt.date(2027, 3, 1)) is None


def test_market_template_only_when_price_exists(rows, no_history):
    t = cp.BY_ID["f_kamis"]
    assert all(x.kinds == frozenset({"market"}) for x in cp.TEMPLATES if "시세" in x.text)
    assert cp.fits(t, cp.kinds_of("블루베리", tags=["fruit"]))
    assert not cp.fits(t, cp.kinds_of("냉동블루베리", tags=["fruit"]))  # 사용자: '냉동' 이름에는 시세 카드 안 씀
    assert not cp.fits(t, cp.kinds_of("방어", tags=["seafood"]))


def test_market_template_off_when_prices_unreadable(monkeypatch):
    def boom(*a, **k):
        raise OSError("no file")

    monkeypatch.setattr(market, "summary", boom)
    assert not cp.has_market("블루베리")


def test_labels_are_users_wording():
    from app.services.chat import kimchi_plan

    assert food_tips.LABEL == "식품 상태와 판매처 안내를 함께 확인해 주세요."
    assert "확인된 사실이 아니에요" not in kimchi_plan.LABEL and "일반 정보" not in kimchi_plan.LABEL


def test_chat_shows_market_summary_when_asked(rows, sqlite_db, monkeypatch):
    monkeypatch.setenv("KAMIS_REFERENCE", "1")
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat
    from tests.services.chat.conftest import FakeShopping

    items = [
        {
            "product_name": "곰곰 냉동 블루베리 1kg",
            "price": 13500,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        },
        {
            "product_name": "칠레산 냉동 블루베리 2kg",
            "price": 24000,
            "product_url": "https://www.coupang.com/b",
            "is_coupang": True,
        },
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    out = svc.handle(None, message="냉동블루베리 요즘 시세랑 같이 가격 보여줘")
    text = str(out)
    assert "요즘 시세" in text and "12,131원" in text
    out2 = svc.handle(None, message="냉동블루베리 가격 보여줘")
    assert "요즘 시세" not in str(out2)
    assert "일반 정보예요" not in text  # '냉동블루베리'의 냉동은 보관 질문이 아니다 (상품 비교로 바로)


def test_chat_adds_nothing_when_there_is_no_market_price(rows, no_history, sqlite_db, monkeypatch):
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat
    from tests.services.chat.conftest import FakeShopping

    monkeypatch.setenv("KAMIS_REFERENCE", "1")
    items = [
        {
            "product_name": "제주 대방어 2kg",
            "price": 59000,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        }
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    text = str(svc.handle(None, message="방어 요즘 시세랑 같이 가격 보여줘"))
    assert "요즘 시세" not in text and "KAMIS" not in text


def test_frozen_product_name_is_not_a_storage_question():
    assert not food_tips.is_food_question("냉동블루베리 추천해줘")
    assert not food_tips.is_food_question("냉동고등어 추천")
    for q in (
        "블루베리 냉동해도 돼?",
        "고기 냉동 보관 며칠",
        "냉장고에 둬도 돼?",
        "굴 냉동하면 맛 변해?",
        "영광 모시송편 냉동으로 사도 맛있는 곳 알려줘",
    ):
        assert food_tips.is_food_question(q), q


def test_odd_values_are_explained_plainly(rows):
    """사용자: 이상해 보이는 값은 사실대로 — 고등어 위판 평균 1,638원(한 달 전보다 47% 내림) 같은 값."""
    today = dt.date(2026, 12, 2)
    s = {
        "org": "수협",
        "source": "산지 위판 평균",
        "day": "2026-10-31",
        "kind_of": "wipan",
        "rows": [{"name": "고등어 선어 1kg", "price": 1638, "kg": 1.0, "month_ago": 3089, "year_ago": None}],
    }
    cards = [{"price": 19900, "weight_g": 1000}, {"price": 29900, "weight_g": 2000}, {"price": 9900, "weight_g": 500}]
    md = market.summary_md(s)
    assert "- 고등어 선어 1kg **1,638원** · 한 달 전보다 47% 내렸어요" in md
    notes = market.checks(s, cards, today=today)
    assert len(notes) == 3  # 최대 세 줄 (늦은 공개 안내는 넷째라 빠짐)
    assert "큰 것·작은 것이 섞인 1kg당 값" in notes[0]
    assert notes[1].startswith("한 달 사이 47% 내려 변동이 커요")
    assert "바로 견주기 어려워요" in notes[2] and "배" not in notes[2].replace("배송", "")   # 12-06: 배수 표현 없음


def test_ordinary_values_get_no_notes(rows):
    s = market.summary("냉동블루베리", today=dt.date(2026, 12, 2))
    assert market.checks(s, [{"price": 13500, "weight_g": 1000}], today=dt.date(2026, 12, 2)) == []


def test_chat_puts_notes_in_a_small_notice(rows, sqlite_db, monkeypatch):
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat
    from app.services.trends.forecast import fish_price
    from tests.services.chat.conftest import FakeShopping

    monkeypatch.setenv("KAMIS_REFERENCE", "1")
    monkeypatch.setattr(
        fish_price, "wipan_series", lambda item, states, a, b: ("선어", [["2026-10-01", 3089], ["2026-10-31", 1638]])
    )
    monkeypatch.setattr(fish_price, "noryang_series", lambda *a: [])
    items = [
        {
            "product_name": "국내산 손질 고등어 1kg",
            "price": 19900,
            "product_url": "https://www.coupang.com/a",
            "is_coupang": True,
        },
        {
            "product_name": "노르웨이 고등어 2kg",
            "price": 29900,
            "product_url": "https://www.coupang.com/b",
            "is_coupang": True,
        },
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    blocks = svc.handle(None, message="고등어 요즘 시세랑 같이 가격 보여줘")["blocks"]
    # 12-06: 공개가 늦은 자료면 제목이 '시세 참고' (날짜에 따라 어느 쪽이든)
    i = next(k for k, b in enumerate(blocks) if "**요즘 시세**" in str(b["data"]) or "**시세 참고**" in str(b["data"]))
    assert blocks[i]["type"] == "text" and "고등어 선어 1kg **1,638원**" in blocks[i]["data"]["md"]
    assert blocks[i + 1]["type"] == "notice" and "변동이 커요" in blocks[i + 1]["data"]["md"]


# ── 2026-12-03 사용자: 전월만큼 전년이 중요 — 명절엔 작년 명절과, 오르내림으로 살 때를 ──
def _daily(start: str, end: str, price_of):
    d, e, out = dt.date.fromisoformat(start), dt.date.fromisoformat(end), []
    while d <= e:
        out.append([d.isoformat(), price_of(d)])
        d += dt.timedelta(days=1)
    return out


def test_mixed_retail_and_wholesale_rows(rows):
    s = market.summary("사과", today=dt.date(2026, 12, 2))
    md = market.summary_md(s)
    assert md.startswith("**요즘 시세** KAMIS 소매·도매 가격 (12/01 기준)")
    assert "- 소매 · 사과 후지 10개 **18,202원**" in md and "- 도매 · 사과 후지 10kg **56,100원**" in md


def test_flow_weeks_year_position_and_holiday():
    today = dt.date(2027, 1, 8)  # 설 2027-02-07 의 30일 전
    cal = [("설날", dt.date(2026, 2, 17)), ("설날", dt.date(2027, 2, 7))]

    def price(d):
        if d >= dt.date(2026, 12, 10):  # 마지막 4주는 주마다 내림
            return 20000 - 1000 * ((d - dt.date(2026, 12, 10)).days // 7)
        if dt.date(2026, 1, 1) <= d <= dt.date(2026, 2, 17):
            return 30000 if d < dt.date(2026, 2, 10) else 33000
        return 26000

    ser = _daily("2024-11-01", "2027-01-08", price)
    lines = market.flow(ser, today, basis="소매 사과 후지 10개", cal=cal)
    assert lines[0] == "흐름 (소매 사과 후지 10개 기준): 4주째 내리고 있어요 · 최근 1년 중 낮은 편이에요"
    assert (
        lines[1]
        == "설 앞두고: 작년 이맘때(설 30일 전) 30,000원보다 47% 낮아요 · 작년 설 직전 1주는 평균 33,000원이었어요"
    )


def test_flow_says_when_the_same_weeks_rose_every_year():
    def price(d):  # 해마다 12월 첫날부터 4주 동안 10%쯤 오른 품목
        return 10000 + (1000 if d.month == 12 and d.day >= 29 else 0)

    lines = market.flow(_daily("2024-11-01", "2026-12-01", price), dt.date(2026, 12, 2), cal=[])
    assert lines[-1] == "이맘때부터 4주 동안: 작년 +10% · 재작년 +10% — 해마다 오른 시기예요"


def test_flow_skips_lines_without_enough_data():
    assert market.flow([["2026-12-01", 10000]], dt.date(2026, 12, 2), cal=[]) == []
    assert market.flow([], dt.date(2026, 12, 2)) == []
