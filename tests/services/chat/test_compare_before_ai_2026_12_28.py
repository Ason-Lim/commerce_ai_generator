"""'○○ 상품 비교'(비교하기 버튼이 보내는 말)를 AI 가 상품 찾기로 읽어 비교표가 나오지 않던 것 (2026-12-28 실제 확인: 네 번 중 한 번)."""

from __future__ import annotations

from app.services.chat.service import ChatService

ITEMS = [
    {
        "product_name": f"훈제연어 슬라이스 {n}호 {g}g",
        "price": p,
        "shipping_fee": 0,
        "is_coupang": True,
        "product_url": f"https://shop.example.com/{n}",
    }
    for n, g, p in ((1, 200, 9900), (2, 300, 12900), (3, 500, 23900))
]


def test_compare_button_never_goes_through_the_ai(sqlite_db, shopping):
    shopping.items = ITEMS
    svc = ChatService(sqlite_db, shopping=shopping)
    first = svc.handle(None, message="훈제연어 추천해 줘")
    send = next(b for b in first["blocks"] if b["type"] == "compare_cta")["data"]["send"]
    asked, searches = [], len(shopping.calls)

    def reader(prompt):
        asked.append(prompt)
        return {"act": "find", "kinds": ["훈제연어"]}

    svc.first_reader = reader
    for say in (send, "훈제연어 상품 비교해 줘"):
        res = svc.handle(first["session_id"], message=say)
        assert res["stage"] == "product_compare", say
        assert any(b["type"] == "product_compare" for b in res["blocks"])
    assert asked == [] and len(shopping.calls) == searches  # AI 도 새 검색도 부르지 않는다


def test_unseen_product_compare_is_not_taken(sqlite_db, shopping):
    shopping.items = ITEMS
    svc = ChatService(sqlite_db, shopping=shopping)
    first = svc.handle(None, message="훈제연어 추천해 줘")
    assert svc.handle(first["session_id"], message="고등어 상품 비교")["stage"] != "product_compare"
