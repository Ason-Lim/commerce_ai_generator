"""'밀푀유나베, 직접 만들까 밀키트로 살까?' — 둘을 나란히 놓고 어느 쪽인지 묻는다 (2026-12-28)."""

import pytest

from app.services.chat import ask_first as af
from app.services.chat import make_or_buy as mb
from app.services.trends import card_plan as cp
from scripts import verify_trend_examples as vte
from tests.services.chat.test_ask_first_2026_12_28 import chips, says
from tests.services.chat.test_kit_people_2026_12_26 import NABE, item, lists, talk

ASK = "밀푀유나베, 직접 만들까 밀키트로 살까?"


@pytest.mark.parametrize(
    "text,name",
    [
        (ASK, "밀푀유나베"),
        ("된장찌개 직접 끓일까 사 먹을까?", "된장찌개"),
        ("오늘 저녁에 부대찌개 만들어 먹을지 밀키트 살지 고민이야", "부대찌개"),
        ("밀푀유나베 밀키트랑 직접 만드는 거랑 뭐가 나아?", "밀푀유나베"),
        ("떡볶이는 사는 게 나아 만드는 게 나아?", "떡볶이"),
        ("밀푀유나베 밀키트 추천해 줘", None),
        ("밀푀유나베 밀키트 말고 직접 만들래", None),
        ("밀푀유나베 만드는 법 알려줘", None),
        ("사는 것보다 만드는 게 나을까?", None),  # 이름이 없으면 앞에서 보던 음식으로 (carry_dish)
        ("삼겹살 직접 구워 먹을까 사 먹을까?", None),  # 재료는 레시피가 하나로 정해지지 않는다
        ("김치찌개랑 된장찌개 중에 뭐가 좋을까?", None),
    ],
)
def test_reads_only_make_or_buy_with_a_dish(text, name):
    assert mb.dish(text) == name


def test_both_sides_then_one_question(sqlite_db):
    r = talk(sqlite_db, NABE, ASK)[0]
    assert "**2인분 16,900원**부터" in says(r) and "직접 만들면" in says(r)
    assert chips(r)[0] == ["직접 만들래", "밀키트로 살래"] and af.asked(r["blocks"])
    assert len(lists(r)[0]["items"]) <= 3 and "사셔도 괜찮아요" not in says(r)
    assert r["blocks"][0]["data"].get("affiliate")


def test_buy_side_goes_to_people_packs_and_sides(sqlite_db):
    _, buy, four, sides = talk(sqlite_db, NABE, ASK, "밀키트로 살래", "4명이에요", "곁들임도 알려줘")
    assert "몇 분이 드시나요?" in says(buy) and chips(buy) == [af.PEOPLE]
    assert four["stage"] == "shopping" and lists(four) and [af.SIDES_CHIP] in chips(four)
    assert sides["stage"] == "ask_sides"


def test_people_right_after_the_first_answer(sqlite_db):
    assert talk(sqlite_db, NABE, ASK, "4명이에요")[1]["stage"] == "shopping"


def test_make_side_opens_that_dish(sqlite_db):
    assert "**밀푀유나베**" in says(talk(sqlite_db, NABE, ASK, "직접 만들래")[1])


def test_other_dish_price_is_not_quoted(sqlite_db):
    r = talk(sqlite_db, NABE, "된장찌개 직접 끓일까 사 먹을까?")[0]
    assert "찾지 못했어요" in says(r) and "16,900" not in says(r) and not lists(r)
    assert chips(r) == [["된장찌개 레시피 알려줘"]]


def test_price_question_does_not_claim_a_winner(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트랑 직접 만드는 거 중에 뭐가 더 저렴해?")[0]
    assert "아직 말씀드릴 수 없어요" in says(r)


def test_price_comes_from_a_written_size():
    c = lambda title, price: {"title": title, "price": price}  # noqa: E731
    assert mb.from_kits([c("떡볶이 소스 2인분", 1900)]) is None
    assert mb.from_kits([c("한돈 제육볶음 700g", 10900), c("제육볶음 2인분 밀키트", 9900)]) == "2인분 9,900원"
    assert mb.from_kits([c("제육볶음 700g", 10900), c("제육볶음 2인분", 12900)]) == "700g 10,900원"  # 더 싼 것이 있으면 그 값
    assert mb.from_kits([c("된장찌개", 8900)]) == "8,900원"


def test_quoted_price_is_one_of_the_shown_products(sqlite_db):
    """맥 확인: 접힌 칸의 1인분 2,300원을 시작 가격으로 말했다."""
    r = talk(sqlite_db, TTEOK, "떡볶이, 직접 만들까 밀키트로 살까?")[0]
    shown = lists(r)[0]["items"]
    assert any(f"{c['price']:,}원" in says(r) for c in shown)


TTEOK = [
    item("아워홈 국물 떡볶이 420g x 2개", 5590, 1, is_rocket=True),
    item("사과떡볶이 밀떡팩 순한맛 820g", 8160, 2, is_rocket=True),
    item("아워홈 국물 떡볶이 420g", 2800, 3, is_rocket=True),
    item("즉석 떡볶이 2~3인분 600g", 6900, 4),
    item("쌀떡볶이 2인분 500g", 7900, 5),
]


def test_promised_packs_and_totals_are_shown(sqlite_db):
    """맥 확인: 인분이 안 적힌 상품이 앞에 나와 견주겠다던 팩 수와 합계가 없었다."""
    four = talk(sqlite_db, TTEOK, "떡볶이, 직접 만들까 밀키트로 살까?", "밀키트로 살래", "4명이에요")[2]
    first = lists(four)[0]["items"]
    assert ["인분" in c["title"] for c in first] == [True, True]
    assert "2팩, 상품가 합계 13,800원" in says(four) and "2팩, 상품가 합계 15,800원" in says(four)
    assert [c["rank"] for b in lists(four) for c in b["items"]] == [1, 2, 3, 4, 5]
    assert "확인된 상품은 없어요" not in says(four)


def test_dish_without_the_word_kit_is_searched_by_name(sqlite_db, monkeypatch):
    """맥 확인: '감바스 밀키트를 찾지 못했어요' 바로 아래에 감바스 상품이 나왔다."""
    from tests.dialog_eval.world import World

    w, asked = World(sqlite_db), []
    goods = [item("프레시지 더큰 감바스 알 아히요 520g", 16900, 1), item("감바스 알아히요 2인분", 12900, 2)]

    def shopping(query, priority, session_id):
        asked.append(query)
        return {"items": [] if len(asked) == 1 else [dict(i) for i in goods], "recommendation_path": "canonical_provider"}

    w.s.shopping = shopping
    r = w.s.handle(None, message="감바스, 직접 만들까 밀키트로 살까?")
    assert lists(r) and "**감바스 밀키트** 관련 상품을 찾지 못했어요" not in says(r)
    assert "'감바스'로 찾은 상품이에요" in says(r) and af.asked(r["blocks"]), asked


@pytest.mark.parametrize("kw,ok", [("밀푀유나베", True), ("떡볶이", True), ("전복", False), ("만두", False), ("총각김치", False), ("한우선물세트", False)])
def test_card_only_for_dishes_sold_as_kits(kw, ok):
    assert cp.fits(cp.BY_ID["f_make"], cp.kinds_of(kw)) is ok


def test_card_needs_the_answer_to_compare(sqlite_db):
    card = {"keyword": "밀푀유나베", "question": cp.fill(cp.BY_ID["f_make"].text, "밀푀유나베")}
    assert card["question"] == ASK
    asked, plain = talk(sqlite_db, NABE, ASK)[0], talk(sqlite_db, NABE, "밀푀유나베 밀키트 추천해 줘")[0]
    assert vte.answer_problems(card, asked) == []
    assert "답이 직접 만들기와 밀키트를 견주지 않음" in vte.answer_problems(card, plain)


def test_tteokbokki_keeps_its_name():
    from app.services.chat.service import shopping_terms

    assert shopping_terms("떡볶이 밀키트 추천해 줘")[0] == "떡볶이"


@pytest.mark.parametrize(
    "title,packs",
    [
        ("추억의 맛 떡볶이밀키트(2~3인분), 3세트", None),  # 하나가 2~3인분인지 모두인지 모른다
        ("떡볶이 2인분 500g x 2개", None),
        ("추억의 맛 떡볶이밀키트(2~3인분), 1세트", (2, 2)),
        ("밀푀유나베 2인분 1.2kg, 1개", (2, 2)),
        ("부대찌개 1kg 2팩 4~6인분", (1, 1)),  # 적힌 것만으로 이미 넉넉하다
        ("만두전골 2인분 만두 20개입", (2, 2)),
    ],
)
def test_bundle_is_not_multiplied(title, packs):
    from app.services.chat import kit_compare, kit_first

    assert kit_compare.packs(title, 4) == packs
    if packs is None:
        assert kit_first.marks({"title": title, "price": 1}, {"people": 4})["people"][0] == 1


def test_buy_side_always_offers_a_next_step(sqlite_db):
    goods = [item("쿠치나 감바스 460g", 10990, 1), item("애슐리 감바스 1~2인분", 11290, 2), item("관자 감바스 420g", 11990, 3)]
    first, buy = talk(sqlite_db, goods, "감바스, 직접 만들까 밀키트로 살까?", "밀키트로 살래")
    assert "10,990원**부터" in says(first) and chips(buy)
