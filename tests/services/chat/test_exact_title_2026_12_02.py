"""상품명 그대로 검색 (2026-12-02 사용자).

판매처 API 점검에 나온 상품 '[도착일지정가능] 제철 제주 방어 대방어 특대방어 필렛, 1개, 제주대방어 5Kg 한마리'를
대화에 그대로 넣었더니 그 상품이 보이지 않았다 — 상품명 속 '5Kg'를 손님이 말한 양으로 읽어 '말씀하신 5kg 상품은
추천 후보에 없어요', 같은 상품은 '대용량'이라 맨 뒤. 붙여 넣은 상품명과 같은 상품은 맨 앞 '찾으신 상품'.
"""

from __future__ import annotations

from app.services.chat import explain
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat

TITLE = "[도착일지정가능] 제철 제주 방어 대방어 특대방어 필렛, 1개, 제주대방어 5Kg 한마리"
ASK = "제철 제주 방어 대방어 특대방어 필렛, 1개, 제주대방어 5Kg 한마리"


def _it(name, price, n):
    return {"product_name": name, "price": price, "product_url": f"https://www.coupang.com/vp/products/{n}?itemId={n}",
            "platform_name": "coupang", "is_coupang": True}


BASE = [_it("[도착일지정가능] 제철 제주 방어 대방어 특대방어 필렛", 79900, 1),
        _it("통영 제철 활어 중방어 대방어회 필렛 횟감, 3개, 500g", 73700, 2)]


class Shop:
    """처음 검색(잘린 검색어)에는 5kg 상품이 없고, 상품명 전체로 찾으면 나온다."""

    def __init__(self, first_has_it: bool):
        self.first_has_it, self.calls = first_has_it, []

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        items = list(BASE)
        if self.first_has_it or "5Kg" in query:
            items.insert(0, _it(TITLE, 149000, 3))
        return {"items": items, "summary": "ok"}


class NLU:
    def parse(self, text):
        return {"action_intent": "shopping"}


def _svc(db, shop):
    return ChatService(db, shopping=shop, nlu_loader=lambda: NLU(), recipe_chat=RecipeChat(statement_factory=str),
                       food_tips=lambda t: {"tips": []})


def _cards(res):
    out = []
    for b in res["blocks"]:
        if b["type"] == "product_list":
            out += b["data"].get("items") or b["data"].get("products") or []
    return out


def _text(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def test_exact_title_rules():
    assert explain.exact_title(ASK, TITLE)
    assert explain.exact_title(TITLE, TITLE)
    assert not explain.exact_title("대방어", TITLE)                         # 짧은 말은 일치로 보지 않음
    assert not explain.exact_title(ASK, "[도착일지정가능] 제철 제주 방어 대방어 특대방어 필렛")   # 옵션 꼬리가 많이 다름
    assert explain.looks_like_title(ASK) and explain.looks_like_title(TITLE)
    assert not explain.looks_like_title("제주 대방어 5kg 추천해 줘")
    assert explain.pasted_title(ASK) and not explain.pasted_title("명절 선물 부모님 홍삼 정과 세트 오만원대 고급형")


def test_choose_puts_exact_first_without_amount_or_bulk_rules():
    cards = [explain.enrich({"key": f"k{i}", "title": it["product_name"], "price": it["price"], "mall": "쿠팡"}, it)
             for i, it in enumerate([_it(TITLE, 149000, 3)] + BASE)]
    got = explain.choose(cards, ask=ASK)
    top = got["picks"][0]
    assert top["title"] == TITLE and top["role"] == "exact" and top["role_label"] == "찾으신 상품"
    assert got["amount_miss"] is None and got["bulk_held"] == 0


def test_chat_shows_exact_product_first(sqlite_db):
    res = _svc(sqlite_db, Shop(first_has_it=True)).handle(None, message=ASK)
    cards = _cards(res)
    assert cards and cards[0]["title"] == TITLE
    text = _text(res)
    assert "말씀하신 5kg" not in text and "업소·대가족용" not in text


def test_chat_refetches_full_title_when_cut_query_misses_it(sqlite_db):
    shop = Shop(first_has_it=False)
    res = _svc(sqlite_db, shop).handle(None, message=ASK)
    assert len(shop.calls) == 2 and "5Kg" in shop.calls[1]                    # 잘린 검색어 → 상품명 전체로 한 번 더
    assert _cards(res)[0]["title"] == TITLE


def test_plain_question_does_not_refetch(sqlite_db):
    shop = Shop(first_has_it=False)
    _svc(sqlite_db, shop).handle(None, message="제주 대방어 추천해 줘")
    assert len(shop.calls) == 1


def test_long_plain_sentence_does_not_refetch(sqlite_db):
    """질문 말투 없는 긴 문장이어도 붙여 넣은 상품명 꼴(태그·쉼표 옵션)이 아니면 쿠팡을 다시 부르지 않는다."""
    shop = Shop(first_has_it=False)
    _svc(sqlite_db, shop).handle(None, message="제철 제주 방어 대방어 특대방어 필렛 제주대방어 한마리 손질")
    assert len(shop.calls) == 1
