"""비교하거나 보여 준 메뉴를 기억하고 잇기 (menu_talk.py · menu_shop.py) 와 거꾸로 가던 답."""

from __future__ import annotations

import pytest

from app.services.chat import broad_follow, menu_shop, menu_talk, occasion, people_say, told_now

PAIR = {"names": ["스테이크", "파스타"], "src": "cmp"}


@pytest.mark.parametrize(
    ("said", "act"),
    [
        ("프라이팬 하나밖에 없는데", "facts"),
        ("설거지 적은 쪽으로 골라줘", "pick"),
        ("파스타로 할게", "choose"),
        ("그 메뉴로 살 수 있는 상품 보여줘", "shop"),
        ("팬 하나로 뭘 해야 하는지 알려줘", "steps"),
        ("지금까지 조건 정리해줘", "summary"),
        ("왜 다른 쪽은 덜 추천해?", "less_menu"),
    ],
)
def test_read(said, act):
    assert menu_talk.read(said, PAIR)["acts"][0] == act


@pytest.mark.parametrize("said", ["딸기 추천해줘", "김치찌개 레시피 알려줘", "고마워", "떡볶이 찾아줘", ""])
def test_leaves_other_requests(said):
    assert menu_talk.read(said, PAIR) is None


def test_live_only_right_after():
    st = {"menu": PAIR, "turns": [{"stage": "kinds_compare"}]}
    assert menu_talk.live(st)
    st["turns"].append({"stage": "shopping"})
    assert not menu_talk.live(st, "더 싼 거")
    assert menu_talk.live(st, "아까 고른 메뉴로 다시")


def test_having_meat_does_not_decide_menu():
    m = menu_talk.merge(PAIR, menu_talk.facts("부채살 300g 있어"))
    assert m["have"] == {"부채살": "300g"} and not m.get("pick")
    assert menu_talk.burden("스테이크", m) == menu_talk.burden("스테이크", PAIR)


def test_later_word_wins():
    m = menu_talk.merge(PAIR, menu_talk.facts("버터 있어"))
    m = menu_talk.merge(m, menu_talk.facts("아 버터는 없네"))
    assert "버터" not in m["have"] and m["lack"] == ["버터"]
    m = menu_talk.merge(m, menu_talk.facts("팬 하나만 있어"))
    assert m["one_pan"]
    assert "one_pan" not in menu_talk.merge(m, menu_talk.facts("냄비도 있어"))


def test_allergy_is_not_kept():
    m = menu_talk.merge(
        {"names": ["치킨", "스테이크"], "people": 4}, menu_talk.facts("한 명이 갑각류 알레르기 있어", {"people": 4})
    )
    assert m["people"] == 4 and "알레르기" not in str(m) and "갑각류" not in str(m)


def _c(title, price, fee=None, g=None):
    return {"title": title, "price": price, "shipping_fee": fee, "weight_g": g, "key": title}


def test_shop_counts_packs_and_unknown_shipping():
    m = {"names": ["스테이크"], "pick": "스테이크", "weight": 800, "raw": True, "fresh": True}
    cards = [_c("부채살 스테이크 400g 냉장", 15900, 3000, 400), _c("부채살 800g 냉장", 27900, None, 800), _c("양념 부채살 500g", 9900, 0, 500),
             _c("등심 스테이크 냉동 1kg", 20000, 0, 1000), _c("함박 스테이크 냉장", 5000, 0, 200)]  # fmt: skip
    kept, why = menu_shop.keep(cards, m, 34800)
    assert [c["title"] for c in kept] == ["부채살 스테이크 400g 냉장", "부채살 800g 냉장"]
    assert why == {"양념했거나 익힌 것": 1, "냉동": 1, "다른 종류": 1}
    assert menu_shop.pay(kept[0], 2) == (34800, True) and menu_shop.pay(kept[1], 1) == (27900, False)
    assert menu_shop.keep(cards, m, 34000)[0] == [cards[1]]
    assert "배송비 미확인이라 낼 돈은 미정" in menu_shop.packs_md(kept, m)


def test_nothing_found_does_not_widen():
    m = {"names": ["치킨"], "pick": "치킨"}
    assert "넓히지 않았어요" in menu_shop.md([], m, {"냉동": 2}, 5000, True, False, None)


def test_dish_box_is_not_cake():
    assert (
        menu_shop.keep([_c("케이크 상자 10개", 8900), _c("딸기 케이크 2호", 27900)], {"pick": "케이크"}, None)[0][0][
            "title"
        ]
        == "딸기 케이크 2호"
    )


def test_people_said_of_one_is_not_whole():
    assert "한 명" not in people_say.whole("한 명은 매운 걸 싫어해. 나머지 셋은 몰라")


def test_christmas_answers_people_really_give():
    occ = {"kind": "christmas"}
    for said, gone in (
        ("케이크는 빼줘", "케이크"),
        ("치킨 말고 다른 거", "순살치킨"),
        ("고기는 싫어", "소고기 스테이크"),
    ):
        got = occasion.follow(said, occ)
        assert gone not in occasion.rows(occasion.merge(occ, got["got"])), said
    assert occasion.follow("사서 차릴래", occ)["got"]["easy"]
    assert occasion.follow("안 매운 걸로", occ)["got"]["avoid"] == ["hot"]
    assert occasion.dropped("면 쪽으로 보되 볶음밥은 빼지 마") == []


def test_take_shown_item():
    m = dict(PAIR, pick="스테이크", shop={"cards": [_c("가 스테이크", 1), _c("나 스테이크", 2)]})
    assert menu_talk.read("②번 살래", m)["item"] == 1
    assert menu_talk.read("두 번째 거로 할게", m)["item"] == 1
    assert menu_talk.read("두 번째 메뉴로 할게", m)["pick"] == "파스타"


def test_budget_change_keeps_upper_bound():
    assert "2만 원 이하로" in told_now.budget_step("1만 원 이하로 한 것만 2만 원으로 풀어줘", {})[0]


def test_hot_budget_waits_for_food():
    hot = {"turns": [{"stage": "shopping_hot"}, {"stage": "hot_meal"}, {"stage": "follow_unclear"}]}
    assert broad_follow.hot_live(hot)
    assert not broad_follow.hot_live({"turns": [*hot["turns"], {"stage": "shopping"}]})
    assert broad_follow._only_budget("만 오천 원 이하로") and not broad_follow._only_budget("팥죽 만 원 이하로")
