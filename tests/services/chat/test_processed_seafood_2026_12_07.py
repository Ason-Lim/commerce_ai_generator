"""2026-12-07 사용자 메모 '구운 대구 슬라이스' — 어포 간식과 생선(필렛)은 상품명이 비슷하다.

* 가공·조리 상품엔 원물 수산물 시세를 붙이지 않는다 (오징어채·통조림·조림 밀키트·구운 오징어). 대구·대구탕·대구회는 그대로.
* 가공 형태 수산물을 찾으면 상품명에 가공 표기가 없는 원물 필렛은 뺀다. '대구 필렛'처럼 원물을 찾으면 그대로.
* 문장 검색어: 방법을 묻는 말('맛있게 먹는 법')을 떼고, 조리 꾸밈말('구운')은 뒤 상품어와 잇는다. '요즘·뜨는'은 상품어 아님.
"""

from __future__ import annotations

import pytest

from app.services.chat.service import ChatService, shopping_terms
from app.services.commerce.search import processed_seafood_filter
from app.services.recipe_chat.service import RecipeChat
from app.services.trends.forecast import fish_price as F
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp


@pytest.mark.parametrize(
    "kw,has",
    [
        ("대구", True),
        ("대구탕", True),
        ("대구회", True),
        ("고등어", True),
        ("대방어 필렛", True),
        ("포항 대게", True),
        ("구운 대구 슬라이스", False),
        ("오징어채", False),
        ("고등어 통조림", False),
        ("갈치조림 밀키트", False),
        ("구운 오징어", False),
        ("참치캔", False),
        ("대구포", False),
    ],
)
def test_no_raw_fish_price_for_processed(kw, has):
    assert (F.fish_for(kw) is not None) is has


def test_processed_seafood_drops_raw_fillets():
    cards = [
        {"title": t}
        for t in (
            "바다원 숯불에 구운 대구 슬라이스 30g",
            "구운 대구포 슬라이스 150g",
            "코스트코 냉동 대구 필렛 1kg",
            "대구 순살 필렛 500g",
        )
    ]
    kept = [c["title"] for c in processed_seafood_filter("구운 대구 슬라이스", cards)]
    assert kept == ["바다원 숯불에 구운 대구 슬라이스 30g", "구운 대구포 슬라이스 150g"]
    assert processed_seafood_filter("대구 필렛", cards) == cards  # 원물을 찾으면 그대로
    assert processed_seafood_filter("구운 고구마", cards) == cards  # 수산물이 아니면 그대로
    raw = [{"title": "대구 순살 필렛 500g"}]
    assert processed_seafood_filter("구운 대구 슬라이스", raw) == raw  # 모두 빠지면 원래대로


@pytest.mark.parametrize(
    "text,query",
    [
        ("구운 대구 슬라이스 맛있게 먹는 법", "구운 대구 슬라이스"),
        ("구운 대구 슬라이스 2~3개 비교해서 추천해 줘", "구운 대구 슬라이스"),
        ("요즘 뜨는 칸쵸초코호빵, 맛있게 먹는 법 알려줘", "칸쵸초코호빵"),
        ("요즘 많이 찾는 이수근해각포, 괜찮은 거 2~3개 비교해서 추천해 줘", "이수근해각포"),
    ],
)
def test_sentence_search_word(text, query):
    assert shopping_terms(text)[0] == query


def test_chat_shows_snack_not_fillet(sqlite_db):
    items = [
        _cp(t, p, i + 1)
        for i, (t, p) in enumerate(
            [
                ("바다원 숯불에 구운 대구 슬라이스 30g x 10봉", 19900),
                ("코스트코 냉동 대구 필렛 1kg", 15900),
                ("구운 대구포 슬라이스 150g", 12900),
                ("대구 순살 필렛 손질 500g", 9900),
            ]
        )
    ]
    shop = ByQuery({"구운 대구 슬라이스": items})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="구운 대구 슬라이스 맛있게 먹는 법")
    titles = [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert shop.calls[0] == "구운 대구 슬라이스"
    assert titles and all("필렛" not in t for t in titles)
