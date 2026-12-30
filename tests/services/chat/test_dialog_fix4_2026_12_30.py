"""2026-12-30 고친 뒤 사이트에서 다시 물어 틀린 문장 — 거르지 않은 새 후보, 덮인 답, 말하지 않은 금액."""

import pytest

from app.services.chat import baby_food, first_read as fr, followup, food_talk, quick_say as qs
from tests.services.chat.test_dialog_fix3_2026_12_30 import w  # noqa: F401
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


def test_budget_filters_the_new_search(w):  # noqa: F811
    w.shop.table["갈비탕 700g"] = [
        _cp("가마솥 갈비탕 700g", 8900, 901),
        _cp("소문난 갈비탕 700g", 29900, 902),
        _cp("왕 갈비탕 700g 4개", 23400, 903),
    ]
    w.ask("갈비탕 추천해줘")
    w.ask("만 원 안쪽으로")
    r = w.ask("700g으로")
    assert [x["title"] for x in r["items"]] == ["가마솥 갈비탕 700g"] and "맞지 않는 2개는 뺐어요" in r["text"]


def test_nothing_left_says_so(w):  # noqa: F811
    w.shop.table["라면 1개"] = [_cp("진라면 매운맛 110g", 1080, 915), _cp("참깨라면 컵 110g", 1260, 916)]
    w.ask("안 매운 라면 추천")
    w.ask("컵라면은 빼고")
    r = w.ask("5개 묶음 말고 낱개로는 안 팔아?")
    assert not r["items"] and "모두 맞는 상품이 없어요" in r["text"]
    assert w.ask("처음 조건으로")["items"]


def test_refused_dish_through_the_whole_turn(w):  # noqa: F811
    rows = [{"name": "삼겹살 된장찌개", "how": "끓인다"}, {"name": "삼겹살 숙주볶음", "how": "볶는다"}]
    w.s.first_reader = lambda *_a: {"act": "cook", "confidence": "high", "have": ["삼겹살"], "ideas": rows}
    w.ask("남은 삼겹살로 뭐 만들지")
    r = w.ask("찌개 말고 다른 거")
    assert "숙주볶음" in r["text"] and "된장찌개" not in r["text"]


def test_big_ones_are_gone_when_searched_again(w):  # noqa: F811
    w.shop.table["식용유"] = [
        _cp("콩기름 식용유 900ml", 3900, 941),
        _cp("콩기름 식용유 업소용 대용량, 4.5L, 4개", 59900, 942),
        _cp("포마스 식용유, 2개, 3L", 49980, 943),
    ]
    out = {"act": "change", "confidence": "high", "kinds": ["식용유"], "avoid": ["큰 거"]}
    w.ask("식용유 추천해줘")
    w.s.first_reader = lambda *_a: out
    r = w.ask("큰 거 말고")
    assert [x["title"] for x in r["items"]] == ["콩기름 식용유 900ml"]


def test_no_peanut_says_it_is_not_sure(w):  # noqa: F811
    w.shop.table["견과류"] = [_cp("하루견과 20g, 50개", 38900, 951), _cp("볶음 땅콩 500g", 7900, 952)]
    w.shop.table["견과류 500g"] = [_cp("토핑 믹스 견과 500g", 10550, 953)]
    w.ask("견과류 추천해줘")
    r = w.ask("땅콩은 빼고")
    assert not any("땅콩" in x["title"] for x in r["items"])
    assert "땅콩이 들어 있을 수 있어요" in r["text"] and "알레르기 표시" in r["text"]
    assert "땅콩이 들어 있을 수 있어요" in w.ask("500g으로")["text"]
    assert followup.unsure_note("해표", ["해표 올리브유"]) is None


def test_size_asked_leaves_out_far_ones(w):  # noqa: F811
    w.shop.table["견과류"] = [_cp("하루견과 20g, 50개", 38900, 951)]
    rows = [
        _cp("토핑 믹스 견과 500g", 10550, 961),
        _cp("하루 웰빙견과, 20g, 100개", 35330, 962),
        _cp("구운 견과 450g", 9900, 963),
        _cp("모둠 견과 선물", 11780, 964),
    ]
    w.shop.table["견과류 500g"] = rows
    w.ask("견과류 추천해줘")
    r = w.ask("500g으로")
    titles = [x["title"] for x in r["items"]]
    assert "하루 웰빙견과, 20g, 100개" not in titles and len(titles) == 3
    assert "크게 다른 1개는 뺐어요" in r["text"]


def test_far_sizes_stay_when_nothing_fits(w):  # noqa: F811
    w.shop.table["견과류 500g"] = [_cp("하루 웰빙견과, 20g, 100개", 35330, 962)]
    w.ask("견과류 추천해줘")
    assert w.ask("500g으로")["items"]


def test_single_pack_keeps_mild(w):  # noqa: F811
    w.shop.table["라면 1개"] = [_cp("신라면 120g 1개", 900, 911), _cp("곰탕 라면 110g 1개", 1000, 912)]
    w.ask("안 매운 라면 추천")
    r = w.ask("5개 묶음 말고 낱개로는 안 팔아?")
    assert [x["title"] for x in r["items"]] == ["곰탕 라면 110g 1개"]
    assert followup.mentions("매운 것", "소컵라면 20종 (너굴2+신2+새우2)")


def test_cheapest(w):  # noqa: F811
    w.ask("갈비탕 추천해줘")
    r = w.ask("젤 싼거")
    assert r["stage"] == "shopping_followup" and r["items"][0]["title"] == "비비고 갈비탕 700g"


def test_real_honey_then_acacia_has_no_sugar_fed(w):  # noqa: F811
    w.shop.table["아카시아꿀"] = [_cp("아카시아 사양꿀, 2.4kg", 20820, 921), _cp("아카시아 벌꿀 1kg", 18900, 922)]
    w.ask("꿀 살 건데 진짜 꿀인지 어떻게 알아")
    r = w.ask("아카시아로 보여줘")
    assert [x["title"] for x in r["items"]] == ["아카시아 벌꿀 1kg"] and "사양" in r["text"]


def test_pregnancy_tuna_is_not_covered_by_the_second_reader(w):  # noqa: F811
    w.s.domain_reader = lambda *_a, **_k: {"domain": "health", "confidence": "high"}
    assert w.ask("임신 중인데 참치회 먹어도 돼")["stage"] == "quick_tuna"


def test_share_picks_again(w):  # noqa: F811
    w.ask("사흘 동안 혼자 저녁 해먹을 거 짜줘")
    before = w.ask("둘째날 매운 거 말고")["text"]
    r = w.ask("재료 남는 거 없게")["text"]
    assert "재료가 겹치는 쪽으로 다시 골랐어요" in r and "겹쳐 쓰는 재료" in r
    day = lambda s, n: s.split(f"**{n}째 날** ")[1].split(" —")[0]  # noqa: E731
    assert day(r, "둘") == day(before, "둘") and day(r, "셋") != day(before, "셋")


def test_price_just_said_is_not_a_budget(w):  # noqa: F811
    calc = {"act": "calc", "confidence": "high", "count": "100", "count_unit": "g", "each_won": 12180, "each_per": 300}
    w.s.first_reader = lambda *_a: calc
    r = w.ask("황태채 300g에 12,180원이면 100g당 얼마예요?")
    assert "4,060원" in r["text"] and "까지" not in r["text"] and "남아요" not in r["text"]


def test_what_to_look_for():
    b = baby_food.read("15개월 아기 치즈 먹여도 되나요")
    assert baby_food.follow("그럼 뭘 봐야 돼 살 때", b) == "pick" and "살균" in baby_food.follow_md("pick", b)
    honey = baby_food.read("8개월 아기 꿀 먹여도 돼?")
    assert baby_food.follow("그럼 뭘로 달게 해?", honey) == "instead"


def _kinds(text, kinds, act="change", state=None):
    out = {"act": act, "confidence": "high", "kinds": kinds}
    return fr.validate(out, text, state or {})[0]["kinds"]


def test_kinds():
    assert _kinds("얼큰한 거 말고 맑은 거", ["맑은 국", "죽"])[:2] == ["콩나물국", "죽"]
    assert _kinds("짭짤한 쪽으로", ["과자"])[0] == "감자칩"
    assert _kinds("짭짤한 쪽으로", ["과자"], state={"talk_read": {"keep": ["살은 안 쪘으면"]}})[0] == "구운 김"
    assert _kinds("짭짤한 쪽으로", ["저당 과자"])[0] == "구운 김"
    assert _kinds("짭짤한 크래커로", ["크래커"])[0] == "크래커"


def test_other_idea_asks_for_cook():
    text = "새로 사지 않고 치킨으로 만들 요리, 밥 말고 다른 걸로"
    assert "cook" in fr.lacking({"act": "change", "confidence": "high", "kinds": ["치킨샐러드"]}, text, {})


def test_better_answer_may_name_what_to_check():
    out = {"answer": "떡 쪽이 고르기 쉬워요. 우유가 들었는지 원재료명을 보세요.", "topic": "식빵 떡"}
    assert "우유" in food_talk.checked(out, "우유를 피해야 할 때 식빵보다 떡 쪽이 나은지 알려줘", ["우유"])["answer"]
    assert "우유" not in food_talk.checked(out, "떡 어때", ["우유"])["answer"]
    assert qs.mend("제일 싼 거", {}) == "제일 싼 거"


def test_refused_kind_is_not_cooked_again():
    text = "새로 사지 않고 삼겹살로 만들 요리, 찌개 말고 다른 거"
    ideas = [{"name": "삼겹살 김치찌개", "how": "끓인다"}, {"name": "삼겹살 숙주볶음", "how": "볶는다"}]
    out = {"act": "cook", "confidence": "high", "have": ["삼겹살"], "ideas": ideas}
    assert [x["name"] for x in fr.validate(out, text, {})[0]["ideas"]] == ["삼겹살 숙주볶음"]
    assert "'찌개'" in fr.lacking(dict(out, ideas=ideas[:1]), text, {})
    rice = "새로 사지 않고 치킨으로 만들 요리, 밥 말고 다른 걸로"
    rows = [{"name": "치킨마요덮밥", "how": "얹는다"}, {"name": "치킨랩", "how": "만다"}]
    got = fr.validate({"act": "cook", "confidence": "high", "have": ["치킨"], "ideas": rows}, rice, {})[0]
    assert [x["name"] for x in got["ideas"]] == ["치킨랩"]
    assert fr.cook_no("그거 말고 다른 거") is None and fr.cook_no("삼겹살로 뭐 해 먹지") is None


def test_no_cup_and_not_fattening():
    assert followup.mentions("컵라면", "오뚜기 참깨라면 컵 110g") and followup.mentions("컵라면", "라면볶이 용기 120g")
    assert not followup.mentions("컵라면", "삼양라면 120g 5개")
    assert _kinds("살은 안 쪘으면 좋겠고", ["과자", "젤리"])[0] == "곤약젤리"
    assert _kinds("살은 안 쪘으면 좋겠고", ["젤리", "과자"])[0] == "곤약젤리"


def test_over_one_kilo(w):  # noqa: F811
    w.shop.table["아카시아꿀"] = [_cp("아카시아 벌꿀 1kg", 18900, 931), _cp("아카시아 벌꿀 2.4kg", 45000, 932)]
    r = w.ask("아카시아꿀 추천해줘 1kg 넘는 걸로")
    assert [x["title"] for x in r["items"]] == ["아카시아 벌꿀 2.4kg"] and "1kg을 넘지 않는" in r["text"]


def test_no_big_leaves_no_bulk_box(w):  # noqa: F811
    w.shop.table["식용유"] = [_cp("콩기름 식용유 900ml", 3900, 941), _cp("업소용 식용유 대용량 18L", 59900, 942)]
    assert len(w.ask("식용유 추천해줘")["items"]) == 2
    r = w.ask("큰 거 말고")
    assert not any("18L" in x["title"] for x in r["items"])


def test_excluding_keeps_extra_finds(w):  # noqa: F811
    w.shop.table["올리브유"] = [
        _cp("가나 포마스 올리브오일", 10750, 971),
        _cp("해표 압착 올리브유", 6500, 972),
        _cp("다라 압착 올리브유", 9900, 973),
    ]
    w.shop.table["올리브오일"] = [
        _cp("해표 퓨어 올리브오일 900ml", 12000, 974),
        _cp("사아 퓨어 올리브오일 500ml", 13800, 975),
    ]
    w.ask("올리브유 추천해줘")
    w.ask("더 찾아보기")
    r = w.ask("해표 빼고")
    titles = [x["title"] for x in r["items"]]
    assert "사아 퓨어 올리브오일 500ml" in titles and not any("해표" in t for t in titles)
    assert len(titles) == len(set(titles)) == 3


def test_no_milk_leaves_out_butter_and_cream(w):  # noqa: F811
    w.shop.table["과자"] = [
        _cp("감자 과자 60g", 1500, 981),
        _cp("과자 세트 오뜨 생크림 빅파이", 28800, 982),
        _cp("버터와플 과자 300g", 5800, 983),
        _cp("땅콩버터 샌드 과자 200g", 4800, 984),
        _cp("쌀과자 200g", 3000, 985),
    ]
    assert len(w.ask("과자 추천해줘")["items"]) == 5
    r = w.ask("우유는 빼고")
    titles = [x["title"] for x in r["items"]]
    assert sorted(titles) == ["감자 과자 60g", "땅콩버터 샌드 과자 200g", "쌀과자 200g"]
    assert "치즈·버터·생크림" in r["text"] and "포장의 원재료명" in r["text"]


@pytest.mark.parametrize(
    ("name", "out"),
    [
        ("비건 치즈 200g", False),
        ("카카오버터 100g", False),
        ("오트 밀크 1L", False),
        ("아몬드 우유", False),
        ("두유 190ml", False),
        ("크림치즈 200g", True),
        ("서울우유 1L", True),
    ],
)
def test_plant_based_is_not_milk(name, out):
    from app.services.chat import followup

    assert (not followup.exclude_view([{"title": name}], "우유")) is out


@pytest.mark.parametrize("say", ["대용량 말고", "큰 거 말고", "너무 큰 건 말고"])
def test_no_big_counts_liquid_packs(w, say):  # noqa: F811
    w.shop.table["간장"] = [
        _cp("가나 양조간장 500ml", 5900, 991),
        _cp("다라 진간장 1.8L, 2개", 15900, 992),
        _cp("마바 진간장 1.8L", 8900, 993),
    ]
    w.ask("간장 추천해줘")
    assert sorted(x["title"] for x in w.ask(say)["items"]) == ["가나 양조간장 500ml", "마바 진간장 1.8L"]


def test_water_is_bought_in_bundles():
    from app.services.chat import consult

    assert not consult.big({"title": "생수 2L, 4개", "volume_ml": 8000})


def test_low_sugar_puts_zero_first(w):  # noqa: F811
    w.shop.table["저당 젤리"] = [
        _cp("비건젤리 벨트, 50g, 5개", 5500, 996),
        _cp("가나제로 젤리 17개입", 4700, 997),
        _cp("다라 제로젤리 사워", 13060, 998),
    ]
    r = w.ask("저당 젤리 추천해줘")
    assert r["items"][-1]["title"] == "비건젤리 벨트, 50g, 5개"
    assert "'저당·제로·무설탕' 표기" in r["text"] and "'저당' 표기" not in r["text"]


def test_unknown_weight_is_said(w):  # noqa: F811
    w.shop.table["견과류 500g"] = [_cp("토핑 견과 500g", 10500, 1001), _cp("믹스너트 5종 견과류", 11780, 1002)]
    assert "1개는 상품명에 무게가 없거나" in w.ask("견과류 500g 추천해줘")["text"]


def test_known_ingredients_are_left_out(w):  # noqa: F811
    w.shop.table["과자"] = [
        _cp("[가게] 해태 홈런볼 초코 41g 4번들 3개", 29900, 1011),
        _cp("감자 과자 60g", 1500, 1012),
        _cp("쌀과자 200g", 3000, 1013),
    ]
    assert len(w.ask("과자 추천해줘")["items"]) == 3
    r = w.ask("우유는 빼고")
    assert sorted(x["title"] for x in r["items"]) == ["감자 과자 60g", "쌀과자 200g"]
    assert "홈런볼" in r["text"] and "혼합분유" in r["text"] and "확인하지 못했어요" in r["text"]


@pytest.mark.parametrize(
    ("title", "word", "said"),
    [
        ("해태 홈런볼 초코 41g 3개", "우유", "혼합분유"),
        ("해태 고향만두 450g", "우유", "알레르기 표시"),
        ("해태 고향만두 450g", "계란", "알레르기 표시"),
        ("해태 고향만두 450g", "땅콩", None),
        ("삼양라면 120g 5개", "굴", None),
        ("처음 보는 과자 100g", "우유", None),
        ("해태 홈런볼 초코 41g", "해태", None),
    ],
)
def test_made_with_says_only_what_is_written(title, word, said):
    from app.services.commerce import made_with

    assert (made_with.find(title, word) or {}).get("as") == said
