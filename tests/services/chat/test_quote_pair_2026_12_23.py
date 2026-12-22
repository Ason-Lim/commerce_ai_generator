"""두 업체 견적 비교 · 할인 뒤 다시 계산 (2026-12-23 사이트 확인에서 나온 빈틈)."""

from __future__ import annotations

import pytest

from app.services.chat import quote
from tests.dialog_eval.world import World

TWO = "A업체는 개당 32000원에 배송비 3000원, B업체는 개당 30000원에 배송비 9000원이야. 20개 사면 어디가 싸?"
ONE = "세트당 25000원, 포장비 개당 1000원, 배송비 일괄 30000원이면 20세트 총 얼마야?"


def _md(r):
    return "\n".join(str((b.get("data") or {}).get("md") or "") for b in r["blocks"])


@pytest.fixture
def talk(sqlite_db):
    w = World(sqlite_db)
    plain, calls = w.shop, []

    def shop(query, priority, session_id):
        calls.append(query)
        return plain(query, priority, session_id)

    w.s.shopping = shop

    def say(text, stage="talk_quote"):
        r = w.s.handle(w.sid, message=text)
        w.sid = r["session_id"]
        assert r["stage"] == stage, (text, r["stage"], _md(r))
        return _md(r)

    say.calls, say.w = calls, w
    return say


def _pair(text):
    got = quote.read(text, {}, None)
    assert got and got["kind"] == "pair", text
    return quote.answer(got, {}, None)[0]


@pytest.mark.parametrize(
    "text, want",
    [
        (TWO, ("643,000원", "609,000원", "**B가 34,000원 적어요.**")),
        ("A업체는 3만 2천 원, B업체는 3만 원인데 어디가 싸?", ("**B가 2,000원 적어요.**", "**수량**을 알려")),
        (
            "쿠팡은 2만 8,500원에 무료배송이고 네이버는 2만 6천원에 배송비 3천원이야. 10개면 어디가 싸?",
            ("285,000원", "263,000원", "**네이버가 22,000원 적어요.**"),
        ),
        (
            "A업체는 총 64만원, B업체는 총 60만원인데 둘 다 배송비는 3만원이야. 비교해줘",
            ("670,000원", "630,000원", "**B가 40,000원 적어요.**"),
        ),
        (
            "한 곳은 20개에 64만원, 다른 곳은 25개에 75만원인데 어디가 이득이야?",
            ("수량이 달라 하나 값으로", "**다른 곳이 2,000원 적어요.**"),
        ),
        (
            "A사는 세트당 3만원 부가세 10% 별도, B사는 세트당 3만 2천원 부가세 포함이야. 30세트면 어디가 저렴해?",
            ("990,000원", "960,000원", "**B가 30,000원 적어요.** 다만 모두 배송비를 말씀하지 않으셔서, 배송비에 따라"),
        ),
        (
            "A는 10만원, B는 12만원이래. 10개 살 거야. 어디가 나아?",
            ("**A가 20,000원 적어요.**", "**전체 값**으로 봤어요"),
        ),
        (
            "A업체랑 B업체 견적 받았어. A는 하나에 3만2천원 배송 무료고 B는 3만원인데 배송비가 9천원이야. 20개면?",
            ("640,000원", "609,000원", "**B가 31,000원 적어요.**"),
        ),
        (
            "첫 번째 업체는 개당 만오천원, 두 번째 업체는 개당 만칠천원인데 배송비는 첫 번째가 만원이고 두 번째는 무료야. 15개",
            ("235,000원", "255,000원", "**첫 번째가 20,000원 적어요.**"),
        ),
        (
            "참좋은농장은 한 박스에 4만원, 푸른상회는 3만 8천원에 택배비 4천원. 5박스면 어디가 더 싸?",
            ("200,000원", "194,000원", "**푸른상회가 6,000원 적어요.**"),
        ),
    ],
)
def test_two_quotes_in_one_sentence(text, want):
    md = _pair(text)
    for w in want:
        assert w in md, (w, md)


def test_two_quotes_are_not_a_budget(talk):
    talk(TWO)
    c = talk.w.s._load(talk.w.sid)[0].get("buy_conds") or {}
    assert not c.get("budget") and not c.get("set_cap")
    sheet = talk("확인표로 정리해줘", "talk_sheet")
    assert "견적 A: 합계 643,000원" in sheet and "견적 B: 합계 609,000원" in sheet
    assert talk.calls == []


def test_two_quotes_told_apart(talk):
    assert "하나에 **32,000원**" in talk("견적 A는 세트당 32000원, 배송비 3000원")
    assert "하나에 **30,000원**" in talk("견적 B는 세트당 30000원, 배송비 9000원")
    assert "**4개부터 B가 적고**" in talk("둘 중 어디가 싸?")
    assert "**B가 34,000원 적어요.**" in talk("20세트")
    assert talk.calls == []


def test_only_one_quote_asks_for_the_other(talk):
    talk("견적 A는 세트당 32000원, 배송비 3000원")
    assert "**견적 A** 값만 알고 있어요" in talk("둘 중 어디가 싸?")


@pytest.mark.parametrize(
    "say, want",
    [
        ("10만원 할인되면?", "**450,000원**"),
        ("십만 원 깎아주면?", "**450,000원**"),
        ("10% 할인해주면?", "**500,000원**"),
        ("전체에서 10% 할인되면?", "**495,000원**"),
        ("개당 2천원 할인되면?", "**510,000원**"),
        ("세트당 2만원으로 깎아주면?", "**450,000원**"),
        ("5천원 쿠폰 쓰면 얼마야?", "**545,000원**"),
        ("90만원 할인되면?", "할인이 값보다 커서"),
    ],
)
def test_discount_after_a_sum(talk, say, want):
    assert "**550,000원**" in talk(ONE)
    assert want in talk(say)
    c = talk.w.s._load(talk.w.sid)[0].get("buy_conds") or {}
    assert not c.get("budget") and talk.calls == []


def test_per_set_price_and_added_shipping(talk):
    assert "**1,200,000원**" in talk("세트당 3만원이면 40세트 얼마야?")
    assert "**1,140,000원**" in talk("5% 할인 받으면 얼마야?")
    assert "**1,190,000원**" in talk("배송비 5만원 추가되면?")


def test_a_new_discount_replaces_the_old_one(talk):
    talk(ONE)
    talk("10만원 할인되면?")
    assert "**500,000원**" in talk("5만원 할인되면?")
    assert "합계: **550,000원**" in talk("할인 없으면?")


def test_discount_on_one_of_two(talk):
    talk(TWO)
    assert "**B가 84,000원 적어요.**" in talk("B업체가 5만원 할인해주면?")
    assert "어느 견적에" in talk("10% 할인되면?")
    assert "**A가 30,000원 적어요.**" not in talk("A요")  # B에는 5만원 할인이 그대로 있다
    assert "**B가 34,000원 적어요.**" in talk("둘 다 할인 빼면?")
    assert "**B가 94,000원 적어요.**" in talk("50개면?")
    assert talk.calls == []


def test_discount_is_taken_before_tax():
    q = quote.parse("상품 100만원 세금 10% 별도, 10% 할인이면")
    assert quote.calc(q, None)["total"] == 990_000


def test_tax_rate_is_filled_in(talk):
    assert "**세금 비율**" in talk(
        "A사는 세트당 3만원 부가세 별도, B사는 세트당 3만 2천원 부가세 포함이야. 30세트면 어디가 저렴해?"
    )
    assert "**B가 30,000원 적어요.**" in talk("부가세 10%면?")


def test_no_quote_yet_is_not_searched(talk):
    assert "아직 셈한 견적이 없어요" in talk("10만원 할인되면?")
    assert "아직 셈한 견적이 없어요" in talk("둘 중 어디가 싸?")
    assert talk.calls == []


@pytest.mark.parametrize(
    "text",
    [
        "비타민 C 3만원 이하 추천해줘",
        "A는 6천 원, B는 8천 원이네. A가 낫지?",
        "A급 한우 3만원, B급 한우 2만원 어디가 싸?",
        "한우 1kg 5만원, 2kg 9만원 중에 뭐가 싸?",
        "사과는 3만원, 배는 2만원인데 뭐가 싸?",
        "할인하는 사과 찾아줘",
        "사과 10% 할인하는 거 있어?",
        "쿠팡에서 3만원 이하 사과",
        "A는 3만원 이하, B는 5만원 이하로 두 그룹 선물 추천해줘",
        "3만원 이하로 할인하는 과일이면 좋겠어",
    ],
)
def test_shopping_is_left_alone(text):
    assert quote.read(text, {}, None) is None
    _, qs = quote.answer(quote.read(ONE, {}, None), {}, None)
    if "견적" not in text and "어디" not in text:
        assert quote.read(text, {}, qs, None, False) is None
