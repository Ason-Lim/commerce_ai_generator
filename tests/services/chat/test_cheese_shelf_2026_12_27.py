"""'치즈 추천'은 종류를 나눠 보여 주고, 요리를 말한 뒤에는 그 요리에 맞춘다 (2026-12-27 사용자 치즈 대화 PDF)."""

import re

import pytest

from app.services.chat import cheese_shelf as cs, cheese_talk as ct, shop_ask
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

SHELF = (
    ("모짜렐라", [_cp("동원 모짜렐라 피자치즈 2.5kg", 23550, 1), _cp("모짜렐라 치즈스틱 500g", 6900, 2), _cp("서울우유 모짜렐라 치즈 300g", 7900, 3)]),
    ("체다", [_cp("데일리 체다치즈 슬라이스 200g", 2580, 11), _cp("체다치즈 팝콘 100g", 1900, 12)]),
    ("브리", [_cp("쁘띠 브리 치즈 125g", 6900, 21), _cp("브리또 5개입", 9900, 22)]),
    ("페코리노", [_cp("페코리노 로마노 치즈 200g", 15900, 31), _cp("페코리노 로마노 크림 파스타 소스", 4900, 32)]),
    ("파르미지아노", [_cp("파르미지아노 레지아노 24개월 200g", 13900, 41), _cp("파마산 치즈가루 85g", 3900, 42)]),
    ("그라나", [_cp("그라나 파다노 치즈 200g", 9900, 51)]),
    ("치즈", [_cp("곰곰 데일리 체다치즈 슬라이스", 2580, 61)]),
)  # fmt: skip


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
    return r, [x["title"] for x in r["items"]]


PASTA = ["페코리노 로마노", "파르미지아노 레지아노", "그라나 파다노"]
KINDS = ["모짜렐라 치즈", "체다 치즈", "브리 치즈"]


@pytest.mark.parametrize("say", ["치즈 추천", "치즈를 추천해 주세요", "치즈 추천해줘", "치즈 찾아줘"])
def test_plain_ask_shows_kinds_with_what_they_are_for(w, say):
    r, titles = _say(w, say)
    assert w.shop.calls == KINDS
    assert "피자" in r["text"] and "샌드위치" in r["text"] and "어디에 쓰실지" in r["text"]
    assert titles.index("서울우유 모짜렐라 치즈 300g") < titles.index("동원 모짜렐라 피자치즈 2.5kg")
    assert not [t for t in titles if re.search("스틱|팝콘|브리또", t)]


def test_the_talk_in_the_pdf(w):
    _say(w, "치즈 추천")
    r, _ = _say(w, "카르보나라에 넣는 치즈")
    assert r["stage"] == ct.STAGE and w.shop.calls == []
    assert all(n in r["text"] for n in PASTA) and "잘 녹" not in r["text"]
    r, titles = _say(w, "치즈를 추천해 주세요")
    assert w.shop.calls == PASTA and "앞에서 말씀하신 **까르보나라에 넣을 치즈**" in r["text"]
    assert titles == ["페코리노 로마노 치즈 200g", "파르미지아노 레지아노 24개월 200g", "그라나 파다노 치즈 200g"]


@pytest.mark.parametrize(
    "says",
    [
        ("카르보나라에 넣는 치즈", "추천해 주세요"),
        ("카르보나라에 넣는 치즈", "어떻게 보관해?", "치즈 추천해줘"),
        ("카르보나라에 넣을 치즈 추천해줘",),
        ("까르보나라용 치즈 찾아줘",),
        ("치즈 추천", "카르보나라에 넣을 거야"),
        ("카르보나라에 넣을 치즈 추천해줘", "치즈 추천해줘"),
    ],
)
def test_the_dish_is_kept(w, says):
    _say(w, *says)
    assert w.shop.calls == PASTA


@pytest.mark.parametrize("say", ["치즈 종류별로 추천해 줘", "다른 치즈 추천해줘", "다른 치즈는 없어?"])
def test_all_kinds_again_after_a_dish(w, say):
    r, _ = _say(w, "카르보나라에 넣는 치즈", "치즈 추천해줘", say)
    assert w.shop.calls == KINDS and "앞에서 말씀하신" not in r["text"]


@pytest.mark.parametrize(
    "says",
    [
        ("만원 이하 치즈 추천해줘",),
        ("치즈 추천해줘", "만원 이하로 줄여줘"),
        ("카르보나라에 넣는 치즈", "만원 이하 치즈 추천해줘"),
        ("카르보나라에 넣는 치즈", "치즈 추천해줘", "만원 이하로 줄여줘"),
    ],
)
def test_budget_is_kept(w, says):
    r, titles = _say(w, *says)
    assert titles and max(int(x["price"]) for x in r["items"]) <= 10000
    assert ("그라나 파다노 치즈 200g" in titles) == ("카르" in says[0])


def test_refused_cheese_is_not_searched(w):
    _say(w, "체다는 빼줘", "치즈 추천해줘")
    assert "체다 치즈" not in w.shop.calls


@pytest.mark.parametrize(
    "say",
    [
        "모짜렐라 치즈 추천해줘", "피자치즈 추천해 줘", "파티에 쓸 치즈 찾아줘", "치즈케이크 추천해줘", "치즈볼 추천", "프랑스 치즈 추천해줘",
        "아기 치즈 추천해줘", "치즈 빼고 추천해줘", "치즈 선물세트 추천해줘", "대용량 치즈 추천해줘", "치즈 라면 추천해줘", "피자 추천해줘", "해외 직구 치즈 추천",
    ],
)  # fmt: skip
def test_other_asks_keep_their_own_way(say):
    assert cs.plan(say) is None


def test_every_dish_and_want_can_be_asked_again():
    for d in [*ct.facts()["dishes"], *ct.facts()["wants"]]:
        got = shop_ask.broad(cs.ask_of(d["name"]))
        assert got and got["cheese_for"] == d["name"], d["name"]
        assert [r["name"] for r in [*got["rows"], *got["more"]]] == [p[0] for p in d["picks"]]
        for r in got["rows"]:
            assert cs.keep([{"title": f"{r['query']} 200g"}], r), r["query"]


@pytest.mark.parametrize(
    "say", ["파스타에 들어가는 치즈 양", "샌드위치에 넣는 치즈가 안 녹아", "피자에 올릴 치즈 찾아줘"]
)
def test_a_dish_with_another_question_is_not_the_which_answer(say):
    assert (ct.read(say) or {}).get("kind") != "dish"
