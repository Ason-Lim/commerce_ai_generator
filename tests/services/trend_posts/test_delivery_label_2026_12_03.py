"""2026-12-03 사용자: 상품 표에 배송 종류 구분 — 로켓배송·판매자로켓(같은 기준) · 로켓프레시 · 판매자 배송(배송비 안내)."""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.trend_posts import draft, frame, render
from app.services.trend_posts.model import Post, PostProduct

NOW = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)
SEEN = "2026-12-03T08:00:00+00:00"


def test_kinds():
    assert frame.delivery_kind("[로켓프레시] 랜시 파라타 PLAIN (냉동)", True) == "rocket_fresh"
    assert frame.delivery_kind("파라타 (냉동)", True) == "rocket"
    assert frame.delivery_kind("S.N. FOOD 파라타 1.6KG/20장", False) == "seller"
    assert frame.delivery_kind("파라타", None) is None


def test_labels():
    assert frame.delivery_label("파라타", True) == ("로켓배송", frame.ROCKET_FREE_RULE)
    assert "19,800원" in frame.ROCKET_FREE_RULE and "와우" in frame.ROCKET_FREE_RULE
    assert frame.delivery_label("[로켓프레시] 랜시 파라타", True)[0] == "로켓프레시"
    assert frame.delivery_label("파라타", False) == ("판매자 배송", "배송비가 추가될 수 있어요 (판매 페이지에서 확인)")
    assert frame.delivery_label("파라타", False, True)[1].startswith("무료배송 표시")
    assert frame.delivery_label("파라타", False, False, 3000, "12/3 17시") == ("판매자 배송", "배송비 3,000원 (12/3 17시 확인)")


def test_products_keep_shipping_flags_from_search():
    res = {"items": [{"section": "picks", "product": {"title": "S.N. FOOD 파라타 1.6KG/20장"},
                      "offer": {"platform": "쿠팡", "product_url": "https://link.coupang.com/a/x", "price_krw": 10060,
                                "link_type": "affiliate", "rocket": False, "free_shipping": False, "shipping_krw": 3000,
                                "seen_at": SEEN}}]}
    p = draft.products_from_result(res, NOW, "파라타")[0]
    assert p.free_shipping is False and p.shipping_krw == 3000 and p.rocket is False


def test_table_shows_kind_and_fee_note():
    prods = [PostProduct(title="S.N. FOOD 파라타 1.6KG/20장", url="https://link.coupang.com/a/x", price_krw=10060,
                         price_checked_at=SEEN, rocket=False),
             PostProduct(title="파라타 (냉동)", url="https://link.coupang.com/a/y", price_krw=9000, price_checked_at=SEEN,
                         rocket=True)]
    post = Post(id="2026-12-02-파라타", topic="파라타", title="파라타", products=prods, format="report",
                created_at=SEEN, updated_at=SEEN)
    html = render.post_page(post, NOW)
    assert "판매자 배송" in html and "배송비가 추가될 수 있어요" in html
    assert "로켓배송" in html and "19,800원 이상 무료" in html
