"""해물파전 6문장 다시 시험 (2026-12-10 사용자 PDF '왜 이 상품을 추천했어?' · GPT 검토).

① '함께'를 검색어로 쓰지 않음 ② 지난 김장 조건을 해물파전에 쓰지 않음 ③ 조리용 오징어(간식 빼기) ④ '왜 추천했어?' 다시 확인.
"""

from __future__ import annotations

import json

from app.services.chat import dish_ctx as D, product_kind as pk


def flat(x):
    return json.dumps(x, ensure_ascii=False)


def _it(title, price, i):
    return {
        "product_name": title,
        "price": price,
        "product_url": f"https://shop.example.com/{i}",
        "platform_name": "coupang",
    }


BUCHIM = [
    _it(t, 5000 + i * 500, i)
    for i, t in enumerate(
        [
            "베트남 미코 봇반세오 부침가루 라이스 팬케이크 믹스, 500g",
            "오뚜기 부침가루, 1kg",
            "백설 부침가루, 1kg",
            "곰표 부침가루, 1kg",
        ]
    )
]
SQUID = [
    _it(t, 9000 + i * 700, 10 + i)
    for i, t in enumerate(
        [
            "대천해 손질 통오징어 2미 급냉 (240g), 1개",
            "한양식품 꽃보다오징어 숏바디",
            "진짜 마른오징어! 리얼오징어스틱, 300g",
            "손질통오징어 링채 (냉동), 500g",
            "국내산 손질 통 오징어 (냉동), 400g",
        ]
    )
]


def test_units():
    assert D.related_ask("함께 준비하면 좋은 재료도 보여줘.") and D.related_ask("함께 보면 좋은 상품 다시 보여줘.")
    assert not D.related_ask("함께산지 방어회 추천해 줘")
    assert D.function_only("함께") and not D.function_only("함께산지 방어회")
    assert D.have_items("쪽파랑 식용유는 집에 있어.") == ["쪽파", "식용유"]
    assert D.exclude_only("새우는 빼고 오징어만 넣을래.") == {"exclude": ["새우"], "only": ["오징어"]}
    assert D.find("집에서 해물파전 만들려고 해") == "해물파전"
    g = pk.split_squid([{"title": t["product_name"]} for t in SQUID])
    assert len(g["snack"]) == 2 and all("오징어" in c["title"] for c in g["keep"])
    from app.services.chat import explain

    assert explain.is_frozen("손질 통오징어 2미 급냉 (240g)")


def test_six_sentences(make_service, shopping):
    svc = make_service()
    shopping.items = [_it("김장용 절임배추 20kg", 39000, 99)]
    res = svc.handle(None, message="절임배추 20kg 사서 전라도식으로 김장하려고 해.")
    sid = res["session_id"]

    shopping.items = BUCHIM
    r1 = svc.handle(sid, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")
    b1 = flat(r1["blocks"])
    assert "김장" in b1 and "보관" in b1  # 지난 김장은 보관했다고 밝힘
    assert "반세오" not in flat([b for b in r1["blocks"] if b.get("type") == "product_list" and not (b["data"].get("title") or "").startswith("다른 스타일")])

    n = len(shopping.calls)
    r2 = svc.handle(sid, message="함께 준비하면 좋은 재료도 보여줘.")
    b2 = flat(r2["blocks"])
    assert r2["stage"] == "dish_related" and len(shopping.calls) == n  # '함께'로 검색하지 않음
    card2 = next(b["data"] for b in r2["blocks"] if b["type"] == "ingredient_actions")
    assert {r["name"]: r["state"] for r in card2["rows"]}["쪽파"] == "open"  # 말하기 전엔 '있음'이 아님
    assert "오징어" in b2 and "상품 보기" in b2 and "반쎄오" in b2 and not card2["status"]

    r3 = svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    b3 = flat(r3["blocks"])
    assert r3["stage"] == "dish_have" and "해물파전" in b3 and "절임배추" not in b3 and "전라도" not in b3

    shopping.items = SQUID
    r4 = svc.handle(sid, message="새우는 빼고 오징어만 넣을래.")
    b4 = flat(r4["blocks"])
    assert shopping.calls[-1][0].startswith("오징어")
    lists = flat([b for b in r4["blocks"] if b.get("type") == "product_list"])
    assert "스틱" not in lists and "숏바디" not in lists and "조리용" in b4 and "새우" in b4

    n = len(shopping.calls)
    r5 = svc.handle(sid, message="함께 보면 좋은 상품 다시 보여줘.")
    b5 = flat(r5["blocks"])
    assert r5["stage"] == "dish_related" and len(shopping.calls) == n
    card5 = next(b["data"] for b in r5["blocks"] if b["type"] == "ingredient_actions")
    st = {g["label"]: g["items"] for g in card5["status"]}
    assert st["뺌"] == ["새우"] and "쪽파" in st["양 확인"] and "식용유" in st["양 확인"] and st["해물은"] == ["오징어만"]
    assert card5["summary"] == "양 확인 2 · 뺌 1"


def test_why_rechecks_unrelated_card(make_service, shopping):
    svc = make_service()
    shopping.items = BUCHIM
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    state, rev, _ = svc._load(sid)
    state = dict(
        state,
        last_items=[
            {"rank": 1, "url": "https://x/1", "title": "당일발송 제주 자연산 방어회 필렛", "mall": "쿠팡", "key": "k9"}
        ],
    )
    svc._commit(sid, state, rev, [], True)
    r = svc.handle(sid, message="왜 이 상품을 추천했어?")
    b = flat(r["blocks"])
    assert "잘못 추천했어요" in b and "해물파전" in b and "방어회" in b


def test_related_without_dish_asks():
    from app.services.chat import service as S

    svc = S.ChatService.__new__(S.ChatService)
    svc._try_commit = lambda *a: None
    out = svc._dish_related_turn("sid", "함께 준비하면 좋은 재료도 보여줘", None, {"turns": []}, 0, False)
    assert "어떤 요리" in flat(out)
