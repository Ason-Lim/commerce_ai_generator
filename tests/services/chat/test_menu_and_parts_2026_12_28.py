"""'전복 내장만 따로 파나요?'·'고구마 된장국이 있어요?' — 어느 식품에나 같은 규칙인지 본다 (2026-12-28 사용자 PDF)."""

from types import SimpleNamespace

import pytest

from app.services.chat import explain
from app.services.chat.service import shopping_terms
from app.services.commerce import main_food
from app.services.recipe_chat import ai_recipe, menu_check, menu_plan, pack_fit, whole_food
from app.services.recipe_chat.service import RecipeChat
from tests.dialog_eval.world import World
from tests.services.chat.test_kit_people_2026_12_26 import item, lists

IDEAS = [
    ("고구마맛탕", "간식"),
    ("고구마튀김", "튀김"),
    ("고구마된장국", "국"),
    ("고구마밥", "밥"),
    ("고구마라떼", "음료"),
]
NAMED = {
    "고구마맛탕": 48,
    "고구마튀김": 45,
    "고구마된장국": 3,
    "고구마밥": 40,
    "고구마라떼": 44,
}  # 제목에 이름이 적힌 글 수


def md(r):
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def chips(r):
    return [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


def world(db, shelf=()):
    w = World(db)
    w.calls = []

    def shop(q, _p, _s):
        w.calls.append(q)
        return {"items": [dict(i) for i in shelf], "recommendation_path": "canonical_provider"}

    w.s.shopping = shop
    w.s.recipe.menu_ideas = lambda _t: {"dishes": [{"dish": d, "role": r, "why": "흔한 요리"} for d, r in IDEAS]}
    w.s.recipe.menu_count = lambda dish, _core, _key: NAMED.get(dish)
    return w


def talk(w, *says):
    out, sid = [], None
    for s in says:
        out.append(w.s.handle(sid, message=s))
        sid = out[-1]["session_id"]
    return out


# ── 메뉴 ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_menu_ask_gets_common_dishes_and_no_shopping_list(sqlite_db):
    w = world(sqlite_db)
    r, more = talk(w, "고구마로 만들 수 있는 메뉴 세 가지 추천해 줘", "고구마로 만들 수 있는 다른 메뉴 추천해 줘")
    assert "고구마맛탕" in md(r) and "고구마된장국" not in md(r) + md(more)
    assert chips(r)[:3] == ["고구마맛탕 만드는 법", "고구마튀김 만드는 법", "고구마밥 만드는 법"]
    assert "함께 살 재료" not in md(r) and not w.calls  # 메뉴를 고르기 전에는 살 것을 늘어놓지 않는다
    assert chips(more)[0] == "고구마라떼 만드는 법" and "고구마맛탕" not in md(more)


@pytest.mark.parametrize(
    "say",
    [
        "무로 만들 수 있는 메뉴 추천해 줘",
        "달걀로 만들 수 있는 요리 알려줘",
        "두부로 해 먹을 만한 반찬 추천해 줘",
        "감자로 만들 메뉴 추천해 줘",
    ],
)
@pytest.mark.parametrize("food", ["무", "달걀", "두부", "감자"])
def test_menu_ask_never_searches_products(sqlite_db, say, food):
    """AI 가 '상품 찾기'로 읽어도 메뉴로 답한다 — '무로'라는 상품을 찾았다 (12-29 실제 사이트)."""
    w = world(sqlite_db, [item("무 1개", 2900, 1), item("달걀 30구", 9900, 2)])
    w.s.first_reader = lambda _t: {"act": "find", "kinds": [food], "want": "find", "confidence": "high"}
    r = talk(w, say)[0]
    assert r["stage"] == "recipe_menu_ideas" and not w.calls


@pytest.mark.parametrize(
    "say",
    [
        "쌀로 만든 과자 추천해 줘",
        "두부로 만든 간편식 메뉴 상품 추천해 줘",
        "선물로 할 음식 추천해 줘",
        "무 추천해 줘",
        "간식으로 만들 요리 추천해 줘",
        "캠핑으로 할 요리 추천해 줘",
        "3만원으로 만들 수 있는 요리 추천해 줘",
    ],
)
def test_product_asks_are_not_menu_asks(say):
    assert not menu_plan.asks_menu(say)


def test_first_one_still_opens_the_recipe(sqlite_db):
    w = world(sqlite_db)
    opened = []
    w.s._open_dish = lambda sid, dish, _x: opened.append(dish) or w.s._response(sid, "recipe_guide", [])
    talk(w, "고구마로 만들 수 있는 메뉴 세 가지 추천해 줘", "첫 번째 걸로")
    assert opened == ["고구마맛탕"]


class Blog:
    """네이버 블로그 검색 대신 — (제목, 요약) 목록을 돌려준다."""

    def __init__(self, posts):
        self.posts, self.asked = posts, []

    def search(self, query, kind, display):
        self.asked.append(query)
        return [SimpleNamespace(title=t, desc=d) for t, d in self.posts.get(query, [])]


def test_only_titles_with_the_dish_name_count():
    menu_check._MEMO.clear()
    blog = Blog({
        "고구마된장국": [("고구마 넣은 된장국 끓이기", ""), ("고구마 된장국", ""), ("시래기된장국", "고구마")],
        "소고기 미역국": [("소고기 미역국 끓이는 법", ""), ("생일 미역국", "한우를 볶아서"), ("미역국", "조개를 넣고")],
        "무 잡채": [("잡채 만들기", "시금치나물 무침도"), ("무로 만든 잡채", "")],
    })  # fmt: skip
    count = menu_check.counter(blog)
    assert count("고구마된장국", "고구마", "고구마") == 1  # 전체 글 수(24만)가 아니라 제목으로 센다
    assert count("미역국", "소고기", "소고기") == 2
    assert count("잡채", "무", "무") == 1
    count("잡채", "무", "무")
    assert blog.asked == ["고구마된장국", "소고기 미역국", "무 잡채"]  # 같은 요리는 다시 찾지 않는다


def test_bare_names_get_the_ingredient():
    assert [menu_check.named(d, "봄동") for d in ("전", "나물", "된장국", "비빔밥")] == [
        "봄동전",
        "봄동나물",
        "봄동된장국",
        "봄동비빔밥",
    ]
    assert menu_check.named("미역국", "소고기") == "미역국" and menu_check.named("맛탕", "고구마") == "맛탕"


def test_rarely_written_food_keeps_its_best_known_dishes():
    n = {"매생이국": 18, "매생이전": 12, "매생이피자": 1}
    got = menu_check.common([{"dish": d} for d in n], "매생이", "매생이", lambda d, _c, _k: n[d])
    assert [d["dish"] for d in got] == ["매생이국", "매생이전"]


@pytest.mark.parametrize(
    "core,dish,other",
    [
        ("고구마", "고구마줄기볶음", True),
        ("고구마", "고구마순김치", True),
        ("무", "무청된장국", True),
        ("고추", "고춧잎나물", True),
        ("호박", "호박잎쌈", True),
        ("토란", "토란대볶음", True),
        ("고구마", "고구마튀김", False),
        ("고구마줄기", "고구마줄기볶음", False),
        ("배추", "배춧잎전", False),
        ("사과", "사과청", False),
        ("오징어", "오징어순대", False),
        ("무", "무생채", False),
    ],
)
def test_dish_of_another_ingredient(core, dish, other):
    """고구마를 산 손님은 고구마줄기볶음을 만들 수 없다."""
    assert menu_check.split_off(dish, core) is other


@pytest.mark.parametrize(
    "core,dish,item,other",
    [
        ("두부", "순두부찌개", "순두부", True),
        ("무", "무말랭이무침", "무말랭이", True),
        ("콩", "두부조림", "두부", True),
        ("토마토", "카프레제", "모짜렐라치즈", False),
        ("매생이", "매생이칼국수", "칼국수면", False),
        ("꽃게", "꽃게라면", "라면", False),
        ("호박", "호박죽", "늙은호박", False),
        ("명태", "동태찌개", "동태", False),
        ("명태", "코다리조림", "코다리", False),
    ],
)
def test_more_to_buy_is_not_another_ingredient(core, dish, item, other):
    """실제 AI 는 '더 사는 재료'도 함께 적었다 (12-28 맥, 재료 40가지)."""
    assert bool(menu_check.own([{"dish": dish, "buy_other": item}], core)) is not other


def test_other_ingredient_is_never_suggested():
    dishes = [("무생채", ""), ("시래기국", "시래기"), ("무청볶음", ""), ("깍두기", "무")]
    out = {"dishes": [{"dish": d, "role": "반찬", "buy_other": b} for d, b in dishes]}
    assert [d["dish"] for d in menu_check.ideas(lambda _t: out, "무", "무", lambda *_a: 50)] == ["무생채", "깍두기"]
    assert [d["dish"] for d in menu_plan.validate(out, "무", any_name=True)] == ["무생채", "깍두기"]


def test_unknown_count_is_not_rare():
    rows = [{"dish": "감자전", "why": ""}, {"dish": "감자탕국전", "why": ""}]
    assert menu_check.common(rows, "감자", "감자", lambda *_a: None) is None
    left = menu_check._reviewed(rows, "감자", lambda _c, _i: [{"ok": True}, {"ok": False, "note": "없는 요리"}])
    assert [d["dish"] for d in left] == ["감자전"]
    assert menu_check._reviewed(rows, "감자", lambda _c, _i: None) == rows  # 검토도 안 되면 있는 대로


def test_meal_plan_uses_the_same_check():
    dishes = [{"dish": d, "role": r, "main_per_serving": g, "sides": []} for d, r, g in
              [("고구마된장국", "국", 100), ("고구마맛탕", "반찬", 0), ("고구마밥", "밥", 80), ("고구마튀김", "튀김", 100)]]  # fmt: skip
    plan = {"ingredient": "고구마", "label": "고구마", "meal": "저녁", "servings": 2}
    got, by = menu_plan.pick(lambda _t: {"dishes": dishes}, plan, lambda dish, _core, _key: NAMED[dish])
    assert by == "ai" and [d["dish"] for d in got] == ["고구마맛탕", "고구마밥", "고구마튀김"]
    assert not got[0]["reuse"]  # 맛탕은 앞 요리에서 남은 것으로 만들지 않는다


@pytest.mark.parametrize("say,n", [("메뉴 세 가지", 3), ("메뉴 5가지 알려줘", 5), ("뭐 해 먹지", 3), ("두 가지만", 2)])
def test_how_many(say, n):
    assert menu_check.how_many(say) == n


# ── 한 재료에서 나오는 부위 ──────────────────────────────────────────────────────────────────────────────────────
def rec(*rows):
    return {"ingredients": [{"name": n, "amount": a} for n, a in rows], "steps": []}


@pytest.mark.parametrize(
    "rows,left",
    [
        ([("전복", "4마리"), ("전복 내장", "4개")], ["전복"]),
        ([("활전복", "4마리"), ("전복내장", "4개")], ["활전복"]),
        ([("새우", "10마리"), ("새우 머리", "10개"), ("새우 껍질", "약간")], ["새우"]),
        ([("쌀", "1컵"), ("쌀뜨물", "3컵")], ["쌀"]),
        ([("전복 살", "4개"), ("전복 내장", "4개")], ["전복"]),
        ([("깐 새우", "10마리"), ("새우 머리", "10개")], ["깐 새우", "새우 머리"]),  # 깐 새우에는 머리가 없다
        ([("돼지고기", "300g"), ("돼지 등뼈", "1kg")], ["돼지고기", "돼지 등뼈"]),
        ([("고추", "2개"), ("고추기름", "1큰술")], ["고추", "고추기름"]),
        ([("달걀", "1개"), ("달걀노른자", "3개")], ["달걀", "달걀노른자"]),  # 개수가 뜻이 있어 재료표에는 둔다
        ([("전복 내장", "4개"), ("쌀", "1컵")], ["전복 내장", "쌀"]),
    ],
)
def test_parts_are_not_bought_twice(rows, left):
    assert [i["name"] for i in ai_recipe.merge_uses(rec(*rows))["ingredients"]] == left


PORRIDGE = {
    "title": "전복죽", "summary": "고소한 죽", "servings": "2인분", "tools": ["냄비"], "tips": [],
    "ingredients": [{"name": n, "amount": a} for n, a in [("쌀", "1컵"), ("전복", "4마리"), ("전복 내장", "4개"), ("참기름", "1큰술"), ("물", "1L")]],
    "steps": ["쌀을 씻어 30분 불려 주세요.", "전복을 닦고 살과 전복 내장을 따로 떼어 주세요.", "냄비에 참기름을 두르고 쌀을 볶다가 전복 내장과 물을 넣고 끓여 주세요."],
}  # fmt: skip


def test_asking_whether_a_part_is_sold(sqlite_db):
    shelf = [item("완도 활전복 1kg", 29900, 1), item("완도 전복내장 500g 냉동", 15900, 2)]
    w = world(sqlite_db, shelf)
    ai = ai_recipe.AiRecipes(
        lambda _t: PORRIDGE,
        identifier=lambda _t: {"known": True, "what": "죽", "core_ingredients": ["전복", "쌀"], "method": "끓이기"},
    )
    w.s.recipe = RecipeChat(statement_factory=str, ai_recipes=ai)
    card, part, rice = talk(w, "전복죽 만드는 방법", "전복 내장만 따로 파나요?", "쌀은 어디서 팔아요?")
    names = [i["name"] for b in card["blocks"] if b["type"] == "recipe_card" for i in b["data"]["ingredients"]]
    assert "전복" in names and "전복 내장" not in names
    assert "따로 사지 않으셔도 돼요" in md(part) and "전복 4마리를" in md(part)
    assert [c["title"] for c in lists(part)[0]["items"]] == ["완도 전복내장 500g 냉동"]
    assert rice["stage"] == "recipe_products" and w.calls == ["전복 내장", "쌀"]


# ── 요리 이름의 주재료 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "query,title,same",
    [
        ("고구마 된장국", "머그바 가마솥에 끓인 국내산 된장 시래기국, 500g, 3개", False),
        ("고구마 된장국", "말린고구마줄기 300g 된장국재료", False),
        ("소고기 미역국", "비비고 미역국 500g", False),
        ("소고기 미역국", "한우 미역국 500g", True),
        ("전복죽", "비비고 버섯야채죽 420g", False),
        ("새우볶음밥", "쉬림프 볶음밥 300g", True),
        ("전복 내장", "완도 활전복 1kg", False),
        ("버섯전골", "능이전골 1kg", True),  # 넓은 말은 상품명에 낱낱의 이름이 적힌다
        ("떡볶이", "국물떡볶이 2인분", True),
        ("굴국밥", "정통 순대국다대기 5kg 돼지국밥 순대국양념", False),
        ("굴국밥", "통영 매생이굴국밥 600g", True),
        ("굴전", "영광 굴비 10미 무료배송", False),
        ("무조림", "무료배송 고등어조림", False),
        ("미역국", "성게미역국 500g", True),
        ("된장찌개", "우삼겹 순두부찌개 밀키트 2인분", True),  # 그 자체가 요리 이름 — 다른 검사가 맡는다
        ("고구마", "해남 꿀밤 3kg", True),  # 요리 이름이 아니면 건드리지 않는다
    ],
)
def test_title_must_have_the_main_food(query, title, same):
    cards, miss = main_food.only(query, [{"title": title}])
    assert bool(cards) is same and bool(miss) is not same


SOUP = [
    item("머그바 가마솥에 끓인 국내산 된장 시래기국, 500g, 3개", 14950, 11),
    item("하루애 시래기된장국 140gx4개입", 16900, 12),
]


@pytest.mark.parametrize("ai", [None, {"act": "find", "kinds": ["고구마 된장국"], "want": "find"}])
def test_no_other_soup_is_shown_as_a_match(sqlite_db, ai):
    w = world(sqlite_db, SOUP)
    if ai:
        w.s.first_reader = lambda _t: ai
    r = talk(w, "고구마 된장국이 있어요?")[0]
    assert not lists(r) and "**고구마 된장국** 이름이 맞는 상품을 찾지 못했어요" in md(r) and "된장국이'" not in md(r)
    assert {"고구마 된장국 만드는 법", "된장국 추천해 줘"} <= set(chips(r)) and "상황에 맞춰" not in md(r)


@pytest.mark.parametrize("ai", [None, {"act": "unknown_fact"}, {"act": "order"}, {"act": "explain", "say": "국이에요"}])
@pytest.mark.parametrize("say", ["바지락 칼국수가 있어요?", "바지락 칼국수 파나요?", "혹시 바지락 칼국수 있나요?"])
def test_is_it_sold_always_searches(sqlite_db, ai, say):
    """같은 말에 어떤 때는 상품을, 어떤 때는 '확인할 수 없어요'라고 답했다 (12-28 실제 AI)."""
    w = world(sqlite_db, [item("손질 바지락 칼국수 2인분", 9900, 1), item("농심 멸치 칼국수", 4900, 2)])
    if ai:
        w.s.first_reader = lambda _t: ai if "있" in _t or "파" in _t else {"act": "find", "kinds": ["바지락 칼국수"]}
    r = talk(w, say)[0]
    assert w.calls[0] == "바지락 칼국수"
    assert [c["title"] for x in lists(r) for c in x["items"]] == ["손질 바지락 칼국수 2인분"]


@pytest.mark.parametrize(
    "say", ["쌀 있어요?", "이거 있어요?", "고구마 된장국이 있어요", "된장국 끓이는 법 있어요?", "매운 거 있어요?"]
)
def test_other_words_are_left_alone(say):
    assert main_food.asks_sold(say) is None


@pytest.mark.parametrize(
    "say,query",
    [
        ("소고기 미역국 추천해 줘", "소고기 미역국"),
        ("바지락 칼국수 사고 싶어요", "바지락 칼국수"),
        ("오징어 볶음밥 상품 보여줘", "오징어 볶음밥"),
        ("소고기 추천해 줘", "소고기"),
        ("소고기 미역국 재료 추천해 줘", "소고기"),
        ("미역국 끓일 소고기 추천해 줘", "소고기"),
    ],
)
def test_dish_name_is_searched_whole(say, query):
    assert shopping_terms(say)[0] == query


def test_unknown_lead_word_narrows_only_when_enough_is_left():
    cards = [{"title": t} for t in ("시래기 된장국 1", "시래기된장국 2", "시래기 된장국 3", "우거지된장국")]
    assert len(main_food.only("시래기 된장국", cards)[0]) == 3
    assert len(main_food.only("간편 된장국", cards)[0]) == 4


def test_naver_calls_are_spaced(monkeypatch):
    waits = []
    monkeypatch.setattr(menu_check.time, "sleep", waits.append)
    monkeypatch.setattr(menu_check.time, "monotonic", lambda: 1000.0)
    menu_check._NEXT[0] = 0.0
    for _ in range(3):
        menu_check._wait()
    menu_check._NEXT[0] = 0.0
    assert [round(x, 2) for x in waits] == [menu_check.GAP, menu_check.GAP * 2]


def test_borderline_dish_is_used_only_when_short():
    n = {"고구마튀김": 47, "맛탕": 49, "고구마라떼": 47, "고구마채전": 28}
    rows = [{"dish": d} for d in n]
    pick = lambda r: [d["dish"] for d in menu_check.common(r, "고구마", "고구마", lambda d, _c, _k: n[d])]  # noqa: E731
    assert "고구마채전" not in pick(rows) and "고구마채전" in pick(rows[1:])


def test_other_dish_with_the_same_ingredient_is_dropped():
    cards = [{"title": t} for t in ("온식구 소고기미역국 500g", "다림죽 쇠고기미역죽 500g", "신우 소고기 맛시다 2kg")]
    assert [c["title"] for c in main_food.only("소고기 미역국", cards)[0]] == ["온식구 소고기미역국 500g"]
    assert len(main_food.only("소고기 미역국", cards[1:])[0]) == 2  # 하나뿐이 아니라 아예 없으면 재료가 맞는 것은 둔다
    assert main_food.only("소고기 미역국", cards[1:], strict=True)[0] == []


@pytest.mark.parametrize("shelf", [[], SOUP])
def test_nothing_found_still_gives_where_to_go(sqlite_db, shelf):
    r = talk(world(sqlite_db, shelf), "고구마 된장국이 있어요?")[0]
    assert {"고구마 된장국 만드는 법", "된장국 추천해 줘"} <= set(chips(r))


@pytest.mark.parametrize("say", ["고구마 된장국이 있어요?", "고구마된장국 추천해 줘"])
@pytest.mark.parametrize("ai", [None, {"act": "find", "kinds": ["고구마 된장국"], "want": "find"}])
def test_wider_search_does_not_bring_back_the_other_dish(sqlite_db, monkeypatch, ai, say):
    """처음부터 맞는 상품이 0개면 이름 조각('된장국')만 맞는 상품이 재료 확인 없이 '추가 후보'로 나왔다."""
    monkeypatch.setenv("COUPANG_PARTIAL_ON_ZERO", "on")
    w = world(sqlite_db, [item("[컵쿡 에브리데이] 5초완성 구수한 국산 냉이된장국, 3개, 40g", 9900, 31)])
    if ai:
        w.s.first_reader = lambda _t: ai
        w.s.keyword_extractor = lambda _t: {"keyword": "고구마 된장국"}
    r = talk(w, say)[0]
    assert not lists(r)
    assert "된장국 추천해 줘" in chips(r)


def test_particle_is_kept_when_it_is_the_name():
    assert main_food.without_particle("고구마 된장국이", "고구마 된장국이 있어요?") == "고구마 된장국"
    assert main_food.without_particle("떡볶이", "떡볶이 있어요?") == "떡볶이"
    assert main_food.without_particle("바지락 칼국수가", "바지락 칼국수가 있어요?") == "바지락 칼국수"
    assert main_food.without_particle("냉이", "냉이 있어요?") == "냉이"


# ── 필요량과 견줄 상품 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "title,grams",
    [
        ("늘해랑 꿀고구마, 3kg(중, 60-100g내외), 1개", 3000),
        ("감자 5kg (100~150g)", 5000),
        ("고구마 3kg 5kg", None),
    ],
)
def test_piece_size_is_not_a_weight_option(title, grams):
    assert explain.parse_weight(title)["weight"] == grams


def test_cooked_one_is_not_the_raw_ingredient():
    need = {"name": "고구마", "amount": "440", "unit": "g", "display": "440g"}
    kept, line = pack_fit.arrange(
        [
            {"title": t}
            for t in ("해남 고구마 1kg", "직화 아이스 군고구마 150g 20개", "고구마말랭이 300g", "고구마 10kg")
        ],
        need,
    )
    assert [c["title"] for c in kept] == ["해남 고구마 1kg"] and "'대용량 고구마'라고" in line


def test_sells_is_a_question_about_buying():
    assert whole_food.sells("전복 내장만 따로 파나요?") and whole_food.sells("참기름 살 수 있어요?")
    assert not whole_food.sells("전복 내장은 어떻게 손질해요?") and not whole_food.sells("전복 몇 마리 사야 해요?")


# ── 2026-12-29 남은 세 가지 ───────────────────────────────────────────────────────────────────────────────────────
def test_salted_seafood_is_not_a_menu():
    rows = [
        {"dish": d, "buy_other": b}
        for d, b in (("동태찌개", ""), ("명란젓", ""), ("명란구이", "명란"), ("창난젓갈", ""))
    ]
    assert [d["dish"] for d in menu_check.own(rows, "명태")] == ["동태찌개"]


@pytest.mark.parametrize(
    "query,title,mix",
    [
        (
            "소고기 미역국",
            "간편국탕 6종(사골곰탕+미역국+육개장+두부듬뿍김치찌개)+김치볶음 80g x 5개, 1세트, 3.32kg",
            True,
        ),
        ("소고기 미역국", "(상온)비비고 진국설렁탕500gx2개+소고기미역국500gx2개", True),
        ("소고기 미역국", "건강예찬 6종 반찬 소고기미역국 제육볶음 밑반찬4종", True),
        ("소고기 미역국", "온식구 소고기미역국, 5개, 500g", False),
        ("소고기 미역국", "비비고 소고기미역국 500g + 500g", False),
        ("된장국", "신송 즉석국 블럭 된장국 6종 세트 (5개입 x 6박스)", False),
        ("된장국", "[당일출고] 머그바 가마솥에 끓인 국내산 된장 시래기국, 500g, 3개", False),
        ("미역국", "비비고 육개장 500g+미역국 500g", True),
        ("소고기", "한우 국거리+불고기 세트", False),  # 요리 이름이 아니면 건드리지 않는다
    ],
)
def test_mixed_sets(query, title, mix):
    assert main_food.mixed(query, title) is mix


def test_mixed_sets_are_kept_only_when_nothing_else(sqlite_db):
    good, mix = (
        item("온식구 소고기미역국 500g 5개", 15900, 1),
        item("간편국탕 6종(사골곰탕+소고기미역국+육개장)", 19900, 2),
    )
    seen = lambda shelf, say: [  # noqa: E731
        c["title"] for x in lists(talk(world(sqlite_db, shelf), say)[0]) for c in x["items"]
    ]
    assert seen([good, mix], "소고기 미역국 추천해 줘") == [good["product_name"]]
    assert seen([mix], "소고기 미역국 추천해 줘") == [mix["product_name"]]
    assert mix["product_name"] in seen([good, mix], "소고기 미역국 세트 추천해 줘")


def test_checked_menu_is_answered_from_the_store(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_CACHE", "1")
    monkeypatch.setenv("AI_CACHE_DB", str(tmp_path / "c.sqlite3"))
    asked, store = [], menu_check.Store()
    ask = lambda _t: asked.append(1) or {"dishes": [{"dish": d, "role": r} for d, r in IDEAS]}  # noqa: E731
    count = lambda d, _c, _k: NAMED[d]  # noqa: E731
    first = menu_check.ideas(ask, "고구마", "고구마", count, store=store)
    again = menu_check.ideas(ask, "고구마", "고구마", count, skip=["고구마맛탕"], store=store)
    assert len(asked) == 1 and [d["dish"] for d in again] == [d["dish"] for d in first][1:]
    monkeypatch.setattr(menu_check, "RULES", menu_check.RULES + 1)  # 규칙을 바꾸면 새로 만든다
    menu_check.ideas(ask, "고구마", "고구마", count, store=store)
    assert len(asked) == 2


def test_unchecked_menu_is_not_stored(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_CACHE", "1")
    monkeypatch.setenv("AI_CACHE_DB", str(tmp_path / "c.sqlite3"))
    store = menu_check.Store()
    menu_check.ideas(
        lambda _t: {"dishes": [{"dish": "감자전"}, {"dish": "감자국"}]}, "감자", "감자", lambda *_a: None, store=store
    )
    assert store.get("감자") is None


# ── 2026-12-29 저장된 목록에서 어색하던 메뉴 · 메뉴가 모자란 재료 ─────────────────────────────────────────────────
@pytest.mark.parametrize(
    "core,dish,name",
    [
        ("홍게", "게찜", "홍게찜"),
        ("홍게", "게장", "홍게장"),
        ("대파", "파김치", "대파김치"),
        ("애호박", "호박전", "애호박전"),
        ("새조개", "샤브샤브", "새조개샤브샤브"),
        ("고등어", "생선구이", "고등어구이"),
        ("소고기", "고기완자", "소고기완자"),
        ("고등어", "고등어구이", "고등어구이"),
        ("소고기", "미역국", "미역국"),
        ("명태", "동태찌개", "동태찌개"),
        ("고기", "고기구이", "고기구이"),
        ("떡", "떡국", "떡국"),
        ("고추", "고추전", "고추전"),
    ],
)
def test_dish_says_what_it_is_made_of(core, dish, name):
    assert menu_check.named(dish, core) == name


def test_ready_made_or_raw_is_not_a_menu():
    rows = [
        {"dish": d, "eat": e}
        for d, e in (("무생채", "집"), ("단무지", "완제품"), ("생무", "그대로"), ("깍두기", ""), ("무조림", None))
    ]
    assert [d["dish"] for d in menu_check.own(rows, "무")] == ["무생채", "깍두기", "무조림"]


def test_cooked_dish_is_kept_even_if_marked_raw():
    rows = [{"dish": d, "eat": "그대로"} for d in ("대게찜", "문어숙회", "군고구마", "홍시", "산낙지", "찐감자")]
    assert [d["dish"] for d in menu_check.own(rows, "대게")] == ["대게찜", "문어숙회", "군고구마"]


def test_rarely_cooked_food_says_so(sqlite_db):
    w = world(sqlite_db)
    w.s.recipe.menu_store = None
    w.s.recipe.menu_ideas = lambda _t: {"dishes": [{"dish": f"레드향{d}"} for d in ("청", "주스", "잼", "화채")]}
    w.s.recipe.menu_count = lambda d, _c, _k: {"레드향잼": 8, "레드향주스": 3}.get(d, 0)
    r = talk(w, "레드향으로 만들 수 있는 메뉴 추천해 줘")[0]
    said = str(r["blocks"])
    assert r["stage"] == "recipe_menu_ideas" and "많지 않아요" in said
    assert "레드향잼" in said and "레드향주스" in said and "레드향화채" not in said


def test_food_with_few_menus_is_checked_once(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_CACHE", "1")
    monkeypatch.setenv("AI_CACHE_DB", str(tmp_path / "c.sqlite3"))
    asked, store = [], menu_check.Store()
    ask = lambda _t: asked.append(1) or {"dishes": [{"dish": "야콘전"}, {"dish": "야콘국"}]}  # noqa: E731
    count = lambda d, _c, _k: 12 if d == "야콘전" else 1  # noqa: E731
    for _ in range(2):
        assert [d["dish"] for d in menu_check.ideas(ask, "야콘", "야콘", count, store=store)] == ["야콘전"]
    assert len(asked) == 1


def test_other_name_of_the_same_food_is_searched_as_it_is():
    menu_check._MEMO.clear()
    blog = Blog({"동태찌개": [("동태찌개 끓이는 법", "")] * 40})
    assert menu_check.counter(blog)("동태찌개", "명태", "명태") == 40
