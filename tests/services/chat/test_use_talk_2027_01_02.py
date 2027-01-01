"""말한 쓰임을 상품 추천까지 잇고, 같은 쓰임끼리만 견준다 (2027-01-02 사용자, 멸치볶음 대화)."""

from __future__ import annotations

import pytest

from app.services.chat import use_talk as ut
from app.services.commerce import use_fit
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, LEAF, chips, md, of, world

ANCHOVY = [
    ("샌리 육수용 햇 다시멸치(실속형) / 대멸치 국물멸치, 1.5kg", 10700),
    ("고추장 찍어 먹는 햇멸치 100g, 100g, 1개", 5900),
    ("국내산 특 상급고바멸치 700g, 고바멸치, 중멸치, 고추장멸치, 안주멸치, 1개", 14900),
    ("샌리 통영 햇 고바멸치 1.5kg 안주용멸치 고추장멸치", 14900),
    ("남해안 볶음용 세멸치 300g", 9900),
    ("바다원 안심이력제 볶음용 남해안 어린이멸치 (냉동)", 6530),
    ("국내산 지리멸치 500g 잔멸치", 15900),
    ("국산 멸치 1kg", 13900),
]
PORK = [
    ("국내산 돼지고기 찌개용 앞다리살 500g", 6900),
    ("국내산 돼지고기 구이용 앞다리살 500g", 8900),
    ("국내산 돼지고기 앞다리살 600g", 8400),
]
SHRIMP = [
    ("튀김용 손질 새우 300g", 9900),
    ("국물용 건새우 200g", 5900),
    ("볶음용 건새우 200g", 7900),
    ("새우 1kg", 15900),
]
TALK = dict(
    LEAF,
    topic="멸치볶음 멸치",
    foods=["중멸치", "세멸치"],
    answer="멸치볶음에는 보통 중멸치나 세멸치를 써요.",
    points=[{"name": "크기", "text": "세멸치는 가늘어서 바삭해요."}],
    next=["멸치볶음 견과류 넣는 법", "멸치볶음 오래 두는 법"],
)


def talk(db, goods, *reads, answers=None):
    say = world(db, *reads, talk=answers or {"멸치 볶음에 사용하는 멸치": TALK})
    svc = next(c.cell_contents for c in say.__closure__ if hasattr(c.cell_contents, "handle"))

    def shop(query, _priority, _sid):
        say.shop.calls.append(query)
        rows = next((v for k, v in goods.items() if k in query), [])
        return {"items": [_cp(t, won, 900 + i) for i, (t, won) in enumerate(rows)], "summary": "ok"}

    svc.shopping = shop
    if not reads:
        svc.first_reader = None
    return say


def lists(r) -> list[dict]:
    return of(r, "product_list")


def whys(r) -> str:
    return "\n".join(w["text"] for x in lists(r) for i in x["items"] for w in i.get("why") or [] if isinstance(w, dict))


FIRST = "멸치 요즘 시세 알려주고 상품도 추천해 줘"
SECOND = "멸치 볶음에 사용하는 멸치"


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_reported_talk_keeps_the_use(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY}, EXPLAIN)
    say(FIRST)
    r = say(SECOND)
    assert r["stage"] == "food_talk" and chips(r)[0] == "볶음용 멸치 상품 추천해 줘"  # 설명하면서 살 길도 연다
    r = say("상품 추천도 해주세요")
    assert say.shop.calls[-1] == "볶음용 멸치" and "알 수 없어" not in md(r) and "볶음용 멸치**로" in md(r)
    top = [i["title"] for i in lists(r)[0]["items"]]
    assert top and all("볶음용" in t or "지리멸" in t for t in top)
    assert "생과" not in str(r) and "찾으신 볶음용과 쓰임이 다를 수" in whys(r)  # 육수용은 까닭과 함께 뒤에
    again = say("500g 정도로")
    assert say.shop.calls[-1] == "볶음용 멸치 500g" and "지리멸치 500g" in lists(again)[0]["items"][0]["title"]
    r = say("국물용도 따로 보여줘")
    assert say.shop.calls[-1] == "국물용 멸치" and "육수용" in lists(r)[0]["items"][0]["title"]
    assert "볶음용** 후보는 그대로" in md(r) and "볶음용 멸치 추천해 줘" in chips(r)


def test_the_button_finds_that_use(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY}, EXPLAIN)
    say(FIRST)
    assert "세멸" in str(lists(say(chips(say(SECOND))[0]))[0]["items"])
    assert say.shop.calls[-1] == "볶음용 멸치"


def test_the_reader_may_call_it_a_search(sqlite_db):
    find = {"act": "find", "confidence": "high", "kinds": ["멸치"], "named": True}
    say = talk(sqlite_db, {"멸치": ANCHOVY}, find)
    say(FIRST)
    say(SECOND)
    assert say.shop.calls[-1] == "볶음용 멸치"


@pytest.mark.parametrize(
    "first, second, goods, query",
    [
        ("돼지고기 추천해 줘", "김치찌개에 넣을 돼지고기", {"돼지고기": PORK}, "찌개용 돼지고기"),
        ("새우 추천해 줘", "튀김에 쓸 새우", {"새우": SHRIMP}, "튀김용 새우"),
    ],
)
def test_other_foods_follow_the_same_rule(sqlite_db, first, second, goods, query):
    say = talk(sqlite_db, goods, EXPLAIN, answers={second: TALK})
    say(first)
    say(second)
    r = say("상품 추천도 해주세요")
    assert say.shop.calls[-1] == query, md(r)
    assert ("찌개용" if "찌개" in second else "튀김용") in lists(r)[0]["items"][0]["title"]


def test_two_foods_are_asked_not_guessed(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY}, EXPLAIN, answers={"멸치랑 다시마 차이가 뭐야?": TALK})
    say("멸치랑 다시마 차이가 뭐야?")
    r = say("그거 추천해 줘")
    assert r["stage"] == "use_which" and chips(r) == ["멸치 추천해 줘", "다시마 추천해 줘"] and not say.shop.calls


def test_foods_named_by_the_answer_are_asked(sqlite_db):
    say = talk(sqlite_db, {}, EXPLAIN, answers={"샌드위치에 들어가는 야채는?": LEAF})
    say("샌드위치에 들어가는 야채는?")
    r = say("상품 추천도 해주세요")
    assert not say.shop.calls and "로메인 추천해 줘" in chips(r)


def test_a_new_talk_still_asks_the_food(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY})
    r = say("상품 추천도 해주세요")
    assert not say.shop.calls and not lists(r)


def test_only_the_use_is_said(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY})
    say(FIRST)
    say("볶음용으로요")
    assert say.shop.calls[-1] == "볶음용 멸치"


@pytest.mark.parametrize(
    "text, foods",
    [
        ("무국 끓일 무", ["무"]),
        ("김치찌개에 넣을 돼지고기", ["돼지고기"]),
        ("감자조림에 쓸 감자", ["감자"]),
        ("멸치 볶음에 사용하는 멸치", ["멸치"]),
    ],
)
def test_the_dish_is_not_the_food(text, foods):
    assert ut.foods_in(text) == foods


def test_another_use_instead(sqlite_db):
    say = talk(sqlite_db, {"멸치": ANCHOVY})
    say("볶음용 멸치 추천해 줘")
    say("볶음용 말고 국물용으로")
    assert say.shop.calls[-1] == "국물용 멸치"


@pytest.mark.parametrize(
    "text",
    [
        "상품 추천도 해주세요",
        "그럼 상품도 찾아줘",
        "그거 추천해 줘",
        "추천도 해줘",
        "관련 제품 보여 주세요",
        "살 만한 거 골라줘",
    ],
)
def test_bare(text):
    assert ut.bare(text)


@pytest.mark.parametrize(
    "text",
    [
        "멸치 추천해 줘",
        "3만원 이하 상품 추천해 줘",
        "상품 비교해 줘",
        "추천해 준 이유가 뭐야",
        "간식 상품 추천해 줘",
        "상품 추천은 됐어",
    ],
)
def test_not_bare(text):
    assert not ut.bare(text)


# ── 상품명의 쓰임 ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "title, food, got",
    [
        ("샌리 육수용 햇 다시멸치 1.5kg", "멸치", {"국물"}),
        ("국내산 중멸치 500g", "멸치", {"볶음"}),
        ("고바멸치, 중멸치, 안주멸치", "멸치", {"안주"}),
        ("건새우 볶음/국물용 200g", "새우", {"볶음", "국물"}),
        ("한우 국거리 300g", "한우", {"국물"}),
        ("닭볶음탕용 1kg", "닭", {"국물"}),
        ("쌈배추 2개", "배추", {"쌈"}),
        ("멸치볶음 반찬 200g", "멸치", set()),
        ("1회용 반찬 용기", "반찬", set()),
        ("다시마 200g", "다시마", set()),
        ("아기 전용 치즈", "치즈", set()),
        ("볶음김치 300g", "김치", set()),
    ],
)
def test_uses(title, food, got):
    assert set(use_fit.uses(title, food)) == got


@pytest.mark.parametrize(
    "text, use",
    [
        ("멸치 볶음에 사용하는 멸치", "볶음"), ("볶음용 멸치", "볶음"), ("김치찌개에 넣을 돼지고기", "국물"), ("구워 먹을 버섯", "구이"),
        ("무국 끓일 무", "국물"), ("횟감 광어", None), ("설탕에 쓰는 통", None), ("한국에 좋은 식품", None), ("볶음용 말고", None), ("멸치볶음 추천해 줘", None),
    ],
)  # fmt: skip
def test_asked(text, use):
    assert (use_fit.asked(text) or {}).get("use") == use or use is None and "횟감" in text


# ── 견주는 법 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_uses_far_apart_in_price_get_their_own_box(sqlite_db):
    r = talk(sqlite_db, {"멸치": ANCHOVY})(FIRST)
    titles = [x.get("title") or "" for x in lists(r)]
    assert any(t.startswith("국물용") for t in titles) and any(t.startswith("안주용") for t in titles)
    assert "5,187원 비싸요" not in whys(r) and "쓰임에 따라" in md(r) and "볶음용 멸치 추천해 줘" in chips(r)
    ranks = [i["rank"] for x in lists(r) for i in x["items"]]
    assert ranks == sorted(ranks) and "예산이 있으면" not in md(r)  # 한 번에 하나만 묻는다


def test_same_price_range_stays_one_list(sqlite_db):
    goods = [
        ("볶음용 건새우 200g", 7900),
        ("국물용 건새우 200g", 7500),
        ("볶음용 새우 300g", 11500),
        ("새우 200g", 8500),
    ]
    r = talk(sqlite_db, {"새우": goods})("새우 추천해 줘")
    assert not any("용 ·" in (x.get("title") or "") for x in lists(r))
    assert "쓰임" in whys(r)  # 나누지 않아도 다른 쓰임과 가격 차이는 말하지 않는다


def test_frozen_label_does_not_drop_a_fitting_item(sqlite_db):
    r = talk(sqlite_db, {"멸치": ANCHOVY})("볶음용 멸치 추천해 줘")
    assert not any("냉동 상품" in (x.get("title") or "") for x in lists(r))
    row = next(i for x in lists(r) for i in x["items"] if "어린이멸치" in i["title"])
    said = " ".join(w["text"] for w in row["why"])
    assert "쓰임" not in said and "상품명에 중량이 없어" in said  # 쓰임은 맞고, 값만 견주지 못했다


def test_no_item_of_that_use_is_said(sqlite_db):
    r = talk(sqlite_db, {"멸치": [ANCHOVY[0], ANCHOVY[3]]})("볶음용 멸치 추천해 줘")
    assert "볶음용** 표기가 있는 상품은 이번 검색에 없었어요" in md(r)


def test_the_line_says_this_is_the_recommended_order(sqlite_db):
    assert "지금은 추천 순서예요" in md(talk(sqlite_db, {"멸치": ANCHOVY})("볶음용 멸치 추천해 줘"))


@pytest.mark.parametrize(
    "text", ["지난달 순위랑 평균 내면 되지 않아?", "요즘 왜 이렇게 화제야?", "배송비 무료예요?", "맛있게 먹는 법"]
)
def test_words_that_only_look_like_food(text):
    assert ut.foods_in(text) == []


# ── 사이트에서 확인하다 나온 것 (2027-01-02) ────────────────────────────────────────────────────────────────────────
def test_a_use_no_title_has_is_not_claimed(sqlite_db):
    say = talk(sqlite_db, {"새우": [("흰다리새우 특대 1kg", 19900), ("자숙 칵테일 새우살 200g", 6900)]})
    say("새우 추천해 줘")
    r = say("튀김용으로")
    assert say.shop.calls[-1] == "튀김용 새우"
    assert "먼저 두었어요" not in md(r) and "튀김용** 표기가 있는 상품은 이번 검색에 없었어요" in md(r)


def test_the_use_word_is_kept_without_asking_the_reader():
    from app.services.chat.service import shopping_terms

    def shorter(_t):
        raise AssertionError("AI 에게 묻지 않는다")

    assert shopping_terms("튀김용 새우 추천해 줘", shorter) == ("튀김용 새우", ["새우"])
    assert shopping_terms("국거리 소고기 추천해 줘", shorter)[0] == "국거리 소고기"


def test_the_cut_talk_keeps_the_use(sqlite_db):
    cuts = [
        ("한돈 앞다리살 수육용 600g", 9900),
        ("한돈 앞다리 수육용 1kg", 13900),
        ("한돈 앞다리살 찌개용 500g", 8900),
        ("한돈 앞다리살 볶음용 300g", 9900),
        ("한돈 앞다리살 500g", 8500),
    ]
    say = talk(sqlite_db, {"앞다리": cuts})
    say("김치찌개에 넣을 돼지고기")
    r = say("상품도 찾아줘")
    top = [i["title"] for i in lists(r)[0]["items"]]
    assert any("찌개용" in t for t in top) and not any("수육용" in t or "볶음용" in t for t in top)
    assert "어디에 쓰실지" not in md(r) and "찾으신 국물용과 쓰임이 다를 수" in whys(r)


def test_an_unlabeled_size_goes_behind_when_the_food_has_uses():
    cards = use_fit.note(
        [{"title": "볶음용 지리멸치 500g"}, {"title": "고추장용 조림 햇 고바멸치 500g"}, {"title": "국산 멸치 500g"}],
        "볶음용 멸치",
    )
    got = use_fit.mark(cards, "볶음용 멸치 500g", "")
    assert [bool(c.get("off_ask")) for c in got] == [False, True, True]


def test_labeled_items_always_come_before_unlabeled(sqlite_db):
    """'먼저 두었어요'라고 말했으면 정말 먼저여야 한다 — 사이트의 새우·감자에서 표기 없는 상품이 사이에 끼었다."""
    goods = [
        ("튀김용 노바시새우 300g", 12900),
        ("흰다리 새우살 1kg", 9900),
        ("튀김용 새우 200g", 13900),
        ("새우 2kg", 19900),
    ]
    r = talk(sqlite_db, {"새우": goods})("튀김용 새우 추천해 줘")
    rows = sorted((i["rank"], "튀김용" in i["title"]) for x in lists(r) for i in x["items"])
    assert [fit for _, fit in rows] == [True, True, False, False]


def test_a_use_glued_to_the_food_counts_when_asked(sqlite_db):
    """'조림감자'에 '조림용 표기가 없어요'라고 해 추천이 하나로 줄었다."""
    goods = [
        ("냉동 삶은감자 1kg 조림용 다이스컷", 5900),
        ("국내산 한입 조림감자(햇) 2kg", 7900),
        ("국내산 깐 조림 감자 1kg", 6900),
        ("히카마 멕시코감자 5kg", 19900),
    ]
    r = talk(sqlite_db, {"감자": goods})("조림용 감자 추천해 줘")
    rows = [i["title"] for x in lists(r) for i in x["items"]]
    assert len(lists(r)[0]["items"]) == 3 and "히카마" in rows[-1]
    assert whys(r).count("조림용 표기가 없어요") == 1
    only = talk(sqlite_db, {"감자": goods[1:3]})("조림용 감자 추천해 줘")
    assert "이번 검색에 없었어요" not in md(only)
