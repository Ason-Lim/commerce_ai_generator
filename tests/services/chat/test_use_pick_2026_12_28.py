"""'전복, 구이로 할까 죽으로 할까?' — 어떻게 먹을지부터 묻고 거기에 맞춰 다시 고른다 (2026-12-28 카드 '용도 고르기')."""

import re

import pytest

from app.services.chat import ask_first as af
from app.services.trends import card_plan as cp
from app.services.trends import use_pick as up

from .test_ask_first_2026_12_28 import JEON, chips, item, says, talk, titles

CARD = "요즘 많이 찾는 전복, 나한테 맞는 걸로 보여줘"


def test_each_use_picks_different_products(sqlite_db):
    first, porridge = talk(sqlite_db, JEON, CARD, "죽으로 먹을래")
    roast = talk(sqlite_db, JEON, CARD, "구이로 먹을래")[1]
    assert "어떻게 드실 거예요?" in says(first) and af.asked(first["blocks"])
    assert "죽용" in titles(porridge)[0] and "손질" in titles(porridge)[1]
    assert "구이용" in titles(roast)[0] and "죽용" not in str(titles(roast))
    assert "총중량" in says(porridge) and "한 마리 크기" in says(roast)
    assert chips(porridge)[0][-1] == "전복죽 레시피 알려줘"


def test_choice_can_be_changed_and_kept(sqlite_db):
    _a, _b, roast, cheap = talk(sqlite_db, JEON, CARD, "죽으로 먹을래", "구이로 먹을래", "가격 낮은 순으로")
    assert "구이용" in titles(roast)[0]
    assert "**구이**에 맞는 표기" in says(cheap) and "죽용" in titles(cheap)[2]


def test_recipe_button_opens_the_recipe(sqlite_db):
    r = talk(sqlite_db, JEON, CARD, "죽으로 먹을래", "전복죽 레시피 알려줘")[2]
    assert str(r["stage"]).startswith("recipe") and "앞서 찾은" not in says(r)


def test_nothing_in_titles_is_said_without_repeating_products(sqlite_db):
    shelf = [
        item("대활전복 1kg 완도", 29900, 41),
        item("활전복 특대 1kg", 33000, 42),
        item("왕특대 활전복 1kg", 41400, 43),
    ]
    r = talk(sqlite_db, shelf, CARD, "구이로 먹을래")[1]
    assert "표기가 있는 것은 없어요" in says(r) and "한 마리 크기" in says(r)
    assert not [b for b in r["blocks"] if b["type"] == "product_list"] and "전복버터구이 레시피 알려줘" in chips(r)[0]


def test_use_already_said_is_not_asked_again():
    assert up.named("전복 여러 번 사 봤어요. 이번엔 구이용으로 추천해 줘", "전복") and not up.named(CARD, "전복")
    assert not up.named("삼겹살 자주 사 먹어요. 추천해 줘", "삼겹살")


@pytest.mark.parametrize(
    "text,food,use",
    [
        ("구이로 먹을 거야", "전복", "전복:구이"),
        ("죽 끓이려고", "전복", "전복:죽"),
        ("횟감으로 볼래", "완도 활전복", "전복:회"),
        ("굴전 할래", "굴", "굴:전"),
        ("탕으로 끓일래", "꽃게", "꽃게:국물"),
        ("전복죽 레시피 알려줘", "전복", None),
        ("구이 말고", "전복", None),
        ("전 이거 살래", "굴", None),  # '저는'
        ("배송은 언제 와", "전복", None),
        ("구이로 먹을래", "전복죽", None),  # 다른 식품
        ("구이로 먹을래", "사과", None),
    ],
)
def test_reading_the_answer(text, food, use):
    got = up.read(text, food)
    assert (got.key if got else None) == use


def test_every_button_is_understood_and_rows_are_sound():
    rows = up.table()
    assert len(rows) > 30
    for u in rows:
        food = u.food.split("|")[0]
        assert len(up.uses(food)) >= 2, food
        assert up.read(u.chip, food) == u, u.key
        assert u.look and not re.search(r"맛있|신선|건강|영양|저렴|인기|최고", u.look), u.key
        for rx in (u.ok, u.also, u.bad):
            re.compile(rx)
            assert not rx or not re.search(rx, food), u.key  # 식품 이름만으로 맞다·다르다고 하지 않는다
        assert up.title(food) and len(up.title(food)) <= 40


def test_raw_oysters_marked_for_cooking_go_last():
    raw = up.by_key("굴:회")
    names = ["통영 굴 1kg 가열조리용", "통영 생굴 1kg", "생식용 굴 500g"]
    assert sorted(names, key=lambda n: up.level(raw, n)) == names[::-1] and "가열" in up.why(raw, names[0])
    assert "꼭 확인" in up.lead(raw, names)


def test_daily_cards_run_on_the_macs_old_python():
    """맥 확인: 매일 카드를 만드는 시스템 파이썬(3.9)이 이 파일을 읽다가 멈췄다. ruff 가 except 괄호를 뗀 탓."""
    import ast
    from pathlib import Path

    for f in ("use_pick.py", "card_plan.py", "card_fit.py", "home_cards.py"):
        ast.parse((Path(up.__file__).parent / f).read_text(encoding="utf-8"), feature_version=(3, 9))
    with pytest.raises(SyntaxError):
        ast.parse("try:\n    pass\nexcept OSError, KeyError:\n    pass\n", feature_version=(3, 9))


def test_words_match_what_was_really_found(sqlite_db):
    """맥 확인: 맞는 표기가 없다고 하고는 '표기가 있는 상품을 앞에 둔 채'라고 했다 (세척솔을 세척으로 읽음)."""
    shelf = [
        item("활전복 세척솔 포함 1kg 10-12미", 17900, 41),
        item("완도 활전복 1kg 14-15미", 29900, 42),
        item("왕특대 활전복 1kg", 41400, 43),
    ]
    _a, roast, cheap = talk(sqlite_db, shelf, CARD, "구이로 먹을래", "가격 낮은 순으로")
    assert "표기를 앞에" not in says(cheap) and "맞는 표기가 있는 상품을 앞에 둔 채" not in says(cheap)
    assert says(roast).index("10~12마리") < says(roast).index("14~15마리")


def test_unchanged_order_does_not_claim_all_three_fit(sqlite_db):
    shelf = [item("절단꽃게 1kg", 10000, 41), item("급냉 암꽃게 1kg", 17900, 42), item("활숫꽃게 1kg", 36400, 43)]
    r = talk(sqlite_db, shelf, "꽃게 자주 사 먹어요. 추천해 줘", "탕으로 끓일래")[1]
    assert "1개가 이미 앞에 있어요" in says(r) and "기준에 맞아" not in says(r) and "'국물' 표기" not in says(r)


def test_product_of_another_kind_stays_behind():
    """맥 확인: 볶음을 고르자 뒤에 두었던 간식 오징어가 세 번째로 올라왔다."""
    from app.services.chat import explain
    from app.services.commerce.reselect import rechoose

    names = ["손질 오징어 500g", "꽃보다오징어 숏바디 100g", "손질 통오징어 1kg", "국내산 통오징어 800g"]
    cards = [explain.enrich({"key": str(i), "title": t, "price": 9900 + i}, {}) for i, t in enumerate(names)]
    cards[1]["off_ask"] = "찾으신 것과 다른 상품이에요"
    u = up.by_key("오징어:볶음")
    got = af.repick(
        cards,
        lambda c: up.level(u, c["title"]),
        lambda cs: rechoose(cs, ask="오징어"),
        lambda c: True,
        lambda c: up.why(u, c["title"]),
        None,
    )
    assert names[1] not in [c["title"] for c in got["picks"]] and got["others"][-1]["title"] == names[1]


def test_only_snacks_are_not_frozen(sqlite_db):
    """맥 확인: 손질 오징어는 냉동 칸으로 빠지고 간식 셋이 앞에 남았다. '볶아 먹을래'에는 상품이 하나도 없었다."""
    shelf = [
        item("더먹다 오징어는 땅콩을 좋아해 300g", 9900, 41),
        item("꽃보다오징어 숏바디 100g", 8900, 42),
        item("철판구이 맥반석오징어 200g", 7900, 43),
        item("깐깐한어부 손질 오징어 냉동 500g", 6790, 44),
        item("강릉시수협 손질 오징어 슬라이스 냉동 400g", 9790, 45),
    ]
    first, fry = talk(sqlite_db, shelf, "오징어 자주 사 먹어요. 추천해 줘", "볶아 먹을래")
    assert all("손질" in t for t in titles(first)[:2]) and "확인되는 상품이 없었어요" not in says(first)
    assert all("손질" in t for t in titles(fry)[:2]) and "모두 상품명에" not in says(fry)


def test_whole_squid_is_not_cut_squid():
    u = up.by_key("오징어:볶음")
    assert up.level(u, "국내산 손질 통 오징어") > up.level(u, "손질 오징어 500g") and up.fits(
        up.by_key("굴:국물"), "세척 깐 대굴 1kg"
    )


def test_washing_brush_is_not_trimmed():
    assert up.level(up.by_key("전복:죽"), "활전복 1kg 세척솔 포함") == 2


def test_card_title_names_the_uses_only_when_known():
    use = cp.BY_ID["r_use"]
    assert cp.titled(use, "전복") == {"title": "요즘 뜨는 전복, 구이로 할까 죽으로 할까?"}
    assert cp.titled(use, "꽃게")["title"].endswith("찜으로 할까 탕으로 할까?")
    assert cp.titled(use, "한우")["title"] == "요즘 뜨는 한우, 어떤 걸로 고를까?"
