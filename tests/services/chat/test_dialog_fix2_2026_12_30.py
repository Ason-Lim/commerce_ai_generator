"""2026-12-30 두 번째 대화 점검(새 문장 95차례)에서 찾은 것 — 틀린 셈, 못 알아들은 식단·장보기, 이어지는 말."""

import pytest

from app.services.chat import (
    among_shown,
    ask_first,
    baby_food,
    explain,
    first_read as fr,
    fruit_keep,
    meal_set,
    out_say,
    shop_list as sl,
)
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


@pytest.fixture
def w(sqlite_db):
    w = World(sqlite_db)
    w.shop.table = dict(
        w.shop.table,
        전복죽=[_cp("비비고 전복죽 450g", 5900, 971), _cp("양반 전복죽 287g", 3500, 972)],
        두유=[_cp("베지밀 두유 190ml 24개", 15900, 981), _cp("무가당 두유 190ml 16개", 12900, 982)],
        만두=[_cp("왕만두 1kg", 9900, 911), _cp("갈비만두 700g", 8900, 912), _cp("비건 야채 만두 400g", 7900, 913)],
        소시지=[_cp("비엔나 소시지 1kg", 9900, 961), _cp("닭가슴살 소시지 500g", 8900, 962)],
    )
    return w


def test_run_out_then_back_to_porridge(w):
    w.ask("전복죽 추천해줘")
    assert "두유" in w.ask("참 두유도 떨어졌더라")["items"][0]["title"]
    assert "양반 전복죽" in w.ask("아까 죽 중에 제일 싼 거 뭐였지")["text"]


def test_first_answer_says_meat_free_is_not_confirmed(w):
    assert "확인한 것은 아니에요" in w.ask("고기 안 들어간 만두 찾아줘")["text"]
    w.ask("소시지 추천해줘")
    assert [x["title"] for x in w.ask("500그람 넘는 건 필요 없어")["items"]] == ["닭가슴살 소시지 500g"]


def test_list_from_opened_recipe(w):
    w.ask("크림소스파스타 레시피 알려줘")
    r = w.ask("그럼 살 것만 적어줘")
    assert r["stage"] == "shop_list" and "크림소스파스타" in r["text"]


def test_plan_in_other_words(w):
    assert "5일치" in w.ask("평일 저녁 뭐 해먹을지 정해줘 둘이 먹어")["text"]
    r = w.ask("수요일엔 약속 있어서 빼줘")
    assert "4일치" in r["text"] and "수요일" not in r["text"]
    assert w.ask("그대로 장 볼 목록 좀")["stage"] == "shop_list"


def _calc(text, was=None, **out):
    state = {"talk_read": {"calc": was}} if was else {}
    got, how = fr.validate({"act": "calc", "confidence": "high", **out}, text, state)
    assert got, how
    return got, fr.calc_memo(got) if got["act"] == "calc" else None


def test_price_per_100g_is_not_multiplied_per_gram():
    _got, was = _calc("삼겹살 1인당 200그람 잡으면 7명이면 얼마나", count="7*200", count_unit="g")
    got, was = _calc("100그람에 2,900원이면", was, count="1400", count_unit="g", each_won=2900)
    assert fr.sums(got)["won"] == 40_600 and "40,600원" in fr.calc_md(got) and "100g" in fr.calc_md(got)
    # 그 양으로 상품을 찾는 말은 셈이 아니다
    find, _ = _calc("그 양으로 국내산 찾아줘", was, count="1400", count_unit="g")
    assert find["act"] == "find" and find["kinds"] == ["삼겹살"] and find["keep"] == ["국내산"]


def test_kilogram_rate():
    got, _ = _calc(
        "1kg에 2만5천원이면", {"count": "1400", "count_unit": "g"}, count="1400", count_unit="g", each_won=25000
    )
    assert fr.sums(got)["won"] == 35_000


def test_box_price_and_more_people():
    got, was = _calc("120명한테 떡 하나씩 돌리는데 30개입이면 몇 박스야", count="120/30", count_unit="박스")
    assert fr.sums(got)["packs"] == 4
    got, was = _calc("박스당 2만3천원이면 총 얼마", was, count="4", count_unit="박스", pack=4, pack_won=23000)
    assert fr.sums(got)["won"] == 92_000
    got, was = _calc("10명 더 오면?", was, count="140", count_unit="개")
    r = fr.sums(got)
    assert (r["n"], r["packs"], r["won"]) == (130, 5, 115_000)
    got, _ = _calc("20명은 못 온대", was, count="100", count_unit="개")
    assert fr.sums(got)["n"] == 110


def test_plain_calc_is_left_alone():
    got, _ = _calc(
        "하나에 1,500원이래",
        {"count": "8", "count_unit": "개", "each_won": 1200},
        count="8",
        count_unit="개",
        each_won=1500,
    )
    assert fr.sums(got)["won"] == 12_000


@pytest.mark.parametrize(
    ("title", "n"),
    [("육개장사발면 86g 24입, 24개", 24), ("약과 10개입, 2박스", 20), ("햇반 210g 12개", 12), ("쌀떡 1kg", None)],
)
def test_many(title, n):
    assert among_shown.many(title) == n


def test_which_has_more():
    cards = [
        {"title": "양반 전복죽 287g", "price": 3500, "rank": 1},
        {"title": "본죽 전복죽 500g", "price": 7900, "rank": 2},
    ]
    got = among_shown.read("1번이랑 2번 중에 뭐가 양이 많아")
    md, show, _ = among_shown.answer(got, cards, "전복죽")
    assert "②번**이 많아요" in md and show == [cards[1]]


def test_point_back_to_named_set():
    a, b = ({"query": q, "cards": [{"title": f"{q} 1개"}]} for q in ("전복죽", "두유"))
    state, text = among_shown.point(
        "아까 죽 중에 제일 싼 거 뭐였지", {"mode": "shopping", "seen": [a, b], "followup": {"query": "두유"}}
    )
    assert state["seen"][-1] is a and not state["followup"] and text.startswith("그중")
    same = {"mode": "shopping", "seen": [b]}
    assert among_shown.point("아까 죽 중에 제일 싼 거 뭐였지", same) == (same, "아까 죽 중에 제일 싼 거 뭐였지")


@pytest.mark.parametrize("text", ["다음 주 평일 저녁 뭐 해먹을지 정해줘 둘이 먹어", "이번 주 저녁 뭐 먹을지 짜줘"])
def test_asks_days(text):
    assert meal_set.asks_days(text)


def test_drop_a_day_and_noodles():
    m = {"by_day": True, "meals": 5, "days": [f"{d}요일" for d in "월화수목금"], "people": 2}
    m["slots"] = [r["dish"] for r in meal_set.slots(m)]
    out = meal_set.drop_day("수요일엔 약속 있어서 빼줘", m)
    assert out["days"] == ["월요일", "화요일", "목요일", "금요일"] and out["meals"] == 4 == len(out["slots"])
    assert out["slots"] == [m["slots"][i] for i in (0, 1, 3, 4)]
    new = meal_set.swap("목요일은 면으로", out)
    assert new["slots"][2] in ("라면", "잔치국수") and new["slots"][:2] == out["slots"][:2]
    assert meal_set.drop_day("수요일은 고기 빼고", m) is None
    # '셋째 날'을 뺀 뒤에도 '넷째 날'은 넷째 날이다
    n = {"by_day": True, "meals": 5}
    n = meal_set.drop_day("셋째 날은 외식이야", n)
    assert (
        n["days"] == ["첫째 날", "둘째 날", "넷째 날", "다섯째 날"] and meal_set.slot_of("넷째 날은 생선으로", n) == 2
    )


def test_shop_list_sayings():
    assert sl.start("토요일에 감자탕이랑 잡채 하려고 하는데 살 거 뽑아줘")["dishes"] == ["감자탕", "잡채"]
    box = sl.put_dish(
        {"people": 4, "dishes": [], "items": []},
        "잡채",
        [{"name": "시금치", "amount": "1단"}, {"name": "당면", "amount": "200g"}],
        4,
    )
    got = sl.edit("시금치는 있으니까 빼", box, True)
    assert (got["kind"], got["gone"], got["on"]) == ("have", ["시금치"], True)
    assert sl.edit("여섯 명 먹을 거야", box, True) == {"kind": "people", "n": 6}
    got = sl.edit("잡채 대신 김치찜으로 할래", box, True)
    assert got["kind"] == "swap" and got["gone"] == ["잡채"] and got["new"][0][0] == "김치찜"
    assert sl.edit("시금치 빼줘", box, True)["kind"] == "drop"


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("참 두유도 떨어졌더라", "두유 찾아줘"),
        ("아 맞다 김치 떨어졌네", "김치 찾아줘"),
        ("입맛이 떨어졌어", "입맛이 떨어졌어"),
        ("가격이 떨어졌네", "가격이 떨어졌네"),
    ],
)
def test_run_out(text, want):
    assert fr.run_out(text) == want


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("사과 한 박스 받았는데 냉장고에 넣어 둬야 오래 가지?", ("사과", "keep")),
        ("바나나 까맣게 되면 못 먹어?", ("바나나", "dark")),
        ("감은 어디에 보관해?", ("감", "keep")),
        ("냉장 사과 추천해줘", None),
        ("사과잼 보관 어떻게 해?", None),
        ("바나나에 곰팡이 폈는데 먹어도 돼?", None),
        ("배송 상온으로 오나요?", None),
        ("지난주에 산 바나나 까만데 먹어도 돼?", None),
    ],
)
def test_fruit_keep(text, want):
    got = fruit_keep.read(text)
    assert (got and (got["food"], got["kind"])) == want


def test_fruit_follow_and_no_days():
    assert fruit_keep.read("얼려도 돼?", {"food": "바나나"})["kind"] == "freeze"
    assert fruit_keep.read("얼려도 돼?") is None
    for f in ("사과", "감", "바나나", "망고"):
        assert not any(w in fruit_keep.md({"food": f, "kind": "keep"}) for w in ("일까지", "주일", "개월"))


def test_ground_nuts_after_choking_answer():
    before = {"item": "목에 걸리기 쉬운 음식", "months": 13}
    kind = baby_food.follow("그럼 갈아서 주는 건?", before)
    md = baby_food.follow_md(kind, before)
    assert kind == "ground" and "빻아서" in md and "알레르기" in md and "소아과" in md
    honey = {"item": "꿀", "months": 8}
    assert "피하셔야" in baby_food.follow_md(baby_food.follow("갈아서 넣는 건?", honey), honey)


def test_over_grams_and_kilo_word():
    assert out_say.grams("500그람 넘는 건 필요 없어") == 501 and out_say.only("500그람 넘는 건 필요 없어")
    assert out_say.grams("2kg 업소용은 빼") == 2000
    assert explain.asked_amount("포기김치 3키로도")["value"] == 3000


def test_meat_free_is_not_confirmed():
    md, find = out_say.meat_note("고기 안 들어간 걸로", "만두")
    assert "확인한 것은 아니에요" in md and find == "비건 만두 찾아줘"
    assert out_say.meat_note("고기 빼고", "만두") is None and out_say.meat_note("고기 안 들어간 걸로", "사과") is None


def test_second_idea():
    said = {
        "stage": "fr_cook",
        "blocks": [{"type": "text", "data": {"md": "- **콩나물국**: 맑게\n- **콩나물무침**: 데쳐"}}],
    }
    assert ask_first.nth("두번째 거 레시피", ask_first.listed("콩나물 두 봉지 있는데 뭐 하지", said)) == "콩나물무침"


@pytest.mark.parametrize(
    ("text", "out", "won"),
    [
        ("삼겹살 1.4kg에 100그람당 2,900원이면 총 얼마야", {"count": "1400/100", "count_unit": "g"}, 40_600),
        ("삼겹살 1,400g인데 100g에 2,900원이면 얼마야", {"count": "1400/100*2900", "count_unit": "g"}, 40_600),
        ("1인당 200그람씩 7명인데 100그람에 2,900원이면", {"count": "1*7", "count_unit": "개"}, 40_600),
        ("100그람에 2,900원인데 두 명이 300그람씩 먹으면", {"count": "2", "count_unit": "명"}, 17_400),
        ("쌀 20키로에 5만8천원이면 1키로에 얼마야", {"count": "58000/20", "count_unit": "원"}, 2_900),
        ("우유 1.8리터 사는데 100ml에 300원이면", {"count": "18", "count_unit": "개"}, 5_400),
    ],
)
def test_weight_is_read_from_the_words(text, out, won):
    got, _ = _calc(text, each_won=2900, **out)
    assert fr.sums(got)["won"] == won


def test_people_times_grams_then_price():
    """사이트에서 1×7개로 읽은 뒤 4,060,000원이라고 답했다."""
    got, was = _calc("삼겹살 1인당 200그람 잡으면 7명이면 얼마나", count="1*7", count_unit="개")
    assert fr.sums(got)["n"] == 1400 and got["unit"] == "g"
    got, _ = _calc("100그람에 2,900원이면", was, count="7*200", count_unit="g", each_won=2900)
    assert fr.sums(got)["won"] == 40_600
    # 앞 셈이 개수였더라도 AI 가 무게를 적었으면 그 무게로 센다
    got, _ = _calc("100그람에 2,900원이면", {"count": "1*7", "count_unit": "개"}, count="7*200", count_unit="g")
    assert fr.sums(got)["won"] == 40_600


def test_unknown_weight_is_not_multiplied():
    state = {"talk_read": {"calc": {"count": "7", "count_unit": "개"}}}
    out = {"act": "calc", "confidence": "high", "count": "7", "count_unit": "개", "each_won": 2900}
    assert fr.validate(out, "100그람에 2,900원이면", state)[0] is None


@pytest.mark.parametrize("text", ["1400g을 7명이 나누면", "고기 1kg이랑 500g 사면", "1인당 200g인데 3일 동안 7명"])
def test_unclear_weight_is_left_to_the_reader(text):
    assert fr.weighed(text) is None


def test_rice_per_kilo_then_months_then_smaller_bag():
    """사이트에서 1키로 값이 8,410,000원, 10키로 값이 8,990,000원으로 나왔다."""
    text = "쌀 20키로에 5만8천원이면 1키로에 얼마야"
    got, was = _calc(text, count="(58000/20)*1000", count_unit="g")
    assert fr.sums(got)["won"] == 2_900
    got, was = _calc("한 달에 6키로 먹으면 몇 달 먹어", was, count="20/6", count_unit="달")
    assert "약 3.3달" in fr.calc_md(got) and was["each_won"] == 58_000
    got, _ = _calc("10키로는 3만1천원인데 뭐가 싸", was, count="10", count_unit="kg", each_won=3100)
    md = fr.calc_md(got)
    assert "3,100원" in md and "20kg 쪽이 1kg에 200원 더 싸요" in md


def test_hundreds_are_read_and_price_is_not_a_budget():
    was = {"count": "9*6", "count_unit": "개", "pack": 35}
    got, was = _calc("한 봉 8천9백원이면", was, count="9*6", count_unit="개", pack=35, pack_won=8900, cap_won=8000)
    assert fr.sums(got)["won"] == 17_800 and "모자라요" not in fr.calc_md(got) and "cap_won" not in was
    got, _ = _calc("두 명 빠지면?", was, count="7*6", count_unit="개", pack=35, pack_won=8900)
    assert "모자라요" not in fr.calc_md(got)
    got, _ = _calc("2만원으로 되나", was, count="9*6", count_unit="개", pack=35, pack_won=8900, cap_won=20000)
    assert "2,200원 남아요" in fr.calc_md(got)


@pytest.mark.parametrize(
    ("text", "word"), [("짭짤한 쪽으로", "짭짤한"), ("할매가 드실낀데 물렁한 과자 뭐 읎나", "물렁한")]
)
def test_wanted_taste_is_not_avoided(text, word):
    out = {"act": "find", "confidence": "high", "avoid": [word], "kinds": ["카스텔라"]}
    got, _ = fr.validate(out, text, {})
    assert got["avoid"] == [] and got["keep"] == [word]


def test_refused_taste_is_still_avoided():
    out = {"act": "find", "confidence": "high", "avoid": ["짭짤한"], "kinds": ["카스텔라"]}
    assert fr.validate(out, "짭짤한 건 싫고 다른 쪽으로", {})[0]["avoid"] == ["짭짤한"]
