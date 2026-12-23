"""보던 목록에서 조건을 더해도 말한 예산을 지키고, 바라는 맛을 상품 이름으로 찾지 않는다 (2026-12-23 맥 서버 확인에서 나온 두 문제)."""

import pytest

from app.services.chat import want_food
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

MIXED = [
    ("닭가슴살 단백질 간식 100g 10개", 12900),
    ("고단백 간식 프로틴바 40g 12개", 9900),
    ("견과 단백질 간식 300g", 8900),
    ("단백질 간식 쿠키 200g", 15900),
]
OVER = [
    ("닭가슴살 단백질 간식 100g 10개", 12900),
    ("고단백 간식 프로틴바 40g 12개", 11590),
    ("견과 단백질 간식 300g", 13300),
]


@pytest.fixture
def talk(sqlite_db):
    def start(shelf):
        w, sid, searched = World(sqlite_db), [None], []

        def shopping(q, priority=None, session_id=None):
            searched.append(q)
            items = [_cp(title, price, n) for n, (title, price) in enumerate(shelf, 1)]
            return {"items": items, "recommendation_path": "canonical_provider"}

        w.s.shopping = shopping

        def say(text):
            searched.clear()
            r = w.s.handle(sid[0], message=text)
            sid[0] = r["session_id"]
            data = [b["data"] for b in r["blocks"]]
            lists = [d for b, d in zip(r["blocks"], data) if b["type"] == "product_list"]
            return {
                "stage": r["stage"],
                "text": "\n".join(d.get("md") or "" for d in data),
                "prices": [i["price"] for d in lists for i in d["items"]],
                "titles": [d.get("title") or "" for d in lists],
                "searched": list(searched),
            }

        return say

    return start


def test_budget_is_kept_when_something_is_taken_out(talk):
    say = talk(MIXED)
    say("단백질 간식 찾아줘")
    say("만 원 안쪽으로")
    r = say("견과류는 빼줘")
    assert r["prices"] == [9900] and "예산 1만원 이하 · '견과류' 빼고" in r["text"]
    r = say("가격 낮은 순으로")
    assert r["prices"] == [9900] and "예산 1만원 이하" in r["text"]


def test_nothing_in_budget_is_said_first(talk):
    say = talk(OVER)
    say("단백질 간식 찾아줘")
    assert say("만 원 안쪽으로")["stage"] == "shopping_budget_none"
    r = say("견과류는 빼줘")
    assert "모두 맞는 상품이 없어요" in r["text"] and "추천은 아니에요" in r["text"]
    assert r["prices"] == [11590, 12900] and "참고용" in r["titles"][0]


def test_budget_goes_on_to_a_new_size(talk):
    say = talk(MIXED)
    for text in ("단백질 간식 찾아줘", "견과류는 빼줘", "만 원 안쪽으로"):
        say(text)
    r = say("2kg로")
    assert "앞서 고른 조건 **예산 1만원 이하 · '견과류' 빼고**" in r["text"] and r["prices"][-1:] == [9900]


def test_without_a_budget_nothing_changes(talk):
    say = talk(MIXED)
    say("단백질 간식 찾아줘")
    r = say("견과류는 빼줘")
    assert sorted(r["prices"]) == [9900, 12900, 15900] and "예산" not in r["text"]


def test_first_list_comes_back_without_the_later_budget(talk):
    say = talk(OVER)
    for text in ("단백질 간식 찾아줘", "만 원 안쪽으로", "처음 조건으로"):
        say(text)
    r = say("견과류는 빼줘")
    assert sorted(r["prices"]) == [11590, 12900] and "예산" not in r["text"]


def test_budget_can_be_let_go(talk):
    say = talk(MIXED)
    for text in ("단백질 간식 찾아줘", "만 원 안쪽으로", "예산 상관없어"):
        say(text)
    assert sorted(say("견과류는 빼줘")["prices"]) == [9900, 12900, 15900]


@pytest.mark.parametrize("text", ["밍밍한 건 말고 고소했으면", "고소했으면 좋겠어", "바삭했으면"])
def test_a_wished_taste_is_not_searched(talk, text):
    r = talk(MIXED)(text)
    assert r["stage"] == "want_ask" and not r["searched"] and "어떤 식품을 찾으세요" in r["text"]


def test_wished_taste_goes_with_the_food_said_next(talk):
    say = talk(MIXED)
    say("밍밍한 건 말고 고소했으면")
    say("만 원 안쪽으로")
    r = say("단백질 간식으로 찾아줘")
    assert r["searched"][0] == "고소한 단백질 간식" and "고소 · 예산 1만원 이하" in r["text"]


@pytest.mark.parametrize("text", ["고소한 과자 찾아줘", "과자가 고소했으면", "고소했으면 얼마야?", "고소한 걸로"])
def test_not_a_bare_wish(text):
    assert not want_food.wish(text)
