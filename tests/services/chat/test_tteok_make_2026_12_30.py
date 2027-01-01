"""조랭이떡 만드는 법·덜 굳게 하는 법·고르는 법·주정과 신고한 원재료 (2026-12-30 사용자 'db에 넣고 대화에 활용해 주세요')."""

from __future__ import annotations

import pytest

from app.services import food_report as fr
from app.services.chat import food_talk as ft
from app.services.chat import noodle_talk as nt
from app.services.chat import rice_cake_talk as rc
from app.services.commerce import ingredients, raw_facts
from tests.services.chat.test_dialog_fix4_2026_12_30 import w  # noqa: F401
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_food_talk_2026_12_29 import md
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("rice_cake")
LIVE = "떡국 떡 종류"


@pytest.fixture
def filed(monkeypatch):
    rows = [
        ("가나떡집", "조랭이떡", "쌀, 정제소금", "20240101"),
        ("다라식품", "조랭이떡", "쌀, 정제소금, 주정", "20240101"),
    ]
    table = {str(i): dict(report=str(i), maker=m, name=n, raw=r, permit=d) for i, (m, n, r, d) in enumerate(rows)}
    monkeypatch.setattr(ingredients, "table", lambda: table)
    raw_facts._index.cache_clear()
    yield
    raw_facts._index.cache_clear()


def how(name):
    return {"kind": "how", "topic": name}


@pytest.mark.parametrize("say, want", [
    ("조랭이떡은 어떻게 만들어?", "만들기"),
    ("조랭이떡 레시피", "만들기"),
    ("가래떡 만드는 법", "만들기"),
    ("조랭이떡 집에서 만들 때 트레할로스 얼마나 넣어?", "덜 굳게 만들기"),
    ("굳지 않는 떡 만드는 법", "덜 굳게 만들기"),
    ("떡에 물엿 넣으면 안 굳어?", "덜 굳게 만들기"),
    ("굳지 않는 떡은 왜 안 굳어?", "굳지 않는 떡"),
    ("떡이 왜 굳어?", "굳지 않는 떡"),
    ("조랭이떡 고를 때 뭘 봐야 해?", "고르기"),
    ("떡국 떡 살 때 뭐 확인해야 해?", "고르기"),
    ("조랭이떡 공장에서 어떻게 만들어?", "공장에서 만드는 순서"),
    ("떡에 들어가는 주정이 뭐야?", "주정"),
    ("굳은 가래떡 말랑하게 하는 법", "불리기와 해동"),
])  # fmt: skip
def test_read(say, want):
    assert rc.read(say) == how(want)


@pytest.mark.parametrize("say, want", [
    ("집에서 안 굳게 만들려면 어떻게 해?", "덜 굳게 만들기"),
    ("트레할로스는 얼마나 넣어?", "덜 굳게 만들기"),
    ("주정이 뭐야?", "주정"),
    ("왜 안 굳어?", "굳지 않는 떡"),
])  # fmt: skip
def test_read_only_after_rice_cake(say, want):
    assert rc.read(say, LIVE) == how(want) and rc.read(say) is None


@pytest.mark.parametrize("say", [
    "조랭이떡국 만드는 법", "조랭이떡으로 만들 수 있는 요리", "떡볶이에 물엿 얼마나 넣어?", "쌀떡으로 떡볶이 만드는 법", "가래떡 구이 만드는 법",
    "가래떡 조청에 찍어 먹는 법", "찹쌀떡 만드는 법", "송편 만드는 법", "떡갈비 만드는 법", "굳지 않는 떡 찾아줘", "주정 들어간 떡 먹어도 돼?",
    "가래떡 만들기 키트", "조랭이떡 만들어 먹는 요리 알려줘", "떡국 떡으로 만드는 간식", "조랭이떡 만드는 법 영상",
])  # fmt: skip
def test_not_ours(say):
    assert rc.read(say) is None


def test_other_foods_are_not_pulled_in():
    assert rc.read("김치에 물엿 넣어도 돼?", LIVE) is None and rc.read("트레할로스 찾아줘", LIVE) is None


def test_answers_carry_the_checked_amounts(talk):  # noqa: F811
    say = talk()
    text = md(say("조랭이떡은 어떻게 만들어?"))
    assert all(x in text for x in ("250g", "50ml", "15~20분", "대나무칼", "저장해 둔 떡 자료"))
    text = md(say("트레할로스는 얼마나 넣어?"))
    assert "19~24g" in text and "프락토올리고당" in text
    assert "65~70도" in md(say("굳지 않는 떡은 왜 안 굳어?"))
    assert "원재료명" in md(say("조랭이떡 고르는 법 알려줘"))
    assert say.asked == [] and say.shop.calls == []


def test_refused_ingredient_does_not_leave_half_a_recipe():
    assert rc.answer(how("만들기"), ["참기름"]) is None
    assert "물엿" not in "\n".join(ft.answer_parts(rc.answer(how("덜 굳게 만들기"), ["물엿"])))


def test_named_maker_gets_its_own_ingredients(talk, filed):  # noqa: F811
    """사이트에서 '맛찬들백미식품 조랭이떡 원재료가 뭐야?'에 찹쌀 이야기만 했다."""
    say = talk()
    text = md(say("가나떡집 조랭이떡 원재료가 뭐야?"))
    assert "쌀, 정제소금" in text and "포장에서 확인" in text and "아밀로펙틴" not in text
    assert "쌀 종류" in md(say("조랭이떡 원재료가 뭐야?"))


def test_shopping_shows_filed_ingredients_first(w, filed):  # noqa: F811
    titles = ("가나떡집 조랭이떡 1kg", "다라식품 조랭이떡 1kg", "모르는집 조랭이떡 1kg")
    w.shop.table["조랭이떡"] = [_cp(t, 3000 + 500 * n, f"t{n}") for n, t in enumerate(titles)]
    r = w.ask("조랭이떡 찾아줘")
    n = [x["title"] for x in r["items"]].index(titles[0]) + 1
    assert (
        f"{n}번 가나떡집의 조랭이떡: 쌀, 정제소금" in r["text"]
        and "다라식품의 조랭이떡: 쌀, 정제소금, 주정" in r["text"]
    )
    assert "모르는집의" not in r["text"]
    assert raw_facts.note("간장", [{"title": titles[0], "rank": 1}]) is None


@pytest.mark.parametrize("say, want", [
    ("링귀니에는 어떤 소스가 어울려?", "모양별 소스"),
    ("링귀니에 어울리는 소스는?", "모양별 소스"),
    ("펜네에 맞는 소스 알려줘", "모양별 소스"),
    ("페투치네는 소스 뭐가 좋아?", "모양별 소스"),
    ("링귀니에 어울리는 소스 추천해줘", "모양별 소스"),
    ("파스타 면 종류별로 어울리는 소스 알려줘", "모양별 소스"),
    ("크림소스에는 어떤 면이 좋아?", "모양별 소스"),
    ("카치오 에 페페 치즈가 뭉쳤어", "치즈가 뭉쳤을 때"),
    ("알프레도 소스 치즈가 떡처럼 뭉쳤을 때", "치즈가 뭉쳤을 때"),
])  # fmt: skip
def test_pasta_sauce(say, want):
    got = nt.read(say)
    got.pop("shape", None)
    assert got == how(want)


@pytest.mark.parametrize("say, first", [
    ("링귀네에 어울리는 소스는?", "**링귀니**는"), ("펜네에 맞는 소스 알려줘", "**펜네와 리가토니**는"),
    ("파파르델레에 어울리는 소스는?", "**가늘고 긴"), ("링귀니랑 펜네에 어울리는 소스는?", "**가늘고 긴"),
])  # fmt: skip
def test_asked_shape_comes_first(say, first):
    """사이트에서 어느 면을 물어도 같은 글이 나왔다 — 물은 면을 맨 앞에."""
    got = nt.answer(nt.read(say))
    assert got["answer"].startswith(first)
    assert len(got["points"]) == (5 if "가늘고" in first else 4)
    assert nt.answer(nt.read("링귀니에 어울리는 소스는?"), ["봉골레"])["answer"].startswith("**가늘고 긴")


@pytest.mark.parametrize(
    "say",
    [
        "스파게티 소스 추천해줘",
        "스파게티에 어울리는 소스 찾아줘",
        "토마토 소스 스파게티 레시피",
        "피자 치즈 덩어리로 된 거",
        "까르보나라 만드는 법",
    ],
)
def test_pasta_not_ours(say):
    assert nt.read(say) is None


def test_not_fattening_after_our_own_guess():
    """사이트에서 '입이 심심하네' → '살은 안 쪘으면 좋겠고'에 과자 세트가 그대로 나왔다 — AI 가 식품을 비워 둔 때."""
    from app.services.chat import first_read as fst

    out = {"act": "change", "confidence": "high", "kinds": []}
    state = {"talk_read": {"kinds": ["과자", "젤리", "견과"]}}
    assert fst.validate(out, "살은 안 쪘으면 좋겠고", state)[0]["kinds"][0] == "곤약젤리"
    assert (
        "곤약젤리" not in fst.validate(out, "살은 안 쪘으면 좋겠고", {"talk_read": {"kinds": ["갈비탕"]}})[0]["kinds"]
    )
