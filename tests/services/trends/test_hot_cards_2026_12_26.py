"""'지금 뜨는 식품' 카드: 이름·갈래·지난 행사·순서 (2026-12-26 사용자: '상추4kg'에 바나나, '황가오리회'에 브로콜리 사진)."""

from __future__ import annotations

import pytest

from app.services.trends import hot_names as H
from app.services.trends import name_kind
from app.services.trends import surge as S
from tests.services.chat.test_hot_names_2026_12_24 import item

# 2026-12-25 기준 화면에 있던 검색어 그대로
ROWS = [("소문난할아버지김", 12.6), ("한효주김", 7.9), ("상추4kg", 4.8), ("할아버지김", 10.4), ("황가오리회", 8.7),
        ("오설록해리포터", 6.2), ("인삼다당체", 3.1), ("케이크", 2.7), ("산양삼", 2.0), ("지리델피아", 23.3), ("한라참치액", 10.8),
        ("닥터가", 9.3), ("웨이파", 6.2), ("서울우유생크림", 6.0), ("박향희김", 5.1), ("홍화씨오일", 4.6), ("생크림", 4.1), ("비상식량", 3.3)]  # fmt: skip


def report(rows=ROWS, posts=30, day="2026-12-26"):
    items = [item(*r) for r in rows]
    for it in items:
        it["blog"] = {"posts": 0 if it["keyword"] == "닥터가" else posts}
    return {"data_until": "2026-12-25", "generated_at": f"{day}T10:30:00+09:00", "items": items}


def cards(**kw):
    return {it["keyword"]: it for it in S.public_view(report(**kw))["items"]}


def test_foods_come_first_and_from_the_biggest_rise():
    items = S.public_view(report())["items"]
    foods = [it for it in items if it["section"] == "food"]
    assert items[: len(foods)] == foods
    assert [it["times"] for it in foods] == sorted((it["times"] for it in foods), reverse=True)
    assert {it["keyword"] for it in items[len(foods) :]} == {"지리델피아", "인삼다당체", "닥터가", "비상식량", "케이크"}


def test_what_each_name_is():
    got = {k: it["kind"] for k, it in cards().items() if it["kind"]}
    assert got == {"지리델피아": "판매자", "인삼다당체": "건강 성분", "닥터가": "확인 중", "비상식량": "묶음", "웨이파": "조미료", "한라참치액": "조미료"}  # fmt: skip
    assert cards()["닥터가"]["what"] is None and cards()["닥터가"]["more"] is None  # 뜻을 짐작하지 않는다


def test_names_with_a_food_word_are_not_unknown():
    for name in ("구운대구슬라이스", "황새치뱃살", "밀치회", "순수한백진미채"):
        assert H.kind(name, {"posts": 0}) is None, name
    assert H.kind("금성대박유통", {"posts": 0}) == "확인 중"
    assert H.kind("금성대박유통", {"posts": 5}) is None and H.kind("금성대박유통") is None  # 자료가 없으면 단정하지 않는다


def test_shop_name_in_front_of_a_food_is_the_food():
    seller = {"kind": "판매자", "food": None}        # 2026-12-27 아침 리포트에 실제로 온 답
    assert H.kind("다정이네천연벌꿀", {"posts": 2}, seller) is None
    assert H.labels("다정이네천연벌꿀", [], blog={"posts": 2}, read=seller)["section"] == "food"
    assert H.kind("금성대박유통", {"posts": 5}, seller) == "판매자"
    assert H.kind("킹콩농수산스토어", {"posts": 0}) == "판매자"


def test_weight_is_split_from_the_name_but_kept_in_the_search():
    it = cards()["상추4kg"]
    assert (it["display"], it["size"], it["ask"]) == ("상추", "4kg", "상추4kg 추천해줘") and it["what"]
    assert H.display("상추4kg") == "상추 4kg"
    assert H.size("39갈비") is None and H.size("10kg") is None


def test_brand_joins_the_general_name():
    got = cards()
    assert "서울우유생크림" not in got and got["생크림"]["aliases"] == ["서울우유 생크림"] and got["생크림"]["times"] == 4.1
    two = S.public_view(report(rows=[("절임배추20kg", 5.0), ("절임배추10kg", 3.0)]))["items"]
    assert len(two) == 1 and two[0]["aliases"] == ["절임배추 10kg"]


@pytest.mark.parametrize(("day", "event", "section"), [
    ("2026-12-23", "크리스마스이브 12/24", "food"),
    ("2026-12-25", "크리스마스 12/25", "food"),
    ("2026-12-26", "크리스마스 12/25 지남", "aside"),
])  # fmt: skip
def test_past_events_say_so_and_step_back(day, event, section):
    it = cards(day=day)["케이크"]
    assert (it["event"], it["section"]) == (event, section)


def blog(*titles):
    return {"posts": len(titles), "latest": [{"title": t} for t in titles]}


def test_ai_reading_needs_titles_that_say_it():
    ask = lambda out: lambda _text: out  # noqa: E731
    seen = blog("하모니과메기 후기", "포항 하모니과메기 주문", "오늘의 일기")
    assert name_kind.read("하모니과메기", seen, ask({"kind": "식품", "food": "과메기"})) == {"kind": "식품", "food": "과메기"}
    assert name_kind.read("하모니과메기", seen, ask({"kind": "식품", "food": "청어"}))["food"] is None  # 제목에 없는 말
    assert name_kind.read("하모니과메기", seen, ask({"kind": "약", "food": None})) is None
    assert name_kind.read("닥터가", blog("오늘의 일기"), ask({"kind": "식품", "food": None})) is None  # 이름이 든 제목이 없다

    alone = name_kind.read("구운대구슬라이스", blog(), ask({"kind": "식품", "food": "대구"}))
    assert alone == {"kind": "식품", "food": "대구"}  # 제목이 없어도 검색어 안에 있는 말

    def broken(_text):
        raise RuntimeError

    assert name_kind.read("하모니과메기", seen, broken) is None


def test_table_wins_over_ai_and_ai_sets_the_place():
    asked = []
    rows = [dict(item("지리델피아"), blog=blog("지리델피아 감", "지리델피아 쌀")), dict(item("피터씨마켓"), blog=blog("피터씨마켓 후기", "피터씨마켓 주문"))]  # fmt: skip
    name_kind.fill(rows, lambda t: asked.append(t) or {"kind": "판매자", "food": None})
    assert len(asked) == 1 and rows[0]["name_kind"] is None
    view = S.public_view(dict(report(rows=[]), items=rows))["items"]
    assert [(it["kind"], it["section"]) for it in view] == [("판매자", "aside")] * 2


def test_customers_do_not_get_the_raw_reading():
    it = S.customer_item(cards()["상추4kg"])
    assert it["size"] == "4kg" and "name_kind" not in it and "clues" not in it
