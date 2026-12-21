"""2026-12-21 — 취향의 세기(질색·완전·살짝)와 '요즘 뜨는 거 위주로' (taste_pref)."""

from __future__ import annotations

import pytest

from app.services.chat import item_talk, snack_find, taste_pref
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

CAKES = [world_mod._cp("버터 약과 300g", 5900, 701), world_mod._cp("찹쌀약과 500g", 8900, 702)]


@pytest.fixture
def chat(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS, "약과": CAKES})
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    return w


def conds(w):
    return w.s._load(w.sid)[0]["tsnack"]["conds"]


@pytest.mark.parametrize(
    "text",
    [
        "느끼한 건 질색이야",
        "느끼한 건 극혐",
        "느끼한 거 절대 안 돼",
        "느끼한 건 완전 싫어",
        "느끼한 건 있어도 거의 없어야 해",
        "느끼한 건 살짝만 있어도 별로야",
        "느끼한 건 아예 빼줘",
    ],
)
def test_strong_dislike(text):
    got = taste_pref.read(text)
    assert got["avoid"] == ["greasy"] and got["strong"] == ["greasy"] and "relax" not in got


@pytest.mark.parametrize(
    "text", ["너무 느끼한 건 싫어", "너무 느끼한 건 진짜 싫어", "느끼한 건 별로", "느끼한 건 조금 별로"]
)
def test_degree_is_not_strong(text):
    got = taste_pref.read(text)
    assert got["avoid"] == ["greasy"] and "strong" not in got


@pytest.mark.parametrize(
    "text",
    [
        "달달하고 쫀득한거. 느끼한건 진짜 질색임",
        "달달하고 쫀득한 거 느끼한 건 질색",
        "달달하고 쫀득한 건 좋은데 느끼한 건 완전 싫어",
    ],
)
def test_strong_word_belongs_to_its_own_taste(text):
    got = taste_pref.read(text)
    assert got["want"] == ["sweet", "chewy"] and got["strong"] == got["avoid"] == ["greasy"]


def test_relax_still_works():
    assert taste_pref.read("느끼한 건 조금 있어도 괜찮아") == {"relax": ["greasy"]}
    c = taste_pref.merge({}, taste_pref.read("느끼한 건 질색"))
    assert taste_pref.merge(c, {"relax": ["greasy"]}) == {}


@pytest.mark.parametrize(
    ("text", "key", "box"),
    [
        ("달달한 거 완전 좋아", "sweet", "prefer"),
        ("바삭한 게 제일 중요해", "crispy", "prefer"),
        ("좀 쫀득했으면 좋겠어", "chewy", "weak"),
        ("단맛은 살짝만", "sweet", "weak"),
        ("단맛은 강하지 않게", "sweet", "weak"),
    ],
)
def test_like_strength(text, key, box):
    got = taste_pref.read(text)
    assert got["want"] == [key] and got[box] == [key]
    assert "prefer" not in taste_pref.read("달달한 거 좋아") and "weak" not in taste_pref.read("달달한 거 좋아")


def test_too_sweet_is_not_a_like():
    """전에는 '단맛이 강하면 오히려 싫어'를 단맛을 좋아한다고 읽었다."""
    assert taste_pref.read("단맛이 강하면 오히려 싫어") == {"avoid": ["too_sweet"]}
    assert taste_pref.read("쫀득한 건 좋은데 너무 달면 싫어") == {"want": ["chewy"], "avoid": ["too_sweet"]}
    assert taste_pref.read("달달한 건 좋은데 너무 달면 싫어") == {"want": ["sweet"], "avoid": ["too_sweet"]}


def test_new_strength_wins():
    c = taste_pref.merge({}, {"want": ["sweet"], "prefer": ["sweet"]})
    c = taste_pref.merge(c, {"want": ["sweet"], "weak": ["sweet"]})
    assert c["weak"] == ["sweet"] and "prefer" not in c


def test_fit_orders_only_partial_matches():
    c = {"want": ["sweet", "crispy"], "prefer": ["sweet"], "weak": ["crispy"]}
    sweet, crispy = "딸기잼 롤", "바삭 김스낵"
    assert taste_pref.fit(sweet, c) > taste_pref.fit(crispy, c)
    assert taste_pref.verdict(sweet, c)[0] == taste_pref.verdict(crispy, c)[0] == "unknown"  # 확인됐다고 하지 않는다
    assert [x["title"] for x in item_talk.arrange([{"title": crispy}, {"title": sweet}], c)] == [sweet, crispy]


def test_strong_dislike_is_removed_and_said(chat):
    chat.ask("달달하고 쫀득한 간식 찾아줘. 느끼한 건 질색이야")
    r = chat.ask("예산은 상관없어")
    titles = [i["title"] for i in r["items"]]
    assert "찹쌀약과 500g" in titles and "버터 약과 300g" not in titles
    assert "뺐어요" in r["text"]


def test_plain_dislike_is_only_moved_back(chat):
    chat.ask("달달하고 쫀득한 간식 찾아줘. 너무 느끼한 건 싫어")
    titles = [i["title"] for i in chat.ask("예산은 상관없어")["items"]]
    assert titles.index("찹쌀약과 500g") < titles.index("버터 약과 300g")


def test_strong_adds_to_hard_only():
    assert snack_find.hard_avoid({"avoid": ["greasy", "too_sweet"], "strong": ["greasy"]})["avoid"] == ["greasy"]


def test_trend_first_and_back(chat):
    """전에는 '위주로'를 상품으로 검색했다."""
    chat.ask("요즘 뜨는 간식 추천해줘")
    chat.ask("달달하고 바삭한 거")
    r = chat.ask("요즘 뜨는 거 위주로 보여줘")
    assert "위주로" not in r["queries"] and r["items"][0]["title"].startswith("슈톨렌")
    assert conds(chat)["trend_first"] and conds(chat)["want"] == ["sweet", "crispy"]
    r = chat.ask("인기보다 내 입맛이 중요해")
    assert r["items"][0]["title"] == "딸기 머랭롤 1개" and "trend_first" not in conds(chat)


def test_known_taste_is_not_asked_again(chat):
    chat.ask("요즘 뜨는 간식 추천해줘")
    chat.ask("달달하고 바삭한 거")
    r = chat.ask("인기보다 내 입맛이 중요해")
    assert "어떤 맛" not in r["text"] and not r["queries"]
