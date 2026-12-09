"""2026-12-04 사용자: '겨울철 제철 회' 같은 검색엔 제철 목록으로 "이런 상품은 어때요?" + 앞 3가지 상품 후보."""
from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import season_picks as sp
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp, md

DEC = dt.date(2026, 12, 4)


@pytest.mark.parametrize("text", ["겨울철 제철 회", "제철 횟감 추천해줘", "요즘 제철 회 뭐야?", "연말 모둠회 추천", "겨울 회"])
def test_detect(text):
    p = sp.detect(text, DEC)
    assert p and p["season"] == "겨울" and p["group"] == "회"
    names = [r["name"] for r in p["items"]]
    assert names[0] == "참돔"
    for n in ("쥐치·말쥐치", "줄돔 (작은 돌돔)", "줄가자미 (이시가리)", "숭어", "감성돔"):
        assert n in names


@pytest.mark.parametrize("text", ["방어회 추천", "겨울 참돔회", "제철 과일 추천해줘", "회사 겨울 선물", "겨울철 회 먹기 좋은 곳",
                                  "회 뜨는 법", "광어회 추천해줘"])
def test_not_season(text):
    assert sp.detect(text, DEC) is None


def test_off_season_month_needs_winter_word():
    assert sp.detect("제철 회", dt.date(2026, 7, 1)) is None
    assert sp.detect("겨울 제철 회", dt.date(2026, 7, 1)) is not None


def test_notes_have_no_price_or_health_claims():
    import re

    for r in sp._rows():
        assert not re.search(r"\d+\s*(?:원|만\s*원)|효능|면역|건강|다이어트|몸에\s*좋", r["note"]), r["name"]


def test_turn_lists_then_products(sqlite_db):
    shop = ByQuery({
        "참돔회": [_cp("국내산 참돔회 500g", 30000, 1), _cp("도미 필렛 300g", 20000, 2), _cp("연어회 500g", 15000, 3)],
        "방어회": [_cp("양식 방어회 필렛 500g", 35000, 4)],
        "숭어회": [_cp("자연산 숭어회 400g", 18000, 5)],
    })
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="겨울철 제철 회 추천해줘")
    assert res["stage"] == "season_picks"
    assert shop.calls == ["참돔회", "방어회", "숭어회"]
    text = md(res)
    assert "이런 상품은 어때요?" in text and "**참돔**" in text and "쥐치·말쥐치" in text
    assert "겨울에 즐기기 좋은 회" in text and "아래에는 참돔·방어·숭어 상품을 모았어요" in text
    assert "자연산·양식·축양 여부" in text
    first_list = next(i for i, b in enumerate(res["blocks"]) if b["type"] == "product_list")
    first_pick = next(i for i, b in enumerate(res["blocks"]) if "이런 상품은 어때요?" in str(b.get("data")))
    assert first_pick < first_list
    titles = [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert "국내산 참돔회 500g" in titles and "연어회 500g" not in titles      # 상품명에 그 생선 이름이 있어야
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "밀치회 추천해 줘" in chips and "줄가자미 추천해 줘" in chips
    assert "쿠팡 파트너스" in text


# ── 2차 (12-04): '○○ 말고' · '하나만' · 맛 표시 ────────────────────────────────────────────


def _names(p):
    return [r["name"] for r in p["items"]]


@pytest.mark.parametrize(("text", "gone"), [("광어 말고 겨울에 먹을 회", "광어·우럭·농어·강도다리"),
                                            ("방어 말고 맛있는 회", "방어 (중방어·양식·축양)"),
                                            ("광어회 말고 다른 거", "광어·우럭·농어·강도다리")])
def test_exclude(text, gone):
    p = sp.detect(text, DEC)
    assert p and gone not in _names(p) and "참돔" in _names(p)
    assert "빼고 골랐어요" in sp.intro(p)


def test_exclude_josa_and_taste_hint():
    p = sp.detect("대방어는 느끼한데 다른 회 추천", DEC)
    assert p["excluded"] == ["대방어"] and p["taste"] == "담백한"
    assert "방어 (중방어·양식·축양)" not in _names(p)
    assert sp.intro(p).startswith("대방어는 빼고") and sp.intro(sp.detect("광어 말고 겨울 회", DEC)).startswith("광어는 빼고")


@pytest.mark.parametrize("text", ["겨울 회 딱 하나만 추천해 줘", "연말에 회 한 가지만 먹는다면?"])
def test_one(text):
    p = sp.detect(text, DEC)
    assert p["one"] and _names(p) == ["참돔"]
    assert "하나만 고른다면 **참돔**" in sp.intro(p)
    queries, _must, rest = sp.shopping(p)
    assert queries == ["참돔회"] and len(rest) == 3


@pytest.mark.parametrize(("text", "want", "not_want"), [
    ("기름진 겨울 회", "방어 (중방어·양식·축양)", "참돔"),
    ("담백한 겨울 회", "참돔", "방어 (중방어·양식·축양)"),
    ("쫄깃한 회 추천", "쥐치·말쥐치", "숭어"),
    ("사각거리는 회", "숭어", "참돔"),
])
def test_taste(text, want, not_want):
    p = sp.detect(text, DEC)
    assert want in _names(p) and not_want not in _names(p)
    assert "쪽이라면" in sp.intro(p) and " · " in sp.intro(p)       # 목록에 맛 표시


@pytest.mark.parametrize("text", ["지금 먹기 좋은 회", "이번 주말에 먹을 회 추천"])
def test_now_words(text):
    assert sp.detect(text, DEC) is not None


def test_taste_words_need_season_months():
    assert sp.detect("쫄깃한 회 추천", dt.date(2026, 7, 1)) is None


def test_every_row_has_taste():
    assert all(r.get("taste") for r in sp._rows())


# ── GPT 검토 반영 (12-04): 내장 생식 권유 없음 · 제목 · 첫 답 4줄 ───────────────────────────


def test_no_raw_organ_advice_and_soft_title():
    import re

    for r in sp._rows():
        assert not re.search(r"간을|내장|기름장", r["note"]), r["name"]
    text = sp.intro(sp.detect("겨울철 제철 회", DEC))
    assert text.startswith("**겨울에 즐기기 좋은 회**") and "제철 회**" not in text
    assert text.count("\n- ") == 4 and "그 밖에 **가숭어·쥐치·말쥐치·줄돔·감성돔·줄가자미·고등어**" in text
