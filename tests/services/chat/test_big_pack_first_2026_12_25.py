"""2026-12-25 사용자 — '모짜렐라 치즈 대용량 찾아줘'의 2번이 300g이고 2.5kg 상품은 접힌 칸에 있었다.

대용량을 콕 집어 찾으면 큰 포장끼리 먼저 견주고, 작은 포장은 '다른 후보'로 보낸다.
"""

import pytest

from app.services.chat import explain
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

# 12-25 실제 사이트에서 본 상품명과 값
ROWS = [
    ("[로켓프레시] 국산 원유로 만든 모짜렐라 치즈, 300g, 1개입, 1개", 9790),
    ("슈레드 리치골드 피자 모짜렐라 치즈 1kg", 12760),
    ("동원 덴마크 모짜렐라 피자치즈 2.5kg 자연치즈99%", 23550),
    ("곰곰 99.3% 슈레드 모짜렐라 치즈(대용량)", 12500),
    ("모짜렐라치즈 오리지날 2.5kg 자연치즈 피자치즈, 2.5kg, 1개", 29900),
    ("델리치 네츄럴 X100 모짜렐라 치즈 2.5kgX3개 (7.5kg), 3개, 2.5kg", 69900),
]


def _cards(rows=ROWS):
    return [
        explain.enrich({"title": t, "price": p, "mall": "쿠팡", "shipping_fee": None, "total": None}, {})
        for t, p in rows
    ]


@pytest.mark.parametrize("ask", ["모짜렐라 치즈 대용량 찾아줘", "업소용 모짜렐라 치즈", "식당에서 쓸 모짜렐라 치즈"])
def test_big_packs_take_the_first_places(ask):
    got = explain.choose(_cards(), ask=ask)
    assert [p["weight_g"] for p in got["picks"][:3]] == [7500, 2500, 2500]
    assert not any("300g" in p["title"] or "1kg" in p["title"] for p in got["picks"])
    small = [c for c in got["others"] if c.get("small")]
    assert len(small) == got["small_held"] == 2 and "작은 포장" in small[0]["why"][0]["text"]
    assert [c["rank"] for c in got["picks"] + got["others"]] == list(range(1, 7))


@pytest.mark.parametrize(
    "ask", ["모짜렐라 치즈 대용량 말고", "모짜렐라 치즈 추천해줘, 대용량은 부담돼", "업소용 빼고 모짜렐라 치즈 찾아줘"]
)
def test_not_wanting_big_packs_is_not_read_as_wanting(ask):
    got = explain.choose(_cards(), ask=ask)
    assert got["small_held"] == 0
    assert all((p.get("weight_g") or 0) <= 1000 for p in got["picks"])


def test_nothing_is_set_aside_without_a_big_pack():
    got = explain.choose(_cards(ROWS[:2]), ask="모짜렐라 치즈 대용량")
    assert len(got["picks"]) == 2 and got["small_held"] == 0


def test_sharing_words_do_not_push_small_packs_back():
    rows = [("버터쿠키 개별포장 20개 400g", 9900), ("버터쿠키 개별포장 4kg", 49000)]
    assert explain.choose(_cards(rows), ask="회사에서 나눠 먹을 버터쿠키")["small_held"] == 0


def test_small_mark_goes_away_when_choosing_again():
    first = explain.choose(_cards(), ask="모짜렐라 치즈 대용량")
    again = explain.choose(first["picks"] + first["others"], ask="모짜렐라 치즈")
    assert not any(c.get("small") for c in again["picks"] + again["others"])


def test_budget_still_comes_first():
    got = explain.choose(
        _cards(), ask="모짜렐라 치즈 대용량", budget={"min": None, "max": 30000, "label": "3만원 이하"}
    )
    assert all(p["price"] <= 30000 for p in got["picks"])
    assert got["picks"][0]["weight_g"] == 2500


def test_chat_says_big_packs_came_first(sqlite_db):
    items = [
        {
            "product_name": t,
            "price": p,
            "product_url": f"https://www.coupang.com/vp/products/{n}",
            "platform_name": "쿠팡",
            "is_coupang": True,
        }
        for n, (t, p) in enumerate(ROWS, 1)
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="모짜렐라 치즈 대용량 찾아줘")
    lists = [b["data"] for b in res["blocks"] if b["type"] == "product_list"]
    assert "300g" not in str([x["title"] for x in lists[0]["items"]])
    assert "7.5kg" in lists[0]["items"][0]["title"]
    whole = str(res["blocks"])
    assert "큰 포장" in whole and "나머지는 '다른 후보'에 있어요" in whole


def test_known_weight_comes_before_an_unknown_one():
    """실제 사이트: 중량이 안 적힌 '(대용량)' 상품이 더 싸다고 2.5kg 보다 앞에 섰다."""
    got = explain.choose(_cards([ROWS[0], ROWS[2], ROWS[3]]), ask="모짜렐라 치즈 대용량 찾아줘")
    assert [p["title"][:2] for p in got["picks"]] == ["동원", "곰곰"]
    assert "2.5kg" in got["picks"][0]["why"][0]["text"]
    assert got["small_held"] == 1


def test_three_kilo_dumplings_are_a_big_pack():
    rows = [
        ("고기 왕만두 3kg, 1개", 24800),
        ("고기손만두, 1.5kg, 2개", 19710),
        ("교자만두 1350g x 3개", 14440),
        ("왕교자 1.4kg", 9900),
    ]
    got = explain.choose(_cards(rows), ask="만두 대용량 찾아줘")
    assert len(got["picks"]) == 3 and got["small_held"] == 1
    assert "1.4kg" in got["others"][0]["title"]
