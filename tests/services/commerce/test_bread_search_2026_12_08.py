"""2026-12-08 (사용자 결정, 빵 이름 10개 × 붙임·띄움·뗌 쿠팡 검색 30번 비교).

① '소금 빵'처럼 띄어 써도 '빵'을 떼지 않는다 — 떼면 '소금'(소금)·'크림'(화장품)·'포켓'(게임기)으로 찾았다.
② 'ㅇㅇ빵' 결과에 그 이름이 든 상품이 적으면 'ㅇㅇ 빵'으로 한 번 더 찾아 합친다 (겹치지 않는 빵이 2~5개씩 있었다).
"""

from __future__ import annotations

import pytest

from app.domain.commerce.requests import SearchRequest
from app.services.chat.service import shopping_terms
from app.services.commerce.search import collect


@pytest.mark.parametrize(
    "text,query",
    [
        ("소금 빵 추천해 줘", "소금빵"),
        ("크림 빵 2만원 이하 추천해 줘", "크림빵"),
        ("파라타 빵 추천해 줘", "파라타빵"),
        ("초코호 빵 추천해 줘", "초코호빵"),
        ("소금빵 추천해 줘", "소금빵"),
    ],
)
def test_spaced_bread_name_keeps_bread(text, query):
    assert shopping_terms(text)[0] == query


def test_modifier_before_bread_is_not_joined():
    assert "뜨는빵" not in shopping_terms("요즘 뜨는 빵 추천")[0]


def _item(title, price, n):
    return {
        "product_name": title,
        "price": price,
        "product_url": f"https://www.coupang.com/vp/{n}",
        "is_coupang": True,
        "category_name": "식품",
    }


class Shop:
    def __init__(self, by_q):
        self.by_q, self.calls = by_q, []

    def __call__(self, q, priority, sid):
        self.calls.append(q)
        return {"items": self.by_q.get(q, []), "recommendation_path": "canonical_provider"}


def _collect(shop, text):
    return collect(SearchRequest(text=text, limit=10), shopping=shop, keyword_extractor=None, annotate_prices=False)


def test_few_name_hits_add_the_spaced_search():
    shop = Shop(
        {
            "소금빵": [_item("소금빵 6개입", 9000, 1), _item("버터롤 6개", 7000, 2)],
            "소금 빵": [_item("소금빵 6개입", 9000, 1), _item("정통 소금빵 10개 500g", 15000, 3)],
        }
    )
    got = _collect(shop, "소금빵 추천해 줘")
    assert shop.calls == ["소금빵", "소금 빵"]
    titles = {c["title"] for c in got["picked"]["picks"] + got["picked"]["others"]}
    assert "정통 소금빵 10개 500g" in titles and len([t for t in titles if t == "소금빵 6개입"]) == 1


def test_enough_name_hits_need_no_second_search():
    shop = Shop({"소금빵": [_item(f"소금빵 {i}개입", 9000 + i, i) for i in range(1, 8)]})
    _collect(shop, "소금빵 추천해 줘")
    assert shop.calls == ["소금빵"]


def test_one_letter_names_are_left_alone():
    shop = Shop({"호빵": [_item("삼립 호빵", 5000, 1)]})
    _collect(shop, "호빵 추천해 줘")
    assert shop.calls == ["호빵"]


def test_count_is_distinct_products_within_budget():
    """GPT 검토: '이름이 든 상품 수'가 아니라 고를 수 있는 후보 수 — 같은 상품 옵션은 하나, 예산 밖은 세지 않는다."""
    same = [_item("크림빵 10개입", 9000 + i, i) for i in range(1, 8)]  # 같은 상품 옵션 7개
    shop = Shop({"크림빵": same, "크림 빵": [_item("우유 크림빵 6개", 8000, 20)]})
    _collect(shop, "크림빵 추천해 줘")
    assert shop.calls == ["크림빵", "크림 빵"]
    pricey = [_item(f"크림빵 {i}호 세트", 50000 + i, i) for i in range(1, 8)]
    shop = Shop({"크림빵": pricey, "크림 빵": []})
    _collect(shop, "크림빵 2만원 이하 추천해 줘")
    assert shop.calls == ["크림빵", "크림 빵"]


def test_more_tries_the_spaced_bread_name_first():
    from app.services.chat.service import ChatService

    alts = ChatService._more_left({"search": "소금빵"})
    assert alts and alts[0] == "소금 빵" and "소금" not in alts
    assert "소금 빵" not in ChatService._more_left({"search": "소금빵", "used": ["소금 빵"]})
