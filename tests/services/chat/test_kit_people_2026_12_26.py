"""거의 같은 상품은 추천 한 자리 · 여럿이 먹을 인분과 팩 수 (2026-12-26 사용자 PDF '밀푀유나베')."""

import pytest

from app.services.chat import core_say, explain, kit_compare, kit_first
from app.services.chat.service import _base_line, _kit_order, naver_search_links
from app.services.commerce import as_asked, near_same
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


def item(title, price, no, **kw):
    return dict(_cp(title, price, no), **kw)


FREE = {"is_free_shipping": True}
NABE = [
    item("밀푀유나베 2-3인분 1.2kg 집들이 캠핑밀키트 쿠킹박스, 1.2kg, 1개", 22900, 9001, **FREE),
    item("프레시지 밀푀유 나베 2인분", 16900, 9002, is_rocket=True),
    item("밀푀유나베 2인분 1.2kg 집들이 캠핑밀키트 쿠킹박스, 1.2kg, 1개", 22900, 9003, **FREE),
    item("고기가좋다 밀푀유나베 밀키트 3~4인분 캠핑 집들이 간편조리식품, 1개, 1kg", 25300, 9004, **FREE),
    item("소고기 밀푀유나베 밀키트", 19900, 9005),
    item("쿡솜씨 밀푀유나베 2인분", 15900, 9007),
]
TTEOK = [
    item("국물떡볶이 2인분 500g", 6900, 9101),
    item("쌀떡볶이 4인분 1kg", 12900, 9102),
    item("즉석떡볶이 1인분 260g", 3900, 9103),
]


def card(key, title, price, **kw):
    return explain.enrich({"key": key, "title": title, "price": price, "url": f"https://x/{key}"}, kw)


def lists(r):
    return [b["data"] for b in r["blocks"] if b["type"] == "product_list"]


def talk(db, shelf, *says):
    w = World(db)
    w.s.shopping = lambda query, priority, session_id: {
        "items": [dict(i) for i in shelf],
        "recommendation_path": "canonical_provider",
    }
    out, sid = [], None
    for say in says:
        out.append(w.s.handle(sid, message=say))
        sid = out[-1]["session_id"]
    return out


@pytest.mark.parametrize(
    "a,b,same",
    [
        (("밀푀유나베 2-3인분 1.2kg 캠핑밀키트", 22900), ("밀푀유나베 2인분 1.2kg 밀키트", 22900), True),
        (("사과 부사 3kg 특가", 19900), ("부사 사과 3kg", 19900), True),
        (("소고기 밀푀유나베 1.2kg", 22900), ("돼지고기 밀푀유나베 1.2kg", 22900), False),
        (("부사 사과 3kg 10과", 19900), ("부사 사과 3kg 12과", 19900), False),
        (("밀푀유나베 1.2kg 밀키트", 22900), ("밀푀유나베 1.2kg 밀키트", 21900), False),
        (("부대찌개 밀키트 2인분", 9900), ("부대찌개 밀키트 3인분", 9900), False),  # 양을 모르면 인분이 유일한 단서
        (("떡볶이 매운맛 500g", 5900), ("떡볶이 순한맛 500g", 5900), False),
    ],
)
def test_near_same_needs_everything_else_equal(a, b, same):
    assert bool(near_same.twins([card("a", *a), card("b", *b)])) is same


def test_shipping_mark_keeps_them_apart():
    a, b = card("a", "밀푀유나베 밀키트 1kg", 22900, is_free_shipping=True), card("b", "밀푀유나베 밀키트 1kg", 22900)
    assert not near_same.twins([a, b])


def test_near_same_product_takes_one_place_and_is_not_dropped(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트 추천해 줘")[0]
    picks, rest = lists(r)[0]["items"], lists(r)[1]["items"]
    assert sum("쿠킹박스" in c["title"] for c in picks) == 1
    late = next(c for c in rest if "쿠킹박스" in c["title"])
    assert "인분 표기만 달라요" in late["why"][0]["text"] and "판매처에서 확인" in late["why"][0]["text"]
    assert len(picks) + len(rest) == len(NABE) and "twin" not in late
    assert "중량이 확인된 2개" in str(r["blocks"]) and "후보 2개 중 100g당" in str(picks)


def test_whole_family_puts_three_or_more_first_without_fixing_a_number(sqlite_db):
    first, second = talk(sqlite_db, NABE, "밀푀유나베, 추운 날 온 가족이 먹을 밀키트 추천해 줘", "네 명이야")
    picks = lists(first)[0]["items"]
    assert "3~4인분" in picks[0]["title"] and picks[0]["role_label"] == "인분에 맞춘 선택"
    ask = next(b["data"]["items"] for b in first["blocks"] if b["type"] == "chips")
    assert "4명이 먹을 거야" in ask  # 2026-12-28: 인원을 정하지 않고 버튼으로 묻는다 (ask_first.py)
    body = str([b for b in first["blocks"] if b["type"] != "chips"])
    assert "3인분 이상 표기 ① · 2~3인분 표기 ②" in body
    assert "몇 분이 드시는지는 정하지 않았으니" in body and "4인분에는" not in body and "4명" not in body
    assert "예를 들어 세 분이면 2팩, 상품가 합계 33,800원이에요 (배송비 미확인)" in body
    assert "총중량은 더 무거운 상품" in body and "1번보다" not in body
    assert second["stage"] == "shopping" and "**4인분**" in str(second["blocks"])


def test_said_number_counts_packs(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트 4명이 먹을 거 추천해 줘")[0]
    body = str(r["blocks"])
    assert "3~4인분" in lists(r)[0]["items"][0]["title"]
    assert "4명이면 2팩, 상품가 합계 31,800원이에요 (배송비 미확인)" in body


def test_all_too_small_is_ordered_by_the_total_for_everyone():
    cards = [
        card("a", "부대찌개 밀키트 2인분 1kg", 15000),
        card("b", "부대찌개 밀키트 3인분 1.1kg", 14000),
        card("c", "부대찌개 밀키트 1인분 400g", 3000),
    ]
    got = kit_first.apply(explain.choose(cards), {"people": 4}, choose=explain.choose, in_budget=lambda c: True)
    assert "1인분" in got["picks"][0]["title"]  # 4팩 12,000원 < 2팩 28,000원 < 2팩 30,000원
    assert "4명이면 4팩, 상품가 합계 12,000원" in got["picks"][0]["why"][0]["text"] + got["picks"][0]["why"][1]["text"]


def test_other_foods_with_servings_in_the_title(sqlite_db):
    r = talk(sqlite_db, TTEOK, "온 가족이 먹을 떡볶이 추천해 줘")[0]
    assert "4인분" in lists(r)[0]["items"][0]["title"]
    plain = [item("부사 사과 3kg", 19900, 9201), item("홍로 사과 2kg", 15900, 9202)]
    assert "가족이 드실 양" not in str(talk(sqlite_db, plain, "온 가족이 먹을 사과 추천해 줘")[0]["blocks"])


@pytest.mark.parametrize(
    "text,want",
    [
        ("온 가족이 먹을 밀키트", {"family": True}),
        ("가족끼리 둘러앉아 먹을 밀키트", {"family": True}),
        ("4인 가족이 먹을 밀키트", {"people": 4}),
        ("우리 가족 넷이 먹을 밀키트", {"people": 4}),
        ("가족에게 선물할 밀키트", {}),
    ],
)
def test_family_is_not_a_number(text, want):
    assert kit_first.read(text, None) == want
    if want:
        assert kit_first.read("밀키트 추천해 줘. " + kit_first.phrase(want), "밀키트") == want


def test_weight_gap_only_when_fewer_servings_weigh_more():
    small, big = card("a", "나베 2인분 1.2kg", 1), card("b", "나베 3~4인분 1kg", 1)
    assert "육수나 소스가 들어 있을 수" in kit_compare.weight_gap([small, big])
    assert kit_compare.weight_gap([card("a", "나베 2인분 800g", 1), big]) is None


def test_unknown_shipping_is_said_when_it_won_on_unit_price():
    got = explain.choose(
        [card("a", "부사 사과 3kg", 15000), card("b", "홍로 사과 3kg", 16000, is_free_shipping=True)], ask="사과"
    )
    assert "배송비를 확인하지 못해" in str(got["picks"][0]["why"])
    both = explain.choose([card("a", "부사 사과 3kg", 15000), card("b", "홍로 사과 3kg", 16000)], ask="사과")
    assert "배송비를 확인하지 못해" not in str(both["picks"][0]["why"])


def test_kit_links_use_servings_not_weight():
    picks = [{"title": "밀푀유나베 3~4인분 1kg", "weight_g": 1000, "role": "value"}]
    assert [q for q, _ in naver_search_links("밀푀유나베 밀키트", "밀푀유나베 밀키트 추천해 줘", picks)] == [
        "밀푀유나베 밀키트",
        "밀푀유나베 밀키트 3~4인분",
    ]
    assert "밀푀유나베 밀키트 4인분" in [
        q for q, _ in naver_search_links("밀푀유나베 밀키트", "4명이 먹을 밀푀유나베 밀키트", picks)
    ]


def test_bulk_word_with_home_servings_is_not_bulk():
    assert explain.bulk_size(card("a", "밀푀유나베 밀키트 대용량 4인분", 33000)) is None
    assert explain.bulk_size(card("a", "부대찌개 밀키트 대용량 20인분", 33000))


def test_short_people_answer_only_after_the_family_list():
    assert core_say.kit("네 명이야", "밀푀유나베", "shopping", None, asked=True) == {"kind": "compare", "people": 4}
    assert core_say.kit("네 명이야", "밀푀유나베 밀키트", "shopping", None) is None
    assert core_say.kit("네 명이 먹을 레시피 알려줘", "밀푀유나베", "shopping", None, asked=True) is None


def test_one_fit_is_joined_by_what_several_packs_can_do(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트 4명이 먹을 거 추천해 줘")[0]
    picks = lists(r)[0]["items"]
    assert [c["role_label"] for c in picks] == ["인분에 맞춘 선택", "2팩으로 맞추기", "2팩으로 맞추기"]
    assert [c["price"] for c in picks[1:]] == [15900, 16900]  # 합계가 낮은 순
    assert [c["rank"] for b in lists(r) for c in b["items"]] == [1, 2, 3, 4, 5, 6]
    body = str(r["blocks"])
    assert (
        "여러 팩으로 인원을 맞추는 상품 2개도" in body
        and "1개를 골랐어요" not in body
        and "이 상품 하나예요" not in body
    )
    assert "인분 표기만 달라요" not in str(picks)


def test_packs_over_the_budget_are_not_promoted(sqlite_db):
    r = talk(sqlite_db, NABE, "밀푀유나베 밀키트 4명이 먹을 거 3만원 이하로 추천해 줘")[0]
    assert not [c for c in lists(r)[0]["items"] if "맞추기" in (c["role_label"] or "")]


def test_only_one_label_keeps_the_order_and_says_so(sqlite_db):
    shelf = [
        item("국물 떡볶이 420g", 2800, 9301),
        item("어묵떡볶이 2인분", 6550, 9302),
        item("밀떡볶이 500g", 7000, 9303),
    ]
    r = talk(sqlite_db, shelf, "떡볶이 4명이 먹을 거 추천해 줘")[0]
    body = str(r["blocks"])
    assert "4명이면 2팩, 상품가 합계 13,100원이에요" in body and "충분한지 확인하지 못했으니" in body
    assert "420g" in lists(r)[0]["items"][0]["title"]
    assert "충분한지" not in str(talk(sqlite_db, shelf, "떡볶이 추천해 줘")[0]["blocks"])


def test_product_named_like_the_search_word_does_not_switch_serving_order_off():
    """실제 사이트: AI가 문장을 '밀푀유나베 밀키트'로 줄이자 이름이 같은 상품이 '찾으신 상품'이 되어 3~4인분이 ⑨로 밀렸다."""
    word = "밀푀유나베 밀키트"
    cards = [explain.enrich({"key": str(i), "title": t, "price": p, "url": f"https://x/{i}"}, {}) for i, (t, p) in enumerate(
        [("곰곰 밀푀유나베 밀키트", 19990), ("밀푀유나베 2-3인분 1.2kg 쿠킹박스", 22900), ("소고기능이버섯전골 밀키트 1.3kg", 35000),
         ("고기가좋다 밀푀유나베 밀키트 3~4인분", 25300)])]  # fmt: skip
    picked = explain.choose(cards, ask=word)
    assert picked["picks"][0]["role"] == "exact"
    want = {"family": True}
    out = _kit_order(picked, want, None, word, said="밀푀유나베, 추운 날 온 가족이 먹을 밀키트 추천해 줘")
    assert "3~4인분" in out["picks"][0]["title"]
    assert all(c.get("role") != "exact" for c in [*out["picks"], *out["others"]])
    assert len(out["picks"]) + len(out["others"]) == len(cards)
    assert "표기가 맞는 것부터" in kit_first.note(out, want)

    named = _kit_order(picked, want, None, word, said="곰곰 밀푀유나베 밀키트")      # 상품명을 직접 적으면 그 상품이 먼저
    assert named["picks"][0]["role"] == "exact"
    assert "같은 상품을 맨 앞에" in kit_first.note(named, want)


def test_unlabelled_products_are_not_called_a_match():
    cards = [card("a", "골뱅이 소면 밀키트", 9900), card("b", "닭한마리 칼국수 밀키트", 12900), card("c", "순두부찌개 밀키트 2인분", 7900)]
    want = {"people": 4}
    out = _kit_order(explain.choose(cards, ask="밀키트"), want, None, "밀키트", said="네 명이야")
    body = kit_first.note(out, want)
    assert "확인된 상품은 없어요" in body and "맞는 것부터" not in body
    line = _base_line("밀키트", 3, len(out["picks"]), out)
    assert "어긋나지 않는 2개" in line and "가장 잘 맞는" not in line


MIXED = [
    item("[담짜몰]감바스 알아히요 밀키트(383g), 1개, 383g", 9900, 9401),
    item("프레시지 우삼겹 순두부찌개 밀키트 2인분", 7900, 9402, is_rocket=True),
    item("하림 닭한마리 칼국수 밀키트", 12900, 9403),
    item("MYCHEF 밀푀유나베 & 칼국수 밀키트 2~3인분", 17140, 9404),
]


@pytest.mark.parametrize("say", ["네 명이야", "4명", "네 명이서 먹어", "우리 넷이야"])
def test_people_alone_after_any_kit_list_reorders_what_was_shown(sqlite_db, say):
    """실제 사이트: '밀키트 추천해 줘' 뒤의 '네 명이야'를 네 번에 세 번 못 알아들었다."""
    first, second = talk(sqlite_db, MIXED, "밀키트 추천해 줘", say)
    assert second["stage"] == "shopping"
    seen = [{c["title"] for b in lists(r) for c in b["items"]} for r in (first, second)]
    assert seen[0] == seen[1]
    assert "**4인분**" in str(second["blocks"]) and "2팩으로 맞추기" in str(lists(second))


def test_people_after_other_food_is_not_taken_as_a_kit(sqlite_db):
    r = talk(sqlite_db, [item("부사 사과 3kg", 19900, 9501), item("홍로 사과 2kg", 15900, 9502)], "사과 추천해 줘", "네 명이야")[1]
    assert "4인분" not in str(r["blocks"])


@pytest.mark.parametrize("ask", ["곰곰 밀푀유나베 밀키트", "밀푀유나베 밀키트 추천해 줘"])
def test_another_dish_is_not_first_only_because_both_are_kits(sqlite_db, ask):
    r = talk(sqlite_db, MIXED, ask)[0]
    items = [c for b in lists(r) for c in b["items"]]
    assert "밀푀유나베" in items[0]["title"] and len(items) == len(MIXED)
    assert ("'곰곰'** 표기가 있는 밀푀유나베 밀키트는 이번 검색에 없었어요" in str(r["blocks"])) is ask.startswith("곰곰")


def test_missing_dish_is_said(sqlite_db):
    r = talk(sqlite_db, MIXED, "된장찌개 밀키트 추천해 줘")[0]
    assert "'된장찌개'** 표기가 있는 밀키트는 이번 검색에 없었어요" in str(r["blocks"])


def test_kit_dish_name():
    assert as_asked.kit_dish("곰곰 밀푀유나베 밀키트") == "밀푀유나베"
    assert as_asked.kit_dish("된장찌개", "된장찌개 밀키트 추천해 줘") == "된장찌개"
    assert not any(as_asked.kit_dish(q) for q in ("밀키트", "캠핑 밀키트", "2인분 밀키트", "된장찌개", None))
