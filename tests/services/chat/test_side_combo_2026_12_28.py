"""'호두랑 같이 먹기 좋은 거 알려줘' — 그 식품이 아니라 곁들일 것을 짜 주고 하나씩 고르게 한다 (2026-12-28 카드 '곁들임 구성')."""

import ast
import re
from pathlib import Path

import pytest

from app.services.chat import ask_first as af
from app.services.trends import card_plan as cp
from app.services.trends import side_combo as sc

from .test_ask_first_2026_12_28 import chips, item, says, talk, titles

SHELF = [item("플레인 요거트 450g", 3900, 61), item("플레인 요거트 1kg", 6900, 62), item("플레인 요거트 85g 8개", 5900, 63)]
CARD = "호두랑 같이 먹기 좋은 거 알려줘"


def test_card_gives_three_partners_not_the_food_itself(sqlite_db):
    r = talk(sqlite_db, SHELF, CARD)[0]
    assert r["stage"] == sc.STAGE and af.asked(r["blocks"])
    assert not [b for b in r["blocks"] if b["type"] == "product_list"]
    assert chips(r) == [["플레인 요거트 상품 보여줘", "건크랜베리 상품 보여줘", "샐러드 채소 상품 보여줘"]]


@pytest.mark.parametrize("said", ["플레인 요거트 상품 보여줘", "첫 번째 걸로 할게", "플레인 요거트로 할래"])
def test_choice_finds_that_product_and_goes_on(sqlite_db, said):
    r = talk(sqlite_db, SHELF, CARD, said)[1]
    assert "요거트" in titles(r)[0]
    assert chips(r)[-1] == ["건크랜베리 상품 보여줘", "샐러드 채소 상품 보여줘", "호두 상품 보여줘"]


def test_seen_partners_are_not_offered_again(sqlite_db):
    r = talk(sqlite_db, SHELF, CARD, "플레인 요거트 상품 보여줘", "건크랜베리 상품 보여줘")[2]
    assert chips(r)[-1] == ["샐러드 채소 상품 보여줘", "호두 상품 보여줘"]


@pytest.mark.parametrize(
    "text,food",
    [
        (CARD, "호두"),
        ("만두는 뭐랑 먹으면 좋아?", "만두"),
        ("과메기랑 어울리는 음식 추천해 줘", "과메기"),
        ("족발에 곁들일 거 뭐 있어?", "족발"),
        ("국내산 삼겹살이랑 같이 먹을 거 추천해줘", "국내산 삼겹살"),
        ("참송이버섯과 같이 먹으면 좋은 소고기 추천해 줘", None),  # with_food 가 받는 관계
        ("와인이랑 어울리는 거 추천해 줘", None),
        ("아이랑 같이 먹기 좋은 거 추천해 줘", None),
        ("친구랑 같이 먹기 좋은 거 알려줘", None),
        ("호두 추천해 줘", None),
        ("휘태커스초콜릿 중에 너무 달지 않고 아이랑 같이 먹기 좋은 거 추천해 줘", None),
    ],
)
def test_which_sentences_are_taken(text, food):
    assert sc.asked(text) == food


def test_excluded_food_is_left_out():
    assert "플레인 요거트" not in [r["name"] for r in sc.combo("호두", ["요거트"])]


def test_table_is_sound():
    seen = set()
    assert len(sc.table()) > 30
    for foods, rows in sc.table():
        assert len(rows) == 3
        for name in foods.split("|"):
            assert name not in seen, name
            seen.add(name)
            assert name not in [r["name"] for r in rows], name  # 그 식품을 곁들임으로 내지 않는다
        for r in rows:
            assert set(r) == {"name", "find", "why"} and r["why"].endswith("요"), r
            assert not re.search(r"건강|효능|영양|소화|저렴|인기|최고|소주|맥주|와인|막걸리|안주", r["why"] + r["name"]), r


def test_card_only_for_foods_in_the_table():
    t = cp.BY_ID["f_pair"]
    assert "combo" in cp.kinds_of("호두", ["snack"]) and "combo" not in cp.kinds_of("해각포", ["snack"])
    assert cp.titled(t, "호두") == {"title": "호두, 뭐랑 먹으면 좋을까?"} and cp.route_of(cp.fill(t.text, "호두")) == "food"


def test_daily_cards_run_on_the_macs_old_python():
    ast.parse(Path(sc.__file__).read_text(encoding="utf-8"), feature_version=(3, 9))
