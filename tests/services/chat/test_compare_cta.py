"""2026-11-09 A안 — 상품 목록 끝 비교 카드: 레시피 재료 구매뿐 아니라 일반 상품 추천에도."""
from __future__ import annotations

from app.services.chat import explain, product_compare
from app.services.chat.service import ChatService


def card(key, title, price, rank):
    return {"key": key, "rank": rank, "title": title, "price": price, "shipping_fee": 0, "total": price,
            "affiliate": True, "affiliate_program": "쿠팡 파트너스", "url": f"https://shop.example.com/{key}",
            "role": None, "role_label": None, "why": [], "reason": ""}


def test_result_blocks_end_with_the_compare_card(sqlite_db, shopping):
    svc = ChatService(sqlite_db, shopping=shopping)
    picks = [card("a" * 12, "휘태커스 초콜릿 블록 코코넛 250g", 15800, 1),
             card("b" * 12, "휘태커스 베리 앤 비스킷 250g", 16300, 2)]
    others = [card("c" * 12, "휘태커스 초콜릿 젤리팁", 16330, 3)]
    blocks = svc._result_blocks("s" * 8, "휘태커스초콜릿", {"picks": picks, "others": others, "budget_miss": False},
                                None, 9)
    types = [b["type"] for b in blocks]
    i = types.index("compare_cta")
    assert i > max(n for n, t in enumerate(types) if t == "product_list")
    assert blocks[i]["data"] == {"label": "휘태커스초콜릿 상품 3개, 한눈에 비교하기", "sub": "가격 · 100g당 가격",
                                 "send": "휘태커스초콜릿 상품 비교"}


def test_partner_products_are_kept_for_links_but_not_compared():
    seen = {"query": "한우", "at": "11/09 14:00", "cards": [
        card("a" * 12, "한우 등심 300g", 30000, 1), card("b" * 12, "한우 채끝 300g", 33000, 2),
        dict(card("c" * 12, "업체 한우 300g", 28000, 3), partner="미트프렌즈")]}
    data = product_compare.build("한우", seen, None, lambda c: f"/go/s/k/{c['key']}")
    assert [r["title"] for r in data["rows"]] == ["한우 등심 300g", "한우 채끝 300g"]


def test_shopping_answer_then_compare(sqlite_db, shopping):
    """맥에서 실행 (일반 상품 검색 경로는 pydantic 필요)."""
    shopping.items = [{"product_name": "휘태커스 초콜릿 블록 코코넛 250g", "price": 15800, "shipping_fee": 0,
                       "is_coupang": True, "product_url": "https://shop.example.com/1"},
                      {"product_name": "휘태커스 베리 앤 비스킷 250g", "price": 16300, "shipping_fee": 0,
                       "is_coupang": True, "product_url": "https://shop.example.com/2"}]
    svc = ChatService(sqlite_db, shopping=shopping)
    res = svc.handle(None, message="휘태커스초콜릿 추천해 줘")
    cta = next(b for b in res["blocks"] if b["type"] == "compare_cta")
    res = svc.handle(res["session_id"], message=cta["data"]["send"])
    assert res["stage"] == "product_compare"
    assert any(b["type"] == "product_compare" for b in res["blocks"])


def test_dish_chips_only_follow_a_compare_of_that_dish_ingredient(sqlite_db, shopping):
    """굴전·굴국밥 다음에 휘태커스초콜릿을 비교해도 '굴전 만드는 법'이 붙지 않는다."""
    from app.services.chat import saved as saved_mod

    svc = ChatService(sqlite_db, shopping=shopping)
    state = {"dish_purchase": {"dishes": ["굴전", "굴국밥"], "ingredient": "굴",
                               "need": {"name": "굴", "amount": "440", "unit": "g", "display": "440g", "basis": "각 2인분"}}}
    choc = [card("a" * 12, "휘태커스 초콜릿 블록 코코넛 250g", 15800, 1), card("b" * 12, "휘태커스 베리 앤 비스킷 250g", 16300, 2)]
    oyster = [card("c" * 12, "통영 생굴 1kg", 13350, 1), card("d" * 12, "통영 깐굴 500g", 9000, 2)]
    state = saved_mod.push_seen(saved_mod.push_seen(state, "굴", oyster), "휘태커스초콜릿", choc)
    chips = lambda res: [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]  # noqa: E731
    sid = "1" * 8 + "-1111-4111-8111-" + "1" * 12
    res = svc._compare_shown_turn(sid, "휘태커스초콜릿", state["seen"][-1], state, 0, False, "휘태커스초콜릿 상품 비교")
    assert chips(res) == []
    res = svc._compare_shown_turn(sid, "굴", state["seen"][0], state, 0, False, "굴 상품 비교")
    assert chips(res) == ["굴전 만드는 법", "굴국밥 만드는 법"]


def test_fish_fillet_is_not_read_as_beef_tenderloin():
    """2026-12-28: '훈제연어필레'의 필레를 소고기 안심으로 읽어 연어 비교 표에 부위·등급 칸이 생겼다."""
    for title in ("다원 훈제연어필레(통) 1200g~1300g 사이", "노르웨이 생연어 스테이크 200g", "대방어 필레 1kg"):
        assert product_compare.meat_info(title) is None, title
    assert product_compare.meat_info("미국산 소고기 안심 필레 미뇽 200g")["cut"] == "안심"
    assert product_compare.meat_info("한우 채끝 스테이크 200g")["form"] == "원육"


def test_compare_table_reads_the_same_weight_as_the_card():
    """2026-12-28 사용자: 추천 카드에는 300g · 9,300원인데 비교표에는 '용량 미확인'으로 나왔다."""
    titles = [
        ("프리미엄 훈제연어 슬라이스 100g 3팩 총300g 개별포장 샐러드 초밥용, 3개, 100g내외", 27900),
        ("다원 훈제연어필레(통) 1200g~1300g 사이", 32000),
        ("훈제연어 500g 1kg 중 택1", 20000),
    ]
    seen = {"query": "훈제연어", "at": "12/28 12:17", "cards": [card(c * 12, t, p, i) for i, (c, (t, p)) in enumerate(zip("abc", titles), 1)]}
    rows = product_compare.build("훈제연어", seen, None, lambda c: f"/go/s/k/{c['key']}")["rows"]
    assert (rows[0]["pack"], rows[0]["per100g"]) == ("100g×3 (총 300g)", 9300)
    assert [r["pack"] for r in rows[1:]] == [None, None]  # 옵션이 여러 개면 여전히 정하지 않는다


def test_unclear_amounts_have_no_unit_price():
    """2026-12-28 사용자 '100g당 가격 문제': 낱개인지 전체인지 모르는 중량을 곱해 비교표에서만 싸게 나왔다 — 카드와 같은 값만 쓴다."""
    titles = [
        ("만두 500g 10개입", None, None),
        ("찰옥수수 특품(중), 15개, 2.2kg 내외", None, None),
        ("냉동 벌집삼겹살500gX10팩 총 5kg", "500g×10 (총 5kg)", 200),
        ("필라델피아 크림치즈, 190g, 1개입, 2개", "190g×2 (총 380g)", 2632),
        ("제로 크래커 1키로 무설탕 당류0g", "1kg", 1000),
        ("삼립 단팥호빵 380g 4개입", "380g", 2632),
    ]
    cards = [explain.enrich(card(str(i) * 12, t, 10000, i), {}) for i, (t, _p, _u) in enumerate(titles, 1)]
    data = product_compare.build("간식", {"query": "간식", "at": "", "cards": cards}, None, lambda c: "/go")
    assert [(r["pack"], r["per100g"]) for r in data["rows"]] == [(p, u) for _t, p, u in titles]
    assert [r["per100g"] for r in data["rows"]] == [c["per100g"] for c in cards]  # 추천 카드와 같은 값
    assert any("낱개인지 전체인지" in n and "2개" in n for n in data["notes"])
    assert not any("제목에 용량이 없는" in n for n in data["notes"])


def test_same_page_items_have_no_unit_price_in_table():
    opts = {"basis": "page", "count": 2, "price_min": 8880, "price_max": 12880, "items": []}
    cards = [dict(card("a" * 12, "파라타 400g", 8880, 1), same_name_options=opts), card("b" * 12, "난 400g", 9000, 2)]
    rows = product_compare.build("난", {"query": "난", "at": "", "cards": cards}, None, lambda c: "/go")["rows"]
    assert (rows[0]["pack"], rows[0]["per100g"], rows[0]["weight_note"]["kind"]) == (None, None, "options")
    assert rows[1]["per100g"] == 2250
