"""2026-12-24 사용자 PDF '왜 이리 비싸요?' — 고른 상품의 값을 가진 숫자로 나눠 보고 견준다. 모르는 것(원가·품질)만 모른다고 한다.
고르는 법만 물었을 때 384개 13만 원·400개 17만 원 묶음을 먼저 권하지 않는다."""

import pytest

from app.services.chat import explain, price_why
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md
from tests.services.chat.test_shop_ask_2026_12_16 import svc

GIM = [
    _cp("곰곰 광천 도시락김", 10990, 902),
    _cp("소문난삼부자 재래 식탁김, 15g, 30개", 26630, 901),
    _cp("광천김 참 재래 도시락김, 5g, 384개", 130490, 903),
    _cp("광천김 바삭바삭 파래김, 4g, 400개", 172500, 904),
    _cp("동원 양반 도시락김 세트", 15900, 905),
    _cp("성경 재래 조미김", 12900, 906),
    _cp("지도표 조미김 선물", 22900, 907),
]
WEIPA = [
    _cp("웨이파 오리지날 페이스트형 500g", 17400, 911),
    _cp("웨이파 프리미엄 페이스트형 250g", 14100, 912),
]


class Talk:
    def __init__(self, db, table, first):
        self.s, self.shop = svc(db, table)
        self.sid, self.cards = None, {}
        self.first = self.say(first)

    def say(self, text, pick=None):
        key = next((k for t, k in self.cards.items() if pick in t), None) if pick else None
        assert key or not pick
        r = self.s.handle(self.sid, message=text, about=key)
        self.sid = r["session_id"]
        for b in r["blocks"]:
            if b["type"] == "product_list":
                self.cards.update({x["title"]: x["key"] for x in b["data"]["items"]})
        return r

    def lists(self, r):
        return [b["data"] for b in r["blocks"] if b["type"] == "product_list"]


@pytest.fixture
def gim(sqlite_db):
    return Talk(sqlite_db, {"조미김": GIM}, "조미김 고를 때 뭘 봐야 해?")


@pytest.fixture
def weipa(sqlite_db):
    return Talk(sqlite_db, {"웨이파": WEIPA}, "웨이파 추천해줘")


# ── 고른 상품의 값 ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "ask", ["왜 이리 비싸요?", "이 김 왜 이렇게 비싸요?", "가격이 좀 이상해요", "좀 비싼 거 아니에요?"]
)
def test_why_expensive_uses_numbers_we_have(gim, ask):
    calls = len(gim.shop.calls)
    r = gim.say(ask, "384개")
    text = md(r)
    for fact in ("384개", "1.92kg", "약 340원", "6,796원", "5,918원", "878원(약 15%) 비싸요", "26,630원"):
        assert fact in text
    assert "한 번에 사는 양(1.92kg)이 많아서" in text and "같은 양으로 견줘도 더 비싼 편" in text
    assert "원가" in text and "자료에 없어요" in text  # 모르는 것은 모른다고
    assert "배송비는 확인되지 않아" in text
    assert "이 정보로는 **확인하지 못해요" not in text
    assert not gim.lists(r) and len(gim.shop.calls) == calls  # 다시 찾거나 카드를 늘어놓지 않는다


def test_small_pack_that_costs_less_but_is_dearer_per_amount(weipa):
    text = md(weipa.say("왜 이리 비싸요?", "250g"))
    assert "비싼 편이 맞아요" in text and "3,300원 적지만" in text and "2,160원(약 62%) 비싸요" in text


def test_cheapest_per_amount_is_not_called_expensive(weipa):
    text = md(weipa.say("왜 비싸요?", "500g"))
    assert "비싼 편은 아니에요" in text and "비싼 편이 맞아요" not in text


def test_unknown_amount_is_not_judged(gim):
    text = md(gim.say("왜 이리 비싸요?", "동원 양반"))
    assert "아직 말씀드리기 어려워요" in text and "15,900원" in text and "3번째로 낮지만" in text
    assert "100g당 **" not in text


@pytest.mark.parametrize(
    ("ask", "want", "never"),
    [
        ("한 봉지에 십삼만 원이에요?", "384개를 모두 합친 값", "확인하지 못해요"),
        ("단가도 싼 거예요?", "가장 싼 편이 아니에요", "이 정보로는"),
        ("맛있어서 비싼 건가요?", "그래서 비싼 건지는 확인하지 못했어요", "고급이라"),
        ("우리 집은 둘인데 너무 많네", "소문난삼부자", "이 정보로는"),
        ("예산은 그대로 두고 양만 줄여줘", "소문난삼부자", "이 정보로는"),
        ("설명만 해달랬지 다른 거 찾으란 건 아니야", "새로 찾지 않고", "못했어요. 아래처럼"),
        ("원가가 얼마야?", "저희가 알 수 없어요", "이 정보로는"),
        ("어제보다 올랐어?", "지난 가격 기록이 없어요", "이 정보로는"),
        ("더 싼 거 있어요?", "100g당 5,918원", "이 정보로는"),
        ("뭐가 달라요?", "15g짜리 30개", "이 정보로는"),
        ("왜 이걸 추천했어요?", "대용량(384개)", "소문난삼부자"),
    ],
)
def test_other_questions_about_the_picked_product(gim, ask, want, never):
    r = gim.say(ask, "384개")
    assert want in md(r) and never not in md(r)
    assert not gim.lists(r)


@pytest.mark.parametrize("ask", ["단백질 많은 거예요?", "보관은 어떻게 해요?", "딸기는 왜 비싸요?"])
def test_other_topics_are_not_price_talk(gim, ask):
    assert "나눠 보면" not in md(gim.say(ask, "384개"))


def test_unanswerable_question_does_not_invite_the_same_question(gim):
    text = md(gim.say("이거 우리 동네에서 유명해요?", "384개"))
    assert "확인하지 못해요" in text and "값, 양, 보관" not in text


@pytest.mark.parametrize("budget", ["3만원 이하", "3만원 이하로", "3만원 이하로 골라줘"])
def test_budget_after_the_answer_picks_again_from_the_list(gim, budget):
    gim.say("왜 이리 비싸요?", "384개")
    r = gim.say(budget, "384개")  # 화면에서는 고른 상품이 그대로 남아 있다
    assert r["stage"] == "shopping_budget" and "소문난삼부자" in str(gim.lists(r)[0])


def test_order_chip_with_picked_product_reorders_the_list(gim):
    assert gim.say("가격 낮은 순으로", "384개")["stage"] == "shopping_followup"


# ── 상품을 고르지 않고 물었을 때 ────────────────────────────────────────────────────────────
def test_number_in_the_question_picks_that_product(gim):
    r = gim.say("7번은 왜 이리 비싸요?")
    assert "파래김, 4g, 400개** 말씀이시죠" in md(r) and not gim.lists(r)


def test_without_a_product_asks_which_one_then_takes_the_number(gim):
    assert "어느 상품이 비싸게 느껴지셨어요?" in md(gim.say("왜 이리 비싸요?"))
    assert "소문난삼부자 재래 식탁김, 15g, 30개** 말씀이시죠" in md(gim.say("2번"))


def test_too_expensive_still_reorders(gim):
    assert gim.say("너무 비싼데")["stage"] == "buy_pricey"


# ── 큰 묶음 ───────────────────────────────────────────────────────────────────────────
def test_huge_packs_are_folded_when_only_asking_how_to_choose(gim):
    first, *rest = gim.lists(gim.first)
    assert not any(x["price"] > 100_000 for x in first["items"])
    folded = next(x for x in rest if "대용량" in (x.get("title") or ""))
    assert [x["price"] for x in folded["items"]] == [130490, 172500]


def test_huge_packs_come_back_when_asked(sqlite_db):
    t = Talk(sqlite_db, {"조미김": GIM, "대용량 조미김": GIM}, "대용량 조미김 추천해줘")
    assert any("384개" in x["title"] for x in t.lists(t.first)[0]["items"])


def _bulk(title, price, ask=""):
    return explain.bulk_size(explain.enrich({"title": title, "price": price, "mall": "쿠팡", "url": title}, {}), ask)


@pytest.mark.parametrize(
    ("title", "price", "bulk"),
    [
        ("재래 도시락김, 5g, 72개", 19900, False),
        ("재래 도시락김, 5g, 384개", 130490, True),
        ("종가 포기김치 3kg", 29900, False),  # '김치'는 김이 아니다
        ("김치만두 1.4kg", 9900, False),
        ("모둠 튀김 1.2kg", 12900, False),
        ("커피믹스 12g, 220개", 31900, False),  # 개수가 많아도 집에서 흔히 사는 값
        ("홍삼 스틱 10g, 300개", 189000, True),
    ],
)
def test_bulk_by_seaweed_weight_or_many_pieces(title, price, bulk):
    assert bool(_bulk(title, price)) is bulk


def test_reads_only_price_and_amount_words():
    assert price_why.read("이거 맛있어요?") is None
    assert price_why.read("착한 가격 맞아요?") == "why"
    assert price_why.read("완전 비싼데요") == "why"
    assert price_why.read("설탕이 너무 많지 않아요?") is None


# ── 상품을 고르지 않고 단가를 물었을 때 — '단가'의 '단'을 단맛으로 읽었다 ─────────────────────────────────
@pytest.mark.parametrize(
    "ask",
    ["단가도 싼 거예요?", "단가는 어때요?", "단가가 제일 싼 건 뭐예요?", "100g당 얼마예요?", "양에 비해 싼 거예요?"],
)
def test_unit_price_of_the_list(gim, ask):
    calls = len(gim.shop.calls)
    text = md(gim.say(ask))
    assert "단맛" not in text and "5,918원으로 가장 싸요" in text
    assert "나머지 4개는 양이 분명하지 않거나" in text
    assert len(gim.shop.calls) == calls


def test_unit_price_of_a_numbered_product(gim):
    text = md(gim.say("6번 단가는 싼 편이에요?"))
    assert "384개** 말씀이시죠" in text and "가장 싼 편이 아니에요" in text


def test_unit_price_when_no_amount_is_known(sqlite_db):
    t = Talk(sqlite_db, {"조미김": [GIM[0], *GIM[4:]]}, "조미김 추천해줘")
    assert "아직 말씀드리기 어려워요" in md(t.say("단가도 싼 거예요?"))


def test_order_by_unit_price(gim):
    r = gim.say("단가 낮은 순으로")
    assert r["stage"] == "shopping_followup" and "100g당 가격 낮은 순" in md(r)


@pytest.mark.parametrize("ask", ["이거 단가요?", "너무 달지 않아요?"])
def test_sweetness_is_still_sweetness(gim, ask):
    assert "단맛은" in md(gim.say(ask))


# ── 작은 묶음을 권할 때 같은 양의 값도 말한다 (2026-12-24 사이트 확인에서 빠져 있던 말) ──────────────
SMALL_DEARER = [
    _cp("소문난삼부자 재래 식탁김, 15g, 30개", 26630, 921),
    _cp("광천김 3대째 달인 재래 전장김, 20g, 10개", 13710, 922),
    _cp("지도표성경 재래 전장김, 37g, 10개", 23310, 923),
]


@pytest.mark.parametrize("ask", ["왜 이리 비싸요?", "단가도 싼 거예요?", "맛있어서 비싼 거예요?"])
def test_small_pack_says_it_costs_more_per_100g(sqlite_db, ask):
    t = Talk(sqlite_db, {"조미김": SMALL_DEARER}, "조미김 추천해줘")
    got = md(t.say(ask, pick="소문난삼부자"))
    assert "내는 돈은 적어요. 다만 100g당으로는 6,855원이라 고르신 상품보다 937원 더 비싸요." in got
    assert "부담이 적어요" not in got


def test_small_pack_that_is_cheaper_per_100g_has_no_warning(gim):
    got = md(gim.say("왜 이리 비싸요?", pick="384개"))
    assert "작은 묶음이 부담이 적어요" in got and "더 비싸요" not in got


# ── 다듬은 문구: 잘린 상품명·배송비 안내 (2026-12-24 사이트 확인) ─────────────────────────────
@pytest.mark.parametrize(
    "title, want",
    [
        ("광천김 3대째 달인 재래 전장김, 20g, 10개", "광천김 3대째 달인 재래 전장김, 20g, 10개"),
        ("지도표성경 재래 전장김, 37g, 5개", "지도표성경 재래 전장김, 37g, 5개"),
        (
            "국내산 햇김으로 두 번 구운 고소한 바삭바삭 재래 도시락김, 5g, 384개",
            "국내산 햇김으로 두 번 구운…, 5g, 384개",
        ),
        ("곰곰 광천 도시락김", "곰곰 광천 도시락김"),
        ("", ""),
    ],
)
def test_short_title_keeps_amount(title, want):
    assert price_why.short(title) == want


def test_short_title_never_stops_inside_a_number():
    got = price_why.short("바삭바삭 고소한 재래 도시락김 선물세트 1200g 대용량 선물용 명절 특가 구성")
    assert got == "바삭바삭 고소한 재래 도시락김 선물세트…"


def test_shipping_note_says_shipping_was_left_out(sqlite_db):
    t = Talk(sqlite_db, {"조미김": SMALL_DEARER}, "조미김 추천해줘")
    for ask in ("단가도 싼 거예요?", "왜 이리 비싸요?"):
        got = md(t.say(ask))
        assert "배송비는 확인되지 않아 빼고 셈했어요." in got
        assert "상품은 빼고 셈한" not in got
    assert "20g, 10개" in got


def test_shipping_note_when_only_some_are_known():
    known = {"shipping_status": "confirmed", "total": 1000}
    assert price_why._ship_all([known, {}]) == "배송비가 확인되지 않은 상품은 배송비를 빼고 셈한 값이에요."
    assert price_why._ship_all([known]) == "배송비까지 더한 금액이에요."
