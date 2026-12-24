"""케이크·만들기 키트 대화 (2026-12-24 사용자 PDF 4개).

사는 케이크, 만드는 키트, 시트, 장식, 상자는 서로 다른 상품이다. 종류가 다른 것끼리 값을 견주지 않는다.
"""

from __future__ import annotations

import json

import pytest

from app.services.chat import cake_talk, join_intent
from app.services.commerce import bake_kind, kitchen_names
from app.services.recipe_chat import ai_recipe
from app.services.recipe_chat.pack_fit import same_ingredient
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp, md

XMAS = [
    ("우유스틱 홀리데이 에디션 크리스마스 쿠키, 1개, 340g", 13900),
    ("달콤베이커리 크리스마스 수제쿠키 선물세트, 250g, 1개", 24000),
    ("스타벅스 크리스마스 트리바움쿠헨 (냉동)", 36000),
    ("크리스마스 케이크 상자 1호 10개", 9900),
    ("장가네제과 크리스마스케이크 만들기 키트 (화이트/1호)", 16000),
]
CAKE = [
    ("케익팩토리 망고딸기케이크 망딸다담", 29900),
    ("필라델피아 치즈케익 플레인 (냉동)", 22790),
    ("생크림 케이크 1호 (냉동), 400g", 18900),
    ("케이크 토퍼 생일 장식", 3500),
    ("장가네제과 수제 초코 케이크시트 1호 (냉동)", 6160),
    ("백설 핫케익믹스 1kg", 4180),
    ("초코 케이크 500g", 15900),
]
KIT = [
    ("케익시트 + 휘핑크림 세트 / 케익 만들기 유치원 학교 체험", 7850),
    ("글루텐프리 비건 베이킹 믹스 (초코), 1개, 150g", 9900),
    ("즈킁 한입 케이크 만들기 레터링 키트 화이트 세트", 12800),
    ("싸리재 수수팥떡 키트 (냉동), 1세트", 18500),
    ("즈킁 케이크 만들기 키트 생크림 도시락", 19400),
    ("브레드이발소 쿠키만들기 키트 재료, 1세트", 22000),
]
EGG = [("오뚜기 참깨라면 115g", 4300), ("에그 펀칭기 계란 쉽게까기, 1개", 5690), ("무항생제 신선한 대란 30구", 8900)]
FLOUR = [("백설 핫케익믹스", 2180), ("곰표 박력 밀가루", 4490), ("큐원 박력분 1kg", 2900)]


def _shelf(q: str) -> list:
    table = [("키트", KIT, 900), ("만들기", KIT, 900), ("달걀", EGG, 1000), ("계란", EGG, 1000), ("박력", FLOUR, 1100),
             ("크리스마스", XMAS, 1200), ("케이크", CAKE, 1300)]  # fmt: skip
    return next(([_cp(t, p, base + i) for i, (t, p) in enumerate(rows)] for word, rows, base in table if word in q), [])


@pytest.fixture
def world(sqlite_db):
    w = World(sqlite_db)

    def shop(q, _p, _s):
        w.shop.calls.append(q)
        return {"items": _shelf(q), "recommendation_path": "canonical_provider"}

    w.s.shopping = shop
    return w


def say(w, text: str) -> dict:
    r = w.s.handle(w.sid, message=text)
    w.sid = r["session_id"]
    return r


def titles(r) -> list[str]:
    return [x["title"] for b in r["blocks"] if b["type"] == "product_list" for x in b["data"]["items"]]


def first(r) -> dict:
    return next(b for b in r["blocks"] if b["type"] == "product_list")["data"]["items"][0]


@pytest.mark.parametrize(
    "title, form",
    [
        ("생크림 케이크 1호 (냉동), 400g", "done"),
        ("즈킁 케이크 만들기 키트 생크림 도시락", "kit"),
        ("장가네제과 수제 초코 케이크시트 1호 (냉동)", "sheet"),
        ("크리스마스 케이크 상자 1호 10개", "box"),
        ("달콤베이커리 크리스마스 수제쿠키 선물세트, 250g, 1개", "snack"),
        # 아래는 실제 쿠팡 상품으로 확인하다 찾은 것
        ("교토 퍼펙트 말차 롤케이크", "done"),
        ("케익팩토리 메리크리스마스", "done"),
        ("케익팩토리 마카롱 세트", "other"),
        ("크리스마스 과자 케이크 어린이 간식 2개 500g", "snack"),
        ("한우 눈꽃 케이크 생일 고기케이크", "other"),
    ],
)
def test_kind_is_read_from_the_title(title, form):
    assert bake_kind.kind(title)[1] == form


def test_christmas_cake_is_never_a_cookie_box_or_kit(world):
    r = say(world, "크리스마스 케익")
    assert "바움쿠헨" in first(r)["title"]
    assert not [t for t in titles(r) if "쿠키" in t or "상자" in t or "키트" in t]


def test_plain_cake_drops_only_the_event(world):
    say(world, "크리스마스 케익")
    n = len(world.shop.calls)
    r = say(world, "그냥 케익으로 검색해줘")
    assert world.shop.calls[n:] == ["케이크"] and "크리스마스 조건은 빼고" in md(r)
    assert titles(r) and not [t for t in titles(r) if "토퍼" in t or "시트" in t or "믹스" in t]


def test_kit_request_finds_kits_not_a_recipe(world):
    r = say(world, "케익 만들기 키트")
    assert not any(b["type"] == "recipe_card" for b in r["blocks"])
    assert titles(r) and all(bake_kind.kind(t) == ("케이크", "kit") for t in titles(r))


def test_no_oven_follow_up_keeps_the_kit_and_warns_to_check(world):
    say(world, "케익 만들기 키트")
    r = say(world, "오븐 없어. 아이랑 꾸미기만 할 거야")
    assert "케익시트" in first(r)["title"] and "굽는 단계가 없는지는 판매처 설명에서 확인" in md(r)
    assert not [t for t in titles(r) if "믹스" in t]


def test_budget_with_shipping_is_not_called_met_when_shipping_is_unknown(world):
    say(world, "케익 만들기 키트")
    r = say(world, "배송까지 이만 원, 둘이 먹을 거고")
    assert "배송비가 확인되지 않은 상품은 상품값만 견줬어요" in md(r)
    assert first(r)["price"] <= 20000


def test_a_picture_is_not_proof_of_what_is_in_the_box(world):
    say(world, "케익 만들기 키트")
    n = len(world.shop.calls)
    r = say(world, "사진에 있는 딸기도 오는 거야?")
    assert world.shop.calls[n:] == [] and "사진만으로는 들어 있다고 말씀드릴 수 없어요" in md(r)


def test_switch_from_bought_cake_to_kit_changes_only_the_kind(world):
    say(world, "케이크 만들기 키트 추천해줘")
    n = len(world.shop.calls)
    assert "다른 조건은 그대로" in md(say(world, "냉동도 괜찮아")) and world.shop.calls[n:] == []
    say(world, "완제품 케이크 보기")
    r = say(world, "앞의 건 사는 케이크, 이번엔 만드는 키트야")
    assert titles(r) and all(bake_kind.kind(t)[1] == "kit" for t in titles(r))


def test_changing_the_budget_does_not_bring_back_price_per_100g(world):
    say(world, "그냥 케이크 추천해 줘")
    r = say(world, "3만 원 이하로")
    assert "단가 최저" not in json.dumps(r["blocks"], ensure_ascii=False)


def test_shop_words_and_a_repeat_request(world):
    assert "제과점 이름이 적힌 것을 앞에" in md(say(world, "제과점 케이크"))
    n = len(world.shop.calls)
    assert titles(say(world, "상품으로 찾아 주세요")) and world.shop.calls[n:] == ["케이크"]
    r = say(world, "쿠팡에 입점한 케인 판재자(제과점)은 없나요?")
    assert "가게를 찾아 드리는 기능은 없어요" in md(r) and titles(r)


def test_no_shop_name_in_the_titles_is_said_plainly(world):
    world.s.shopping = lambda *_a: {"items": [_cp("생크림 케이크 1호", 18900, 1), _cp("초코 케이크 500g", 15900, 2)],
                                    "recommendation_path": "canonical_provider"}  # fmt: skip
    r = say(world, "제과점 케이크")
    assert "제과점 이름이 적힌 케이크는 찾지 못해" in md(r) and "앞에 두었어요" not in md(r)
    cta = next(b for b in r["blocks"] if b["type"] == "compare_cta")["data"]
    assert "100g당" not in cta["sub"]


def test_a_brand_name_is_not_a_baking_step():
    assert bake_kind.kit_way("웰베이킹 케이크 만들기 키트") is None
    assert bake_kind.kit_way("X-mas 도시락케이크 만들기세트 / 크리스마스 베이킹키트") is None
    assert bake_kind.kit_way("케이크 만들기 키트 베이킹 믹스 포함") == "bake"


def test_no_decorating_kit_in_the_titles_is_said_plainly(world):
    world.s.shopping = lambda *_a: {"items": [_cp("크리스마스 트리 케이크 만들기 키트", 8500, 1), _cp("케이크 만들기 키트 1호", 16000, 2)],
                                    "recommendation_path": "canonical_provider"}  # fmt: skip
    say(world, "케익 만들기 키트")
    r = say(world, "오븐 없어. 아이랑 꾸미기만 할 거야")
    assert len(titles(r)) == 2 and "키트는 찾지 못했어요" in md(r) and "앞에 두었어요" not in md(r)
    assert "굽는 단계가 없는지는 판매처 설명에서 확인" in md(r)


def test_cake_box_is_not_food(world):
    r = say(world, "케이크 상자")
    assert world.shop.calls == [] and "식품이 아니라서" in md(r)


def test_asking_whether_a_child_may_eat_cake_is_not_a_search():
    assert cake_talk.read("그냥 치즈케이크 조금만 주면 안 될까? 조금은 괜찮지?", {}) is None


def test_join_intent_tells_buyers_from_sellers():
    assert not join_intent.asks_to_join("쿠팡에 입점한 케이크 판매자는 없나요?")
    assert join_intent.asks_to_join("입점하고 싶어요")


def test_flour_and_egg_names_are_one_ingredient(world):
    assert same_ingredient("박력분", "곰표 박력 밀가루")[0] and same_ingredient("달걀", "무항생제 신선한 대란 30구")[0]
    assert not same_ingredient("달걀", "에그 펀칭기 계란 쉽게까기, 1개")[0]
    assert kitchen_names.strip_only("박력분만") == "박력분" and kitchen_names.strip_only("김치만두") == "김치만두"
    assert set(titles(say(world, "박력분만 찾아줘"))) == {"곰표 박력 밀가루", "큐원 박력분 1kg"}
    assert titles(say(world, "달걀 찾아줘")) == ["무항생제 신선한 대란 30구"]


def test_customer_words_go_to_openai_even_when_claude_writes(monkeypatch):
    """손님이 쓴 설명을 대조하는 일은 작성 AI(Claude)가 아니라 고객 문장 길(OpenAI)로 간다."""
    from app.services.nlu import llm_client

    made = {}
    real = llm_client.LLMClient

    def spy(*a, **kw):
        client = real(*a, **kw)
        made[kw["cache"]] = client.provider
        return client

    monkeypatch.setattr(llm_client, "LLMClient", spy)
    env = {"ANTHROPIC_API_KEY": "x", "OPENAI_API_KEY": "x"}
    ai_recipe.from_env(env)
    assert made["ai_recipe"] == "anthropic"
    assert made["ai_recipe_check"] == made["ai_recipe_identify"] == "openai"
    made.clear()
    ai_recipe.from_env(env | {"DEEPSEEK_API_KEY": "x", "DEEPSEEK_MODEL": "m"})
    assert made["ai_recipe_check"] == made["ai_recipe_identify"] == "openai"
