"""2026-12-12 화면 개편 ② 상품 카드 — 대용량은 따로 접기 · 용량 미확인 상품은 '최저'로 앞세우지 않기 (GPT 검토 반영)."""

from app.services.chat import explain
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping


def _card(k, t, p):
    return explain.enrich({"key": k, "title": t, "price": p}, {"product_name": t, "price": p})


def test_few_bulk_are_held_even_when_rest_sizes_unknown():
    cards = [
        _card("a", "백설 바삭 부침가루", 3910),
        _card("b", "곰표 노릇노릇 부침가루", 15860),
        _card("c", "오뚜기 부침가루", 4500),
        _card("d", "백설 부침가루 1kg x 10봉", 42000),
    ]
    got = explain.choose(cards, ask="부침가루")
    assert "백설 부침가루 1kg x 10봉" not in {p["title"] for p in got["picks"]} and got["bulk_held"] == 1
    bulk = [c for c in got["others"] if c.get("bulk")]
    assert [c["title"] for c in bulk] == ["백설 부침가루 1kg x 10봉"] and got["others"][-1]["title"] == bulk[0]["title"]


def test_many_bulk_stay_compared():
    """절임배추 20kg처럼 그 크기가 보통이면(대용량이 절반 이상) 예전처럼 함께 견준다."""
    cards = [
        _card("a", "해남 절임배추 20kg 국내산", 34880),
        _card("b", "해남 땅끝산들 절임배추", 35900),
        _card("c", "해남외갓집 절임배추, 20kg, 1박스", 35500),
    ]
    got = explain.choose(cards, ask="절임배추")
    assert got["bulk_held"] == 0 and not any(c.get("bulk") for c in got["others"])


def test_unsized_lowest_is_not_called_lowest():
    got = explain.choose(
        [_card("a", "휘태커스 초콜릿 선물", 12000), _card("b", "휘태커스 초콜릿 세트", 9000)], ask="휘태커스 초콜릿"
    )
    p = got["picks"][0]
    assert p["role"] == "lowest" and p["role_label"] == "표시 가격 · 용량 미확인" and "최저" not in p["role_label"]
    assert "더 경제적인지는 비교하지 못했어요" in p["why"][0]["text"]


def test_sized_lowest_keeps_plain_label():
    got = explain.choose([_card("a", "올리브유 1L", 12000), _card("b", "올리브유 특가", 15000)], ask="올리브유")
    p = next(p for p in got["picks"] if p["title"] == "올리브유 1L")
    assert p["role"] == "lowest" and p["role_label"] == "표시가 최저"


def test_chat_bulk_list_is_collapsed_and_named(sqlite_db):
    items = [
        {"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
        for i, (t, p) in enumerate(
            [
                ("백설 바삭 부침가루", 3910),
                ("곰표 노릇노릇 부침가루", 15860),
                ("오뚜기 부침가루", 4500),
                ("백설 부침가루 1kg x 10봉", 42000),
            ]
        )
    ]
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=items), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="부침가루")
    lists = [b["data"] for b in res["blocks"] if b["type"] == "product_list"]
    bulk = [d for d in lists if (d.get("title") or "").startswith("대용량")]
    assert len(bulk) == 1 and bulk[0].get("collapsed") and bulk[0]["title"].endswith("대용량 보기")
    assert [i["title"] for i in bulk[0]["items"]] == ["백설 부침가루 1kg x 10봉"]
    assert all("10봉" not in i["title"] for d in lists if d is not bulk[0] for i in d["items"])
    assert "아래 '대용량 보기'에 따로 두었어요" in str(res["blocks"])
