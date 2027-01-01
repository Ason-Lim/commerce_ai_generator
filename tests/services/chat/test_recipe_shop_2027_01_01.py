"""레시피 카드의 장보기 체크리스트 (2027-01-01 사용자가 준 '홈브런치 장보기 체크리스트' 화면 참고)."""

from __future__ import annotations

import pytest

from app.services.chat import recipe_shop, shop_list
from tests.services.chat.test_kitchen_gate_2026_12_11 import _open_recipe, recipe_svc  # noqa: F401

NAMES = ["크로와상", "슬라이스 치즈", "계란", "우유", "버터", "소금", "후추(선택)", "물"]
STEPS = [
    "볼에 계란 3개, 우유, 소금을 넣고 저어 주세요.",
    "크로와상은 옆면을 갈라 주세요.",
    "프라이팬에 버터를 녹이고 계란물을 부어 주세요.",
]


def _card():
    return {"ingredients": [{"name": n, "amount": "1개"} for n in NAMES], "steps": [{"text": s} for s in STEPS]}


def test_croissant_sandwich_is_grouped_by_aisle():
    card = _card()
    recipe_shop.annotate(card)
    got = {i["name"]: i for i in card["ingredients"]}
    assert card["aisles"] == ["유제품·계란·두부", "빵·면·곡물", shop_list.PANTRY]
    assert got["크로와상"]["aisle"] == "빵·면·곡물" and got["크로와상"]["used"] == [2]
    assert got["계란"]["used"] == [1, 3] and got["계란"]["pick"]
    assert got["소금"]["pantry"] and got["후추(선택)"]["pantry"] and not got["버터"]["pantry"]
    assert got["물"]["aisle"] is None and got["후추(선택)"]["pick"] is None


@pytest.mark.parametrize(
    ("name", "step", "want"),
    [
        ("무", "무를 썰고 너무 세지 않은 불에 올려요", [1]),
        ("무", "너무 세지 않은 불에 나무 주걱으로 저어요", []),
        ("파", "파프리카를 썰어요", []),
        ("다진 마늘", "마늘을 볶아요", [1]),
    ],
)
def test_used_steps(name, step, want):
    assert recipe_shop.used(name, [step]) == want


def test_pick_lines_make_no_claims():
    import re

    for row in shop_list.table()["pick"]:
        assert row["names"] and len(row["say"]) <= 40
        assert not re.search(r"건강|효능|영양|\d+\s*원|저렴|최고|칼로리", row["say"])


def test_more_than_three_to_buy_says_what_is_left(recipe_svc):  # noqa: F811
    """네 가지가 넘으면 세 가지만 찾으면서 모두 찾은 것처럼 적던 것."""
    s, shop = recipe_svc
    sid, opened = _open_recipe(s)
    card = next(b for b in opened["blocks"] if b["type"] == "recipe_card")["data"]
    assert card["aisles"] and all("aisle" in i for i in card["ingredients"])
    r = s.handle(sid, message="실파, 오징어, 새우, 부침가루, 달걀 없어요", record_only=True)
    assert [n for n, v in r["recipe_rows"]["rows"].items() if v["status"] == "absent"] == [
        "실파",
        "오징어",
        "새우",
        "부침가루",
        "달걀",
    ]

    shop.calls.clear()
    r = s.handle(sid, message="부족한 재료 상품 보여줘")
    said = [b["data"]["md"] for b in r["blocks"] if b["type"] == "text"]
    assert "부침가루" not in said[0] and any("아직 찾지 않은 재료: 부침가루, 달걀" in x for x in said)
    chip = next(c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"] if "부침가루" in c)
    shop.calls.clear()
    r = s.handle(sid, message=chip)
    assert {c[0] for c in shop.calls} >= {"부침가루", "달걀"}, (r["stage"], shop.calls)


@pytest.mark.parametrize(
    ("name", "amount", "shown"),
    [("우유", "2큰술", True), ("우유", "30큰술", False), ("우유", "200mL", True), ("우유", "1.5L", False), ("우유", "", False),
     ("양배추", "1/4통", True), ("양배추", "3통", False), ("버터", "15작은술", True)],
)  # fmt: skip
def test_small_pack_line_only_for_small_amounts(name, amount, shown):
    """30인분이면 우유가 30큰술인데 '작은 팩으로 충분해요'가 그대로 보이던 것."""
    assert bool(recipe_shop.pick(name, amount)) is shown


@pytest.mark.parametrize(
    ("title", "kind", "weight"),
    [
        ("프레팡 크로와상 60g, 4개, 20개입", "count_unclear", None),  # 240g 이 아니다 — 100g당 36,000원으로 나왔다
        ("프레팡 크로와상 60g, 4개, 1개입", "multiplied", 240),
        ("프레팡 크로와상 60g, 4개", "multiplied", 240),
        ("크래커 190g, 1개입, 2개", "multiplied", 380),
    ],
)
def test_inner_count_leaves_total_unknown(title, kind, weight):
    from app.services.chat.explain import parse_weight

    got = parse_weight(title)
    assert (got["kind"], got["weight"]) == (kind, weight)


def test_particle_after_count():
    from app.services.recipe_chat.pack_fit import _i_ga

    assert [_i_ga(w) for w in ("2장", "3개", "1마리", "2톨")] == ["이", "가", "가", "이"]


MILK = {"name": "우유", "amount": "30", "unit": "mL", "display": "2큰술(약 30mL)", "basis": "2인분"}


def _titles(names, need=MILK):
    from app.services.recipe_chat import pack_fit

    kept, line = pack_fit.arrange([{"title": t} for t in names], need)
    return [(c["title"], c["fit"]) for c in kept], line


def test_one_litre_milk_is_a_home_pack():
    """우유 2큰술에 1L 우유가 '큰 포장'으로 빠지고 용량을 모르는 상품만 나왔다."""
    got, _ = _titles(["서울우유 1L", "매일 우유", "서울우유 500ml", "서울우유 200ml, 24개"])
    assert got == [("서울우유 500ml", "fits"), ("서울우유 1L", "partial"), ("매일 우유", "unknown")]


def test_known_big_packs_stay_when_the_rest_is_unknown():
    got, line = _titles(["매일 우유", "서울우유 1L, 2개", "서울우유 200ml, 24개", "서울우유 1L, 3개", "서울우유 1L, 10개", "업소용 우유 1L, 2개"])
    assert [t for t, _ in got] == ["매일 우유", "서울우유 1L, 2개"]      # 3L가 넘는 묶음은 2큰술에 보이지 않는다
    assert "큰 포장 4개는 뺐어요" in line


NEED = {"name": "우유", "amount": "30", "unit": "mL", "display": "2큰술(약 30mL)", "basis": "2인분"}


def _search(found):
    """검색어별 상품명 → _products 가 찾은 말과 보여 준 상품명."""
    from app.services.chat.service import ChatService

    asked = []

    class Fake(ChatService):
        def __init__(self):
            pass

        def _fetch(self, q, sid, priority):
            asked.append(q)
            return [{"title": t, "url": f"https://x/{t}", "key": t, "_q": q} for t in found.get(q, [])]

    _, _, cards = Fake()._products(["우유"], "s", "ranking", needs={"우유": NEED})
    assert {c["_q"] for c in cards} <= {"우유"}
    return asked, [c["title"] for c in cards]


def test_single_milk_pack_is_searched_when_only_bundles_came():
    bundles = ["서울우유 200ml, 24개", "곰곰 우유"]
    asked, titles = _search({"우유": bundles, "우유 500ml": ["서울우유 500ml", "서울우유 500ml, 10개", "우유 식빵 500g"]})
    assert asked == ["우유", "우유 500ml"] and titles == ["서울우유 500ml", *bundles]
    asked, titles = _search({"우유": bundles, "우유 1L": ["매일우유 1L"]})
    assert asked == ["우유", "우유 500ml", "우유 1L"] and titles[0] == "매일우유 1L"


def test_no_second_search_when_a_single_pack_is_there():
    assert _search({"우유": ["서울우유 1L", "곰곰 우유"]})[0] == ["우유"]
