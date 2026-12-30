"""'졸깃한 떡국 떡' → '추천해 주신 떡 중 찹쌀 비율이 가장 높은 것을 골라 주세요' (2026-12-30 사용자 대화)."""

from __future__ import annotations

import re

import pytest

from app.services.chat import among_shown as am
from app.services.chat import food_talk as ft
from app.services.chat import texture_fit as tf
from tests.services.chat.carbonara_world import service
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_food_talk_2026_12_29 import chips, md

SOUP = (
    "햇살담은 미 떡국 떡국떡 1kg",
    "풀무원 쌀 떡국떡 500g",
    "(송학식품) 떡국떡 3.75kg",
    "칠갑농산 우리쌀 떡국떡 2kg(국산 쌀 99%)",
)
GOODS = {"조랭이떡": ("칠갑농산 조랭이떡 1kg", "꿀떡 1kg"), "떡국": SOUP, "만두": ("왕만두 1kg", "김치만두 500g")}
FIND = {"act": "find", "confidence": "high", "kinds": ["떡국떡"], "named": True, "keep": ["쫄깃한"]}


def talk(db, *reads):
    s, _shop = service(db)
    calls, rows, sid = [], iter(reads), None

    def shopping(q, priority, session_id):
        calls.append(q)
        key = next((k for k in GOODS if k in q), None)
        titles = GOODS.get(key) or (f"{q} 200g", f"{q} 1kg")
        return {"items": [_cp(t, 3000 + i * 2000, abs(hash(t)) % 10**7) for i, t in enumerate(titles)], "summary": "ok"}

    s.shopping = shopping
    if reads:
        s.first_reader = lambda _t: next(rows)

    def say(text):
        nonlocal sid
        calls.clear()
        r = s.handle(sid, message=text)
        sid = r["session_id"]
        return r

    say.calls = calls
    return say


def items(r) -> list[list[str]]:
    return [[i["title"] for i in b["data"]["items"]] for b in r["blocks"] if b["type"] == "product_list"]


@pytest.mark.parametrize("reads", [(), (FIND,)])
def test_the_same_three_turns(sqlite_db, reads):
    say = talk(sqlite_db, *reads)
    r = say("졸깃한 떡국 떡")
    assert items(r)[0] == ["칠갑농산 조랭이떡 1kg"] and "도톰한 조랭이떡" in md(r) and "판매처에서 확인" in md(r)
    r = say("떡이 쫀득하려면 어떤 성분이 있어야 하나요? 찹쌀이 들어가나요?")
    assert r["stage"] == ft.STAGE and not say.calls and "아밀로펙틴" in md(r) and "멥쌀" in md(r)
    r = say("추천해 주신 떡 중 찹쌀 비율이 가장 높은 것을 골라 주세요")
    assert r["stage"] == am.STAGE and not say.calls and not items(r)
    assert "모르겠어요" in md(r) and "멥쌀" in md(r) and "조랭이떡 찾아줘" in chips(r)


@pytest.mark.parametrize(
    "ask,first",
    [
        ("추천해 주신 떡 중 제일 싼 거 골라 주세요", SOUP[0]),
        ("추천해준 떡 중에서 제일 큰 걸로 추천해줘", SOUP[2]),
        ("보여주신 상품 중 양이 가장 적은 것은요?", SOUP[1]),
        ("그중 제일 큰 거 골라줘", SOUP[2]),
        ("추천해 주신 떡 중 국산 쌀로 만든 건 어떤 거예요?", SOUP[3]),
        ("추천해 주신 떡 중 국산 쌀 함량이 가장 높은 거요", SOUP[3]),
    ],
)
def test_picks_from_what_was_shown(sqlite_db, ask, first):
    say = talk(sqlite_db)
    say("떡국 떡 추천해줘")
    r = say(ask)
    assert not say.calls and items(r)[0][0] == first


@pytest.mark.parametrize(
    "ask",
    [
        "그중 지방이 가장 적은 것을 골라 주세요",
        "추천해 주신 떡 중 단백질이 제일 많은 거 추천해 주세요",
        "그중 가장 쫄깃한 거 골라줘",
    ],
)
def test_does_not_pick_by_price_when_asked_something_else(sqlite_db, ask):
    say = talk(sqlite_db)
    say("떡국 떡 추천해줘")
    r = say(ask)
    assert r["stage"] == am.STAGE and not say.calls and not items(r)


def test_points_back_past_another_food(sqlite_db):
    say = talk(sqlite_db)
    say("떡국 떡 추천해줘")
    say("만두 추천해줘")
    assert items(say("추천해 주신 떡 중 제일 큰 거"))[0][0] == SOUP[2]


def test_weight_of_the_product_is_not_the_amount_inside():
    text, show, _ = am.answer(
        am.read("그중 찹쌀 비율이 가장 높은 거"), [{"title": "찹쌀떡 500g"}, {"title": "찹쌀떡 200g"}], "찹쌀떡"
    )
    assert "순위는 매기지 않았어요" in text and len(show) == 2


@pytest.mark.parametrize(
    "text",
    ["추천해 주신 메뉴 중 제일 쉬운 거", "떡 추천해 주세요", "추천해 주신 떡 맛있어 보여요", "추천해 주신 떡 중"],
)
def test_other_words_are_left_alone(text):
    state = {"mode": "shopping", "seen": [{"query": "떡국 떡", "cards": [{"title": "떡국떡"}]}]}
    assert am.point(text, state) == (state, text)


@pytest.mark.parametrize(
    "text",
    [
        "그중 가격이 제일 낮은 거",
        "그중 후기가 가장 많은 거",
        "그중 하나만 골라줘",
        "그중 매운맛이 제일 많은 거",
        "떡 중 제일 큰 거",
    ],
)
def test_read_leaves_other_ways(text):
    assert am.read(text) is None


# ── 식감 → 재료·종류 ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "ask,lead",
    [
        ("쫀득한 떡 추천해줘", "찹쌀떡"),
        ("부드러운 소고기 추천해줘", "안심"),
        ("포슬포슬한 고구마 추천해줘", "밤고구마"),
        ("말랑한 떡볶이 떡 추천해줘", "밀떡"),
        ("찰진 쌀 추천해줘", "백진주"),
    ],
)
def test_texture_goes_to_the_kind_that_has_it(sqlite_db, ask, lead):
    say = talk(sqlite_db)
    r = say(ask)
    assert all(lead in t for t in items(r)[0]) and lead in md(r)


@pytest.mark.parametrize(
    "text", ["바삭하지 않은 과자", "쫀득한 거 말고 과자", "두바이 쫀득쿠키", "안 바삭한 과자", "떡국 떡"]
)
def test_not_a_wish(text):
    assert tf.heard(text) is None


def test_seasoned_meat_is_not_the_tender_cut():
    got = tf.want("소고기", "부드러운 소고기 추천해줘")
    assert not tf.fits("국내산 안심 양념구이 200g", got) and tf.fits("국내산 냉장 소고기 안심 로스 구이용", got)
    assert tf.fits("찰시루떡 1kg", tf.want("떡", "쫀득한 떡"))


def test_already_that_kind():
    assert tf.want("조랭이떡", "쫄깃한 조랭이떡") is None and tf.want("소고기 안심", "부드러운 소고기 안심") is None


def test_title_words_for_foods_not_in_the_table():
    cards, hits = tf.mark([{"title": "감자칩 100g"}, {"title": "바삭 현미칩 100g"}], tf.want("과자", "바삭한 과자"))
    assert hits == 1 and cards[0]["off_ask"] and not cards[1].get("off_ask")
    same = [{"title": "감자칩 100g"}]
    assert tf.mark(same, tf.want("과자", "바삭한 과자")) == (same, 0)


def test_table_is_sound():
    t = tf.table()
    for r in t["rules"]:
        assert (
            r["feel"] in t["feels"]
            and r["src"]
            and r["why"].endswith("요.")
            and re.compile(r["food"])
            and re.compile(r["mark"])
        )
        assert re.search(r["mark"], r["find"]) or r["name"] in r["find"], r["name"]
