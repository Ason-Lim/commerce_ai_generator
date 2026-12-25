"""'간식 추천해줘'에 여러 종류를 함께 찾고, 뺀 식품과 예산을 지킨다 (chat/snack_wide.py)."""

import re

import pytest

from app.services.chat import shop_ask
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

SHELF = (
    ("견과", [_cp("하루견과 100g 10봉", 12900, 1), _cp("구운 아몬드 200g", 5900, 2)]),
    ("떡", [_cp("밀떡볶이 떡 1kg", 3900, 11), _cp("흑임자 인절미 떡 500g", 8900, 12), _cp("강아지 간식 떡 100g", 3000, 13)]),
    ("약과", [_cp("미니약과 1kg", 9900, 21), _cp("견과 약과 선물 500g", 7900, 22)]),
    ("말린", [_cp("말린 망고 100g", 4900, 31)]),
    ("과자|간식", [_cp("쌀과자 300g", 4900, 41), _cp("아몬드 쿠키 200g", 7000, 42), _cp("버터쿠키 틴 1kg", 24900, 43), _cp("새우맛 과자 90g", 1500, 44)]),
)


@pytest.fixture(params=[False, True], ids=["규칙만", "첫문장읽기"])
def w(request, sqlite_db):
    w = World(sqlite_db)

    def shop(query, priority, session_id):
        w.shop.calls.append(query)
        items = next((x for rx, x in SHELF if re.search(rx, query)), [])
        return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}

    def read(text):
        raise StopIteration  # AI 가 답하지 않아도 규칙만으로 되어야 한다

    w.s.shopping = shop
    w.s.first_reader = read if request.param else None
    return w


def _say(w, *says):
    for s in says:
        w.shop.calls.clear()
        r = w.ask(s)
    return r, [x["title"] for x in r["items"]], [int(x["price"]) for x in r["items"]]


def test_snack_is_looked_up_by_kind(w):
    _, titles, _ = _say(w, "간식 추천해줘")
    assert w.shop.calls == ["과자", "견과류", "떡 간식"]
    assert {"쌀과자 300g", "하루견과 100g 10봉", "흑임자 인절미 떡 500g"} <= set(titles)
    assert not [t for t in titles if "떡볶이" in t or "강아지" in t]


@pytest.mark.parametrize(
    "says",
    [
        ("만원 이하 간식 추천해줘",),
        ("만원 이하로 간식 사고 싶어",),
        ("간식 예산 만원으로 추천해줘",),
        ("예산은 만원이야", "간식 추천해줘"),
        ("간식 추천해줘", "만원으로 줄여줘"),
        ("간식 5만원 이하 추천해줘", "만원으로 줄여줘"),
        ("간식 5만원 이하 추천해줘", "만원으로 줄여줘", "다른 종류는 없어?"),
        ("간식 5만원 이하 추천해줘", "만원으로 줄여줘", "과자로 할래"),
        ("간식 5만원 이하 추천해줘", "만원으로 줄여줘", "다른 종류는 없어?", "과자 추천해 줘"),
    ],
)
def test_budget_is_kept(w, says):
    _, titles, prices = _say(w, *says)
    assert titles and max(prices) <= 10000


@pytest.mark.parametrize(
    ("no", "query", "word"),
    [("견과류는 빼줘", "견과류", "견과|아몬드"), ("과자는 빼줘", "과자", "과자|쿠키"), ("떡은 별로야", "떡 간식", "떡")],
)
def test_left_out_kind_stays_out(w, no, query, word):
    _, titles, _ = _say(w, no, "간식 추천해줘")
    assert titles and query not in w.shop.calls and not [t for t in titles if re.search(word, t)]
    _, titles, prices = _say(w, "만원 이하로")
    assert titles and max(prices) <= 10000 and not [t for t in titles if re.search(word, t)]


def test_other_kinds_are_new_ones(w):
    _, titles, _ = _say(w, "간식 추천해줘", "다른 종류는 없어?")
    assert w.shop.calls == ["약과", "말린 과일"] and "말린 망고 100g" in titles


def test_budget_of_another_food_is_not_used(w):
    _, _, prices = _say(w, "한우 2만원 이하 추천해줘", "간식 추천해줘")
    assert max(prices) == 24900


def test_nothing_in_budget_says_so(w):
    r, titles, _ = _say(w, "간식 천원 이하 추천해줘")
    assert not titles and "찾지 못했어요" in r["text"]


def test_gluten_left_out_keeps_its_own_way(w):
    r, titles, _ = _say(w, "글루텐 빼줘", "간식 추천해줘")
    assert not titles and "글루텐" in r["text"]


@pytest.mark.parametrize("say", ["강아지 간식 추천해줘", "아이 간식 추천해줘", "간식 만드는 법 알려줘", "요즘 유행하는 간식 추천해줘"])
def test_other_snack_talk_is_untouched(say):
    assert (shop_ask.broad(say) or {}).get("group") != "넓은간식"


@pytest.mark.parametrize("says", [("새우는 빼줘", "간식 추천해줘"), ("새우 없는 간식 추천해줘",), ("간식 추천해줘", "새우는 빼줘")])
def test_left_out_food_stays_out(w, says):
    _, titles, _ = _say(w, *says)
    assert titles and not [t for t in titles if "새우" in t]
    _, titles, prices = _say(w, "만원 이하로")
    assert titles and max(prices) <= 10000 and not [t for t in titles if "새우" in t]


def test_budget_can_be_dropped(w):
    _, _, prices = _say(w, "만원 이하 간식 추천해줘", "예산 상관없어")
    assert max(prices) == 24900
    assert "budget" not in w.s._load(w.sid)[0]["buy_conds"]


def test_one_more_look_when_the_kind_has_nothing_in_budget(w):
    """1만원 이하 견과가 없다고 했지만 '아몬드'로 찾으면 있었다. 있는 종류는 다시 찾지 않는다."""
    found = {
        "견과류": [_cp("하루견과 100g 30봉", 31900, 1)],
        "아몬드": [_cp("구운 아몬드 250g", 7900, 2), _cp("아몬드 1kg", 17900, 3)],
        "과자": [_cp("고래밥 초코송이 미니믹스", 8770, 4), _cp("쿠키 믹스 500g", 3000, 5)],
        "떡 간식": [],
    }

    def shop(query, priority, session_id):
        w.shop.calls.append(query)
        return {"items": [dict(i) for i in found.get(query, [])], "recommendation_path": "canonical_provider"}

    w.s.shopping = shop
    _, titles, _ = _say(w, "만원 이하 간식 추천해줘")
    assert titles == ["고래밥 초코송이 미니믹스", "구운 아몬드 250g"]
    assert w.shop.calls == ["과자", "견과류", "아몬드", "떡 간식"]


def _shelf(w, found):
    def shop(query, priority, session_id):
        w.shop.calls.append(query)
        return {"items": [dict(i) for i in found.get(query, [])], "recommendation_path": "canonical_provider"}

    w.s.shopping = shop


REAL = {
    "과자": [_cp("해태 홈런볼 초코", 5200, 1), _cp("10종 스낵 과자세트", 13800, 2), _cp("탕비실 과자 세트", 19900, 3)],
    "쌀과자": [_cp("쌀과자 200g", 3900, 4), _cp("해태 홈런볼 초코", 5200, 1)],
    "견과류": [_cp("하루견과 100g 30봉", 31900, 5)],
    "아몬드": [_cp("구운 아몬드 250g", 7900, 6)],
    "떡 간식": [_cp("카스테라 인절미", 9900, 7)],
}


@pytest.mark.parametrize("pick", ["과자로 할래", "과자 추천해 줘"])
def test_picked_kind_keeps_what_was_shown_in_budget(w, pick):
    """'만원으로 줄여줘'에 보인 홈런볼이 '과자로 할래'에서 사라지고 1만원 넘는 과자만 나왔다."""
    _shelf(w, REAL)
    r, titles, prices = _say(w, "간식 추천해줘", "만원으로 줄여줘", pick)
    assert titles == ["해태 홈런볼 초코", "쌀과자 200g"] and "종류가 많아서" not in r["text"]
    _, titles, _ = _say(w, "5천원 이하로")  # 고른 종류는 그대로
    assert titles == ["쌀과자 200g"]
    _, titles, prices = _say(w, "다른 종류는 없어?")
    assert not [t for t in titles if "과자" in t or "홈런볼" in t] and all(p <= 5000 for p in prices)


def test_picked_nuts_keep_the_second_look(w):
    _shelf(w, REAL)
    _, titles, _ = _say(w, "만원 이하 간식 추천해줘", "견과로 할래")
    assert titles == ["구운 아몬드 250g"]


def test_snack_names_without_the_word(w):
    _shelf(w, REAL)
    _, titles, _ = _say(w, "만원 이하 과자 추천해줘")
    assert titles[0] == "해태 홈런볼 초코"
    _, titles, _ = _say(w, "과자는 빼줘", "간식 추천해줘")
    assert not [t for t in titles if "홈런볼" in t]


@pytest.mark.parametrize(("no", "pick", "shown"), [("과자는 빼줘", "견과로 할래", "구운 아몬드 250g"), ("견과류는 빼줘", "떡으로 할래", "카스테라 인절미")])
def test_left_out_first_then_budget_then_pick(w, no, pick, shown):
    """'과자는 빼줘' 뒤 '만원 이하 간식 추천해줘'·'견과로 할래'에 1만원 넘는 견과만 나왔다."""
    _shelf(w, REAL)
    _, titles, prices = _say(w, no, "만원 이하 간식 추천해줘")
    assert shown in titles and max(prices) <= 10000
    _, titles, _ = _say(w, pick)
    assert titles == [shown]


def test_other_kinds_start_with_unseen_ones(w):
    _say(w, "간식 추천해줘", "만원으로 줄여줘", "과자로 할래", "다른 종류는 없어?")
    assert w.shop.calls[:2] == ["약과", "말린 과일"]


YAKGWA = {**REAL, "약과": [_cp("미니약과 1kg", 7900, 8)], "말린 과일": [_cp("말린 망고 100g", 4900, 9)]}


@pytest.mark.parametrize("says", [("과자는 빼줘", "간식 추천해줘"), ("간식 추천해줘", "과자는 빼줘"), ("간식 추천해줘", "만원으로 줄여줘", "과자는 빼줘")])
def test_no_snacks_means_no_yakgwa_either(w, says):
    """'과자는 빼줘'면 약과도, 이름에 '과자'가 없는 홈런볼도 뺀다."""
    _shelf(w, YAKGWA)
    r, titles, prices = _say(w, *says)
    assert "말린 망고 100g" in titles and not [t for t in titles if re.search("과자|홈런볼|약과", t)]
    assert "과자·약과 종류는 빼고" in r["text"]
    if "만원으로 줄여줘" in says:
        assert max(prices) <= 10000


@pytest.mark.parametrize("back", ["약과는 괜찮아", "과자는 괜찮아"])
def test_yakgwa_can_come_back(w, back):
    _shelf(w, YAKGWA)
    _say(w, "과자는 빼줘", back, "간식 추천해줘")
    _say(w, "다른 종류는 없어?") if back.startswith("과자") else None
    assert "약과" in w.shop.calls


def test_asking_for_yakgwa_by_name_still_works(w):
    _shelf(w, YAKGWA)
    _, titles, _ = _say(w, "과자는 빼줘", "약과 추천해줘")
    assert titles == ["미니약과 1kg"]


@pytest.mark.parametrize("say", ["약과는 괜찮아", "약과는 다시 넣어 줘", "약과도 괜찮아요"])
def test_putting_yakgwa_back_shows_it_right_away(w, say):
    """'약과는 괜찮아'를 '약과 괜찮아'라는 상품 이름으로 찾아 못 찾았다고 했다."""
    _shelf(w, YAKGWA)
    r, titles, _ = _say(w, "과자는 빼줘", "간식 추천해줘", say)
    assert titles[0] == "미니약과 1kg" and "**약과**도 다시 넣어" in r["text"]
    assert not [t for t in titles if re.search("과자|홈런볼", t)]
    _, titles, prices = _say(w, "만원 이하로")
    assert titles[0] == "미니약과 1kg" and max(prices) <= 10000  # 보던 차례 그대로


def test_left_out_notice_is_said_once(w):
    _shelf(w, YAKGWA)
    r, _, _ = _say(w, "과자는 빼줘", "간식 추천해줘", "약과는 괜찮아", "만원 이하로")
    assert r["text"].count("종류는 빼고 찾았어요") == 1


def test_putting_snacks_back_keeps_the_budget(w):
    _shelf(w, YAKGWA)
    _, titles, prices = _say(w, "간식 추천해줘", "만원으로 줄여줘", "과자는 빼줘", "과자는 다시 넣어 줘")
    assert titles[:2] == ["해태 홈런볼 초코", "미니약과 1kg"] and max(prices) <= 10000
    _, titles, _ = _say(w, "다른 종류는 없어?")
    assert "말린 망고 100g" in titles and "카스테라 인절미" in titles
    assert "미니약과 1kg" not in titles  # 방금 보여 준 종류는 또 보이지 않는다


def test_ok_about_something_else_is_not_a_kind(w):
    r, _, _ = _say(w, "간식 추천해줘", "가격은 괜찮아")
    assert not w.shop.calls and "다시 넣어" not in r["text"]
