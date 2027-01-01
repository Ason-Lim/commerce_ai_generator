"""첫 답에서 하나만 묻고, 고른 답으로 추천을 바꾼다 (2026-12-28 사용자 '1번부터 시작합니다')."""

import pytest

from app.services.chat import ask_first as af
from app.services.chat.service import shopping_terms
from tests.services.chat.test_kit_people_2026_12_26 import NABE, item, lists, talk

HANWOO = [
    item("한우 선물세트 1++ 등심 채끝 1kg 보자기 포장", 189000, 1),
    item("횡성한우 선물세트 불고기 국거리 1.2kg", 89000, 2, is_rocket=True),
    item("한우 등심 구이용 500g", 45000, 3),
    item("한우 명품 갈비 선물세트 2kg", 250000, 4),
    item("한우 사골 곰탕 선물세트 10팩", 59000, 5),
    item("한우 정육세트 실속 선물 900g", 69000, 6),
]
JEON = [
    item("완도 활전복 1kg 14-15미", 29900, 11),
    item("활전복 특대 1kg 8미 선물용", 49900, 12),
    item("손질 전복 400g 냉동", 15900, 13),
    item("완도 전복 소 500g 죽용", 14900, 14),
    item("활전복 중 1kg 10-12미 구이용", 35900, 15),
]


def chips(r):
    return [b["data"]["items"] for b in r["blocks"] if b["type"] == "chips"]


def titles(r, i=0):
    return [c["title"] for c in lists(r)[i]["items"]]


def says(r):
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def test_gift_asks_who_then_budget_and_each_answer_changes_the_list(sqlite_db):
    first, who, cap = talk(sqlite_db, HANWOO, "한우 선물 추천해 줘", "직장", "10만 원 이하")
    assert chips(first) == [["부모님", "직장", "친구"]] and len(titles(first)) == 3  # 질문 하나, 상품 셋
    assert first["blocks"][0]["data"].get("affiliate") and "누구께 드리나요?" in first["blocks"][1]["data"]["md"]
    assert "3개를 골랐어요" in says(first) and "예산이 있으면" not in says(first)
    assert "10팩" in titles(who)[0] and "개별 포장" in says(who)
    assert "예산은 어느 정도로" in says(who) and chips(who)[0][-1] == "예산은 상관없어"
    assert "직장 분께 드릴 선물" in says(cap) and "10만원 이하" in says(cap)
    shown = [c for c in lists(cap)[0]["items"]]
    assert all(c["price"] <= 100000 for c in shown) and "구이용" not in str(titles(cap))
    assert "예산은 어느 정도로" not in says(cap)


def test_every_product_stays_and_numbers_do_not_change(sqlite_db):
    for r in talk(sqlite_db, HANWOO, "한우 선물 추천해 줘", "부모님"):
        got = [c["rank"] for block in lists(r) for c in block["items"]]
        assert got == list(range(1, len(HANWOO) + 1))


def test_reasons_match_the_new_order(sqlite_db):
    r = talk(sqlite_db, HANWOO, "한우 선물 추천해 줘", "직장")[1]
    body = str(r["blocks"])
    assert "추천 자리에는 넣지 않았어요" not in body and "1번보다" not in body and "100g당 가격으로 견주고" not in body
    assert "'선물세트'·'10팩' 표기" in lists(r)[0]["items"][0]["why"][0]["text"] and "선물 표기" in says(r)


def test_who_and_budget_in_one_answer(sqlite_db):
    r = talk(sqlite_db, HANWOO, "한우를 선물하려고 해. 받는 분과 예산을 확인해서 후보를 좁혀 줘", "부모님, 10만 원 정도")[1]
    assert "부모님께 드릴 선물" in says(r) and "10만원 정도" in says(r)
    assert "예산은 어느 정도로" not in says(r) and "확실하지 않아" not in says(r)


def test_who_already_said_goes_to_budget(sqlite_db):
    first, any_cap = talk(sqlite_db, HANWOO, "어른께 드릴 한우 선물 추천해 줘", "예산은 상관없어")
    assert "어른께 드릴 선물" in says(first) and "누구께" not in says(first) and "'한우' 후보" in says(first)
    assert "선물 표기" in says(any_cap) and not [c for c in chips(any_cap) if "만 원 이하" in str(c)]


def test_not_asked_twice_and_other_talk_goes_its_own_way(sqlite_db):
    out = talk(sqlite_db, HANWOO, "한우 선물 추천해 줘", "가격 낮은 순으로", "한우 선물 추천해 줘")
    assert out[1]["stage"] == "shopping_followup" and "누구께" not in says(out[1]) + says(out[2])


def test_plain_ask_has_no_question(sqlite_db):
    r = talk(sqlite_db, HANWOO, "한우 추천해 줘")[0]
    assert "누구께" not in says(r) and "예산이 있으면" in says(r)


def test_family_asks_people_then_offers_sides(sqlite_db):
    a, b, c, d = talk(
        sqlite_db, NABE, "밀푀유나베로 가족 식사 준비하려는데 상품 추천해 줘", "4명이에요", "곁들임도 알려줘", "두 번째 걸로 할게"
    )
    assert chips(a) == [af.PEOPLE] and "'밀푀유나베' 후보" in says(a)
    assert "3~4인분" in titles(b)[0] and [af.SIDES_CHIP] in chips(b)
    assert c["stage"] == "ask_sides" and len(chips(c)[0]) == 3 and "국물 없는 반찬" in says(c)
    assert str(d["stage"]).startswith("recipe") and "골라 두었어요" not in says(d)


def test_people_is_not_asked_when_titles_have_no_servings(sqlite_db):
    r = talk(sqlite_db, HANWOO, "온 가족이 먹을 한우 추천해 줘")[0]
    assert "몇 분이" not in says(r)


def test_first_time_offers_only_what_titles_can_answer(sqlite_db):
    first, roast, small = talk(sqlite_db, JEON, "전복 처음 사 보는데 어떤 걸 추천해?", "구이로 먹을 거야", "적은 양부터 볼래")
    assert chips(first) == [["구이로 먹을래", "죽으로 먹을래", "회로 먹을래", "아직 안 정했어"]]      # 쓰임부터 (use_pick.py)
    left = talk(sqlite_db, JEON, "전복 처음 사 보는데 어떤 걸 추천해?", "아직 안 정했어")[1]
    assert chips(left)[0][:2] == ["적은 양부터 볼래", "손질된 걸로 볼래"] and "천천히 정하셔도" in says(left)
    assert "구이용" in titles(roast)[0] and "구이용으로 볼래" not in str(chips(roast))
    assert "손질" in titles(small)[0] and "구이용" in titles(small)[1]  # 고른 쓰임에 맞는 둘을 앞에 둔 채 양이 적은 것부터


def test_small_first_really_changes_the_list(sqlite_db):
    """맥 확인: 앞 셋이 모두 1kg이고 적은 구성은 냉동이라 뒤에 남아 그대로였다."""
    shelf = [
        item("대활전복 1kg 완도", 29900, 41),
        item("활전복 특대 1kg", 33000, 42),
        item("왕특대 활전복 1kg", 41400, 43),
        item("손질 전복 3미 냉동", 15380, 44),
        item("냉동 전복 2개입", 13900, 45),
    ]
    _first, left, r = talk(sqlite_db, shelf, "전복 처음 사 보는데 어떤 걸 추천해?", "아직 안 정했어", "적은 양부터 볼래")
    assert af.SMALL in chips(left)[0]
    assert all("냉동" in t for t in titles(r)[:2]) and "냉동 상품" in says(r) and "중량을 판매처에서 확인" in says(r)


def test_button_that_changes_nothing_is_not_shown():
    from app.services.chat import explain

    cards = [explain.enrich({"key": str(i), "title": t, "price": 9900}, {}) for i, t in enumerate(["전복 500g", "전복 1kg", "전복 1kg 특대", "전복 2kg"])]
    assert af.SMALL not in af.first_chips(cards)
    assert af.SMALL in af.first_chips(cards[::-1])


def test_small_pack_with_unclear_weight_goes_before_1kg():
    from app.services.chat import explain

    names = ["대활전복 1kg", "슬라이스 전복살 4mm 2개입 (냉동), 1개, 100g", "손질전복 3미 냉동 160g", "전복 1kg 2개입"]
    cards = [explain.enrich({"key": str(i), "title": t, "price": 9900}, {}) for i, t in enumerate(names)]
    key, _md = af.small_order(cards, None)
    order = [c["title"] for c in sorted(cards, key=key)]
    assert order.index(names[1]) < order.index(names[0]) and "2개입 (냉동)" not in order[-1]


def test_same_order_is_said_plainly(sqlite_db):
    shelf = [item("한우 선물세트 1kg", 50000, 51), item("한우 선물세트 1.2kg", 80000, 52), item("한우 선물세트 1.5kg", 120000, 53)]
    r = talk(sqlite_db, shelf, "한우 선물 추천해 줘", "부모님")[1]
    assert "순서가 그대로예요" in says(r) and "다시 골랐어요" not in says(r)


@pytest.mark.parametrize("switch", ["on", "off"])
def test_gift_ask_ending_with_narrow_word(sqlite_db, monkeypatch, switch):
    monkeypatch.setenv("CHAT_NARROW", switch)
    out = talk(sqlite_db, HANWOO, "한우를 선물하려고 해. 받는 분과 예산을 확인해서 좁혀 줘", "직장", "이제 좁혀서 보여 줘")
    assert "누구께 드리나요?" in says(out[0]) and "직장 분께 드릴 선물" in says(out[1])
    assert (out[2]["stage"] == "narrow_recap") is (switch == "on")


def test_unmarked_use_is_said_plainly(sqlite_db):
    r = talk(sqlite_db, JEON, "전복 처음 사 보는데 어떤 걸 추천해?", "횟감으로 볼래")[1]
    assert "표기가 있는 것은 없어요" in says(r) and "'회' 표기" not in says(r)
    assert not any(w in str(titles(r)) for w in ("냉동", "죽용"))      # 날로 먹기와 다른 표기는 뒤로


def test_menu_list_then_first_one_opens_that_recipe(sqlite_db):
    a, b = talk(sqlite_db, [], "버섯으로 만들 수 있는 메뉴 세 가지 추천해 줘", "첫 번째 걸로 할게")
    assert "1. **버섯볶음**" in says(a) and "'번째'" not in says(b) and str(b["stage"]).startswith("recipe")


def test_first_one_after_products_still_picks_the_product(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트 추천해 줘", "첫 번째 걸로 할게")[1]
    assert r["stage"] == "list_chosen_take"


@pytest.mark.parametrize(
    "text,food",
    [
        ("어른께 드릴 한우 선물 추천해 줘", "한우"),
        ("설 선물로 드릴 한우선물세트 추천해 줘", "한우선물세트"),
        ("직장 동료에게 선물할 곶감 추천해 줘", "곶감"),
        ("밀푀유나베로 가족 식사 준비하려는데 추천해 줘", "밀푀유나베"),
        ("부모님께 드릴 사과 추천해 줘", "사과"),
    ],
)
def test_who_is_not_searched_as_food(text, food):
    assert shopping_terms(text)[0] == food


@pytest.mark.parametrize(
    "text,name",
    [("첫 번째 걸로", "가"), ("2번으로 할게", "나"), ("세 번째 레시피 알려줘", "다"), ("첫 번째 장은 탔어", None), ("네 번째 걸로 할게", None), ("두 번째 상품 비교", None)],
)
def test_nth(text, name):
    assert af.nth(text, ["가", "나", "다"]) == name


def test_ai_menu_answer_is_remembered():
    from app.services.chat import blocks as B

    md = "새로 사지 않고 생각해 봤어요.\n\n- **버섯전골**: 끓여요\n- **버섯덮밥**: 볶아요"
    assert af.listed("버섯으로 만들 메뉴 두 가지", {"stage": "fr_cook", "blocks": [B.text(md)]}) == ["버섯전골", "버섯덮밥"]
    assert af.listed("버섯 추천해 줘", {"stage": "shopping", "blocks": [B.text(md), B.product_list([])]}) == []


def test_no_question_when_asked_not_to(sqlite_db):
    r = talk(sqlite_db, HANWOO, "묻지 말고 한우 선물 골라 추천해 줘")[0]
    assert "누구께" not in says(r) and lists(r)


def test_first_time_without_marks_offers_to_explain(sqlite_db):
    shelf = [item("맛있는 매생이", 9900, 31), item("완도 매생이", 12900, 32)]
    r = talk(sqlite_db, shelf, "매생이 처음 사 보는데 추천해 줘")[0]
    assert "무엇부터 알려 드릴까요?" in says(r) and "고르는 법" in str(chips(r)) and lists(r)


def test_number_is_the_product_when_products_were_shown_too():
    names = ["버섯전골", "버섯덮밥"]
    assert af.nth("2번으로 할게", names, goods=True) is None
    assert af.nth("두 번째 걸로 할게", names, goods=True) == af.nth("2번 메뉴로 할게", names, goods=True) == "버섯덮밥"


def test_unknown_receiver_is_not_a_person():
    from app.services.chat.first_read import _WHO_BLANK

    assert _WHO_BLANK.search("받는 분") and not _WHO_BLANK.search("부모님")


def test_jeonbok_is_not_boknal():
    from app.services.chat.idea_say import _FEST

    assert not _FEST.search("전복 추천해 줘") and _FEST.search("복날에 뭐 먹지") and _FEST.search("초복에 먹을 거 추천")


FRUIT = [
    item("제주 황금향 선물세트 2.5kg", 35900, 31),
    item("명품 황금향 3kg 선물용", 39900, 32),
    item("황금향 가정용 5kg", 52900, 33),
    item("상주 곶감 선물세트 1.2kg", 32890, 34),
    item("곶감 실속형 1kg", 16400, 35),
    item("반건시 곶감 선물세트 20팩", 74500, 36),
]


def test_mixed_fruit_gift_also_asks_who(sqlite_db, monkeypatch):
    """맥 확인: '과일선물세트'는 과일마다 나눠 보여 주는 답이라 묻지 않았다."""
    from app.services.chat import shop_ask

    # 과일 후보는 달마다 다르다 (1월은 레드향) — 시험 상품(황금향·곶감)에 맞춰 12월로 둔다
    plan = shop_ask._plan
    monkeypatch.setattr(shop_ask, "_plan", lambda t, group, _month: plan(t, group, 12))
    first, who, cap = talk(sqlite_db, FRUIT, "과일선물세트 추천해 줘", "부모님", "4만 원 이하")
    assert first["stage"] == "shop_broad" and chips(first)[0] == ["부모님", "직장", "친구"]
    assert "부모님께 드릴 선물" in says(who) and "선물" in titles(who)[0]
    assert all(c["price"] <= 40000 for c in lists(cap)[0]["items"])


@pytest.mark.parametrize("cap", ["4만 원 이하", "1만 원 이하"])
def test_over_budget_gift_is_not_a_pick(sqlite_db, cap):
    """예산 안 상품이 하나뿐이면 74,500원 상품이 추천 자리를 채웠다."""
    goods = [FRUIT[3], FRUIT[5]]
    r = talk(sqlite_db, goods, "곶감 선물세트 추천해 줘", "부모님", cap)[-1]
    if cap.startswith("4"):
        picks, over = lists(r)
        assert [c["price"] for c in picks["items"]] == [32890]
        assert over["title"].startswith("예산 밖 상품 1개") and [c["price"] for c in over["items"]] == [74500]
    else:  # 예산 안에 하나도 없으면 추천이 아니라고 밝히고 싼 것부터 보인다
        assert lists(r)[0]["title"].startswith("조건에 맞지 않아요") and lists(r)[0]["items"][0]["price"] == 32890


def test_family_answer_does_not_claim_100g_order(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베, 온 가족이 먹을 밀키트 추천해 줘")[0]
    assert "인분 표기**를 먼저 보고" in says(r) and "100g당 가격으로 견주고" not in says(r)


@pytest.mark.parametrize(
    "ask",
    [
        "요즘 많이 찾는 전복, 나한테 맞는 걸로 보여줘",
        "전복 여러 번 사 봤는데 이번엔 어떤 걸 살까?",
        "전복 자주 사 먹어요. 추천해 줘",
        "전복 여러 번 사 봤어. 이번에는 어떤 걸 살까?",
        "전복을 자주 사 먹는데 괜찮은 거 추천해 줘",
        "나 전복 많이 사 봤어",
    ],
)
def test_frequent_buyer_is_not_treated_as_a_beginner(sqlite_db, ask):
    """2026-12-28 사용자: '전복을 여러번 사본 경험이 있는 고객은 어떻게 하나요?'"""
    first, roast = talk(sqlite_db, JEON, ask, "구이용으로 볼래")
    assert "구이로 먹을래" in chips(first)[0] and "처음" not in says(first) and "하나만 여쭐게요" in says(first)
    assert "구이용" in titles(roast)[0]


def test_beginner_question_can_be_corrected(sqlite_db):
    for said in ("여러 번 사 봤어", "여러 번 사 봤어요. 상품만 보여줘", "나 전복 자주 사 먹어"):
        _a, b, c = talk(sqlite_db, JEON, "전복 처음 사 보는데 어떤 걸 추천해?", said, "적은 양부터 볼래")
        assert "여러 번 사 보셨군요" in says(b) and "적은 양부터 볼래" in chips(b)[0] and len(titles(b)) == 3 and "양이 적은 순서" in says(c)


def test_other_food_or_talk_is_left_alone():
    assert af.knows_ask("전복 여러 번 사 봤는데 매번 상했어") is None and af.knows_ask("여러 번 사 봤어. 어떤 걸 살까?") is None
    assert af.knows_ask("전복 여러 번 사 봤어요. 이번엔 구이용으로 추천해 줘") == "전복 이번엔 구이용으로 추천해 줘"
    assert af.read("굴 여러 번 사 봤어", {"ask1": {"kind": "first", "food": "전복"}}, "전복") is None


def test_card_sentence_reaches_the_ai_as_a_plain_ask():
    """맥 확인: '용도에 맞는 상품 보여줘'를 AI 가 확인할 수 없는 말로 읽어 네 번 모두 거절했다."""
    from app.services.trends import card_plan as cp

    assert af.knows_ask(cp.fill(cp.BY_ID["r_use"].text, "전복")) == "전복 추천해 줘"
    assert af.knows_ask("전복 자주 사 먹어요. 추천해 줘") == "전복 추천해 줘"


def test_washing_brush_is_not_trimmed():
    import re

    rx = af.MARKS["손질"][2]
    assert not re.search(rx, "활전복 1kg 세척솔 포함") and re.search(rx, "세척 손질 전복 500g") and re.search(rx, "손질전복 3미")


def test_frequent_buyer_can_sort_by_price(sqlite_db):
    _a, left, b = talk(sqlite_db, JEON, "전복 자주 사 먹어요. 추천해 줘", "아직 안 정했어", "가격 낮은 순으로")
    assert chips(left)[0][-1] == af.CHEAP and b["stage"] == "shopping_followup"
    prices = [c["price"] for c in lists(b)[0]["items"]]
    assert prices == sorted(prices)


def test_price_order_keeps_the_choice_and_drops_nothing(sqlite_db):
    shelf = [
        item("활전복 세척솔 포함 1kg", 17900, 41),
        item("자숙 손질전복 3미 냉동 160g", 15380, 42),
        item("손질 전복살 냉동 200g", 13900, 43),
        item("대활전복 1kg", 29900, 44),
    ]
    _a, _b, r = talk(sqlite_db, shelf, "요즘 많이 찾는 전복, 나한테 맞는 걸로 보여줘", "손질된 걸로 볼래", "가격 낮은 순으로")
    assert [c["price"] for c in lists(r)[0]["items"]] == [13900, 15380, 17900] and "'손질'" in says(r)
    assert sum(len(b["items"]) for b in lists(r)) == len(shelf) and "None" not in says(r)
