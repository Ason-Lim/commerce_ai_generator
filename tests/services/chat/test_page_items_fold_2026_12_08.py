"""2026-12-08 사용자 결정 '접어서 보여 주기' — 같은 상품 페이지로 묶인 판매 항목을 카드 안 접힌 목록으로.

* 화면 카드에 page_items(구성 표기 원문·가격·지금 카드 여부·/go/…/o/{번호}) — 원문 주소는 내려 보내지 않는다.
* /go/{sid}/k/{key}/o/{번호}: 그 카드에 묶인 항목의 링크로, 카드와 같은 상품 페이지(pageKey)일 때만. 클릭 기록 자리 chat_option.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.chat.service import ChatService, page_item_url, page_items
from app.services.recipe_chat.service import RecipeChat
from app.services.recommendation.deduplication import deduplicate_market_items
from tests.services.chat.conftest import FakeShopping


def _cp(name, price, item_id, page=100):
    return {"product_name": name, "price": price, "platform": "coupang", "mall_name": "쿠팡", "is_coupang": True,
            "product_url": f"https://link.coupang.com/re/AFFSDP?pageKey={page}&itemId={item_id}&vendorItemId=9{item_id}",
            "category_name": "식품"}


def items_of(res):
    return [i for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]


MERGED = deduplicate_market_items([_cp("해표 압착 올리브유, 500ml, 1개", 9860, 1), _cp("해표 압착 올리브유", 6900, 3),
                                   _cp("해표 압착 올리브유, 900ml, 1개", 15900, 2)])


def test_page_items_listed_without_raw_urls():
    card = {"url": MERGED[0]["product_url"], "same_name_options": MERGED[0]["same_name_options"]}
    got = page_items(card, "/go/s1/k/aaaaaaaaaaaa")
    assert [(r["label"], r["price"], r["current"]) for r in got] == [
        (None, 6900, True), ("500ml, 1개", 9860, False), ("900ml, 1개", 15900, False)]
    assert [r["go"] for r in got] == [f"/go/s1/k/aaaaaaaaaaaa/o/{i}" for i in range(3)]
    assert all("coupang" not in str(r) for r in got)
    assert page_items(card, "https://x") is None
    assert page_items({"same_name_options": {"count": 2, "price_min": 1, "price_max": 2}}, "/go/a") is None  # 예전 저장 카드


def test_page_item_url_only_same_page():
    opts = MERGED[0]["same_name_options"]
    card = {"url": MERGED[0]["product_url"], "same_name_options": opts}
    assert "itemId=2" in page_item_url(card, 2)
    assert page_item_url(card, 3) is None and page_item_url(card, -1) is None and page_item_url(None, 0) is None
    bad = {"url": card["url"], "same_name_options": dict(opts, items=[dict(opts["items"][0], url=_cp("x", 1, 9, page=555)["product_url"])])}
    assert page_item_url(bad, 0) is None                       # 다른 상품 페이지로는 보내지 않음
    js = {"url": card["url"], "same_name_options": dict(opts, items=[dict(opts["items"][0], url="javascript:alert(1)")])}
    assert page_item_url(js, 0) is None


def test_chat_card_carries_page_items_and_route_redirects(sqlite_db, monkeypatch):
    from app.api import chat_routes
    from app.main import app

    svc = ChatService(sqlite_db, shopping=FakeShopping(items=MERGED), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="올리브유")
    card = items_of(res)[0]
    assert card["weight_note"]["kind"] == "options" and "same_name_options" not in card
    rows = card["page_items"]
    assert len(rows) == 3 and rows[0]["go"] == card["go"] + "/o/0"
    clicks = []
    monkeypatch.setattr(chat_routes, "_redirect", lambda sid, url, section="chat", shown=None, request=None:
                        clicks.append((section, url)) or chat_routes.RedirectResponse(url or "/"))
    app.dependency_overrides[chat_routes.get_chat_service] = lambda: svc
    try:
        c = TestClient(app, follow_redirects=False)
        r = c.get(rows[2]["go"])
        assert r.status_code in (302, 307) and "itemId=2" in r.headers["location"]
        c.get(card["go"] + "/o/9")
    finally:
        app.dependency_overrides.clear()
    assert clicks[0][0] == "chat_option" and clicks[1] == ("chat_option", None)


def test_head_line_is_one_line_with_details_folded():
    """2026-12-08 사용자 결정(GPT 검토 15:26 모바일): 추천 위 설명은 한 줄, 후보 번호별 이유는 '자세히'로."""
    from app.services.chat import blocks as B
    from app.services.chat.service import _head_split

    picked = {"picks": [{"role": "value", "per100g": 175, "weight_g": 20000}, {"role": "alt", "per100g": 190, "weight_g": 20000},
                        {"role": "fast"}],
              "others": [{"per100g": None}, {"per100g": 200, "weight_g": 20000}], "unit": "1kg"}
    short, more = _head_split("절임배추 20kg", 5, 3, picked)
    assert "\n" not in short and "1kg당 가격으로 견주고" in short and "중량이 확인된 3개" in short
    assert "**③ 상품은** 중량 표기가 없어" in more and "포장 크기가 달라" not in more and "1kg당 가격이 추천 상품보다 높아" in more
    assert B.text(short, more=more)["data"]["more"] == more and "more" not in B.text(short)["data"]
    # 덧붙일 이유가 없으면 한 줄만
    plain = {"picks": [{"role": "lowest"}], "others": [{}], "unit": "100g"}
    assert _head_split("소금", 2, 1, plain)[1] is None
