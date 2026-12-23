"""견적 셈 · 확인표 · 고른 상품 기억 (2026-12-23, 측정 GROUP30·GROUP50·B2B·SELECT)."""

from __future__ import annotations

import pytest

from app.services.chat import check_sheet, chosen, followup, quote
from tests.dialog_eval.regression.flows_1222d.measure_1222d import MORE
from tests.dialog_eval.world import World

PEOPLE = {"people": 30, "budget": "60만원 이하", "budget_total": True, "with_ship": True}


def _md(r):
    return "\n".join(str((b.get("data") or {}).get("md") or "") for b in r["blocks"])


@pytest.fixture
def talk(sqlite_db):
    w = World(sqlite_db)
    plain, calls = w.shop, []

    def shop(query, priority, session_id):
        calls.append(query)
        if "만두전골" in query:
            goods = next(items for rx, items in MORE if "만두" in rx)
            return {"items": [dict(i) for i in goods], "recommendation_path": "canonical_provider"}
        return plain(query, priority, session_id)

    w.s.shopping = shop

    def say(text):
        r = w.s.handle(w.sid, message=text)
        w.sid = r["session_id"]
        return r

    say.calls = calls
    return say


def _total(text, n=None, places=None):
    return quote.calc(quote.parse(text), n, places)["total"]


@pytest.mark.parametrize(
    "text, n, places, want",
    [
        ("한 세트에 12,000원, 포장비 500원, 배송비 3,000원이라고 치면", 20, None, 253_000),
        ("세트당 2만 원, 배송비는 곳당 4천 원이라 가정하면", 10, 10, 240_000),
        ("가상 견적 A는 상품 100만원 세금 10% 별도, 배송 5만원", 10, None, 1_150_000),
        ("세트 2만원, 배송 1만원, 3만원 할인이라고 가정하면", 10, None, 180_000),
        ("공급가 100만원, 로고 띠지 5만원이라 가정하면", 10, None, 1_050_000),
    ],
)
def test_sum(text, n, places, want):
    assert _total(text, n, places) == want


def test_missing_numbers_are_not_zero():
    q = quote.parse("세트당 2만원, 부가세 별도라고 가정하면")
    assert quote.calc(q, 10)["need"] == ["세금 비율"]
    assert quote.calc(quote.parse("세트당 2만원이라 가정하면"), None)["need"] == ["수량"]
    md, _ = quote.answer({"kind": "quote", "q": quote.parse("세트당 2만원이라 가정하면")}, PEOPLE, None)
    assert "**600,000원**" in md and "포장비, 배송비" in md


def test_budget_words_are_not_items():
    q = quote.parse("세트 2만원에 배송비 5천원, 예산은 30만원이라 가정하면")
    assert len(q["items"]) == 2 and q["cap"] == 300_000


def test_compare_needs_the_same_basis():
    qs = None
    for t in ("견적 A는 세트당 2만원, 배송비 1만원", "견적 B는 세트당 19,000원"):
        md, qs = quote.answer({"kind": "quote", "q": quote.parse(t)}, PEOPLE, qs)
    assert "B는 배송비를 말씀하지 않으셔서" in md


def test_quote_conversation_keeps_conditions(talk):
    talk("직원 30명 선물 준비해. 총 예산 60만원")
    r = talk("세트당 18500원에 배송비 6000원이면 총 얼마야?")
    assert r["stage"] == "talk_quote" and "**561,000원**" in _md(r)
    assert "**565,000원**" in _md(talk("배송비가 만원이면?"))
    assert "**935,000원**" in _md(talk("50명이면 얼마야?"))
    assert "- 30명" in _md(talk("확인표 만들어줘"))  # 50명은 가정이다
    talk("35명으로 바꿔줘")
    assert "합계 657,500원" in _md(talk("확인표 만들어줘"))  # 인원을 정말 바꾸면 다시 셈한다
    assert talk.calls == []


def test_quote_without_a_count_asks_then_sums(talk):
    assert "**수량**을 알려 주시면" in _md(talk("세트 2만원이라 가정하면 총 얼마야?"))
    assert "**600,000원**" in _md(talk("30세트"))
    assert talk.calls == []


def test_shopping_with_a_price_is_not_a_quote():
    for t in ("사과 5kg 3만원 이하 찾아줘", "쿠키 세트 2만원대로 추천해줘", "가정용 과일 3만원"):
        assert quote.read(t, {}, None) is None, t
        assert quote.read(t, PEOPLE, None) is None, t


def test_sheet_drops_what_is_not_needed(talk):
    talk("거래처 20곳 선물. 세트당 3만원, 세금계산서 필요해")
    assert "세금계산서를 발행해 주는지" in _md(talk("확인표 만들어줘"))
    assert "뺄게요" in _md(talk("세금계산서는 필요 없어"))
    md = _md(talk("확인표 만들어줘"))
    assert "세금계산서" not in md and "아직 확인된 것은 없어요" in md and "주문: 하지 않음" in md


def test_sheet_words():
    assert check_sheet.asked("결재 올릴 확인표 만들어줘") and check_sheet.asked("판매처에 확인할 것만 정리해줘")
    assert not check_sheet.asked("쿠키 추천해줘")


def test_choose_follow_and_cancel(talk):
    talk("만두전골 밀키트 추천해줘")
    assert "골라 두었어요" in _md(talk("2번으로 할게"))
    r = talk("2번 말고 3번으로 할게")
    assert r["stage"] == "list_chosen_take" and "대신이에요" in _md(r)
    assert "지금 목록에서는 **3번**" in _md(talk("내가 고른 거 뭐였지?"))
    assert "주문한 것은 없어요" in _md(talk("주문된 거야?"))
    assert "19,900원 × 1개" in _md(r := talk("배송비 3000원이면 총 얼마야?")) and "22,900원" in _md(r)
    assert "취소했어요" in _md(talk("고른 거 취소해줘"))
    assert "아직 골라 두신 상품이 없어요" in _md(talk("내가 고른 게 뭐야?"))
    assert len(talk.calls) == 1


def test_choose_beyond_the_list(talk):
    talk("만두전골 밀키트 추천해줘")
    assert "**4개**" in _md(talk("9번으로 할게"))


def test_number_without_a_list_is_not_searched(talk):
    talk("없는식품 추천해줘")
    n = len(talk.calls)
    assert "고를 번호가 없어요" in _md(talk("2번으로 할게")) and len(talk.calls) == n


def test_choice_reader_leaves_other_words():
    items = [{"key": "a", "title": "가"}, {"key": "b", "title": "나"}]
    for t in ("2번 배송비는?", "2번이 제일 싸네", "2번 왜 골랐어?", "고른 기준이 뭐야?", "3개만 골라줘"):
        assert chosen.read(t, items, None, "shopping") is None, t
    assert chosen.read("2번으로 할게", items, None, "recipe_guide") is None  # 메뉴·레시피의 번호는 그 흐름이 받는다


def test_change_to_price_order():
    assert followup.parse("가격순으로 바꿔줘") == {"kind": "sort", "by": "price"}


def test_sheet_shows_the_quoted_count_as_not_settled(talk):
    talk("개당 11,000원, 50개, 배송비 3만원이면 총 얼마야?")
    md = _md(talk("확인표 만들어줘"))
    assert "합계 580,000원 (50개 기준)" in md and "- 50개를 살 수 있는지 (수량은 확정 전)" in md
    assert "- 수량: 견적에서 말씀하신 50개 (확정 전)" in md and "인원이나 수량" not in md
    assert "50개" not in md.split("**가정으로")[0]  # 정한 것에는 적지 않는다
    assert talk.calls == []


def test_sheet_shows_a_count_told_later(talk):
    talk("개당 1만원 배송비 3만원이면 총 얼마야?")
    assert "- 인원이나 수량" in _md(talk("확인표 만들어줘"))  # 수량을 말한 적이 없다
    talk("40개")
    md = _md(talk("확인표 만들어줘"))
    assert "합계 430,000원 (40개 기준)" in md and "견적에서 말씀하신 40개 (확정 전)" in md


def test_sheet_shows_every_quoted_count(talk):
    talk("개당 1만원, 배송비 3만원, 50개랑 100개면 각각 얼마야?")
    md = _md(talk("확인표 만들어줘"))
    assert "50개 또는 100개 (확정 전)" in md and "합계 530,000원 (50개 기준)" in md


def test_sheet_does_not_take_one_chosen_item_as_a_count(talk):
    talk("만두전골 밀키트 추천해줘")
    talk("2번으로 할게")
    talk("배송비 3000원이면 총 얼마야?")
    md = _md(talk("확인표 만들어줘"))
    assert "확정 전" not in md and "- 인원이나 수량" in md
