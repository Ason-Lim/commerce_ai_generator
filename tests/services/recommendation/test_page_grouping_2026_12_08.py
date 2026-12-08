"""2026-12-08 '같은 이름 상품 묶기' 검토 (쿠팡 검색 원본 330건 분석 + GPT 검토).

1. 이름이 비슷해도 상품 페이지(pageKey)가 다르면 다른 상품 — 합쳐서 지우지 않는다 (팥앙금↔빙수팥, 홍찰↔백찰옥수수…).
2. 같은 페이지 + 옵션 꼬리(', 340g, 2개')를 뗀 같은 이름이면 한 장으로 묶고, 항목별 가격·꼬리·링크를 남긴다.
3. 꼬리가 있으면 구성을 원문 그대로 가격과 짝짓고(계산 안 함), 없으면 가격 범위 + '판매처에서 확인'.
4. 같은 제목·다른 가격 묶음은 상품명 중량을 대표 가격과 짝짓지 않는다 (100g당 계산 안 함).
5. pageKey 를 못 읽은 쿠팡 항목은 묶지 않는다. 쿠팡 판매자는 확인할 수 없어 비워 둔다.
"""
from __future__ import annotations

from app.services.chat import explain
from app.services.commerce.search import options_line
from app.services.coupang_api import normalize_coupang_product
from app.services.recommendation.deduplication import deduplicate_market_items, option_tail


def _cp(name, price, page, item):
    return {"product_name": name, "price": price, "platform": "coupang", "mall_name": "쿠팡", "is_coupang": True,
            "product_url": f"https://link.coupang.com/re/AFFSDP?pageKey={page}&itemId={item}&vendorItemId=9{item}"}


def names(got):
    return [g["product_name"] for g in got]


def test_similar_names_on_different_pages_are_kept():
    pairs = [
        (_cp("아빠랑 국내산 팥으로 만든 팥앙금 당도50 1kg, 1개, 1kg", 17500, 1, 11),
         _cp("아빠랑 국내산 팥으로 만든 빙수팥 1kg, 1개, 1kg", 17960, 2, 21)),
        (_cp("쫀득 촉촉 냉동 삶은 찰옥수수 홍찰옥수수 특품(중), 20개, 3 kg 내외", 16900, 3, 31),
         _cp("쫀득 촉촉 냉동 삶은 찰옥수수 백찰옥수수 특품(특), 20개, 5kg 내외", 22000, 4, 41)),
        (_cp("[로켓프레시] 브로드카세 저당 통밀 포켓 브레드 1 (냉동)", 8450, 5, 51),
         _cp("[로켓프레시] 브로드카세 저당 호밀통밀 포켓 브레드 1 (냉동)", 7600, 6, 61)),
        (_cp("삼립 정통 크림빵 8개입", 8280, 7, 71), _cp("삼립 정통 크림빵", 10800, 8, 81)),
    ]
    for a, b in pairs:
        got = deduplicate_market_items([a, b])
        assert names(got) == [a["product_name"], b["product_name"]]
        assert all("same_name_options" not in g for g in got)


def test_same_name_on_different_pages_is_not_grouped():
    got = deduplicate_market_items([_cp("곰곰 버터 소금빵", 6460, 1, 11), _cp("곰곰 버터 소금빵", 12530, 2, 21)])
    assert len(got) == 2


def test_missing_page_key_is_not_grouped():
    no_page = dict(_cp("곰곰 버터 소금빵", 6460, 1, 11), product_url="https://link.coupang.com/re/AFFSDP?itemId=11")
    got = deduplicate_market_items([no_page, _cp("곰곰 버터 소금빵", 12530, 1, 21)])
    assert len(got) == 2


def test_same_page_option_tails_are_grouped_and_kept_per_item():
    got = deduplicate_market_items([
        _cp("쫀득 촉촉 냉동 삶은 찰옥수수 홍찰옥수수 특품(중), 20개, 3 kg 내외", 16900, 9, 1),
        _cp("쫀득 촉촉 냉동 삶은 찰옥수수 홍찰옥수수 특품(중), 15개, 2.2kg 내외", 14500, 9, 2)])
    assert len(got) == 1 and got[0]["price"] == 14500
    opts = got[0]["same_name_options"]
    assert opts["rep_option"] == "15개, 2.2kg 내외"
    assert [(r["option"], r["price"]) for r in opts["items"]] == [("15개, 2.2kg 내외", 14500), ("20개, 3 kg 내외", 16900)]
    text = explain.page_options_text(opts)
    assert text == ("같은 상품 페이지의 판매 항목 2개: 15개, 2.2kg 내외 14,500원 · 20개, 3 kg 내외 16,900원 (상품명 표기 그대로)")
    assert "kg" not in text.split("(")[0].replace("2.2kg", "").replace("3 kg", "")   # 총중량을 새로 계산해 넣지 않음


def test_mixed_labels_and_range_only():
    got = deduplicate_market_items([
        _cp("새마원 냉동 정통 인도빵 파라타 400g 패스트리", 8880, 5, 1),
        _cp("새마원 냉동 정통 인도빵 파라타 400g 패스트리", 12880, 5, 2),
        _cp("새마원 냉동 정통 인도빵 파라타 400g 패스트리, 6개, 400g", 26980, 5, 3)])
    assert len(got) == 1 and got[0]["price"] == 8880
    text = explain.page_options_text(got[0]["same_name_options"])
    assert text == ("같은 상품 페이지의 판매 항목 3개: 6개, 400g 26,980원 · 구성 표기 없는 항목 2개 (8,880~12,880원) "
                    "(상품명 표기 그대로)")
    plain = deduplicate_market_items([_cp("랜시 파라타 PLAIN (냉동)", 6500, 4, 1), _cp("랜시 파라타 PLAIN (냉동)", 3500, 4, 2)])
    line = options_line(plain[0])
    assert line["text"].startswith("같은 상품 페이지에서 확인된 판매 항목 2개 · 3,500~6,500원 — 항목별 구성은 판매처에서")
    assert "옵션" not in line["text"] and "판매자" not in line["text"]


def test_same_title_different_prices_do_not_use_title_weight():
    got = deduplicate_market_items([_cp("새마원 냉동 정통 인도빵 파라타 400g", 8880, 5, 1),
                                    _cp("새마원 냉동 정통 인도빵 파라타 400g", 12880, 5, 2)])
    card = {"title": got[0]["product_name"], "price": got[0]["price"], "same_name_options": got[0]["same_name_options"]}
    out = explain.enrich(card, got[0])
    assert out["weight_g"] is None and out["per100g"] is None and out["weight_source"] == "page_options_unclear"
    assert out["weight_note"]["kind"] == "options"
    # 꼬리 있는 항목이 섞여도 대표(가장 싼 항목)에 꼬리가 없으면 대표 가격의 구성은 모른다
    tailed = deduplicate_market_items([_cp("투파얀 통밀 피타브레드 6개입, 340g, 2개", 14510, 6, 1),
                                       _cp("투파얀 통밀 피타브레드 6개입", 10250, 6, 2)])
    assert tailed[0]["price"] == 10250 and tailed[0]["same_name_options"]["rep_option"] is None


def test_option_tail_keeps_thousands_and_words():
    assert option_tail("쿠키 1,000g") == ("쿠키 1,000g", None)
    assert option_tail("마그피아 자석 멀티포켓 정리함, 투명, 4개") == ("마그피아 자석 멀티포켓 정리함, 투명", "4개")
    assert option_tail("곰곰 버터 소금빵") == ("곰곰 버터 소금빵", None)


def test_coupang_seller_is_not_claimed():
    item = normalize_coupang_product({"productName": "x", "productId": 1, "productPrice": 1000})
    assert item["mall_name"] == "쿠팡" and item["seller_name"] is None
