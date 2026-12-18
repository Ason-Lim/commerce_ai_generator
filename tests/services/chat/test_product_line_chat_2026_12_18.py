"""2026-12-18 사용자 PDF('비요뜨 초코링') — 쇼핑 차례 전체: 본품끼리만 견주고 다른 형태·맛·회사 상품은 관계 칸으로."""

from __future__ import annotations

import json

from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat

LOOPS = "독일산 초코리치 리얼 초코룹스 밀크초코 600g, 600g, 1개"
LUKT_SET = "룩트 아이슬란딕 요거트 마일드 100g + 허니스틱 15g + 초코 클러스터 25g, 140g, 1세트"
LUKT_GRANOLA = "룩트 초코 클러스터 그래놀라, 25g, 2개"
TOPPING = "서울우유 비요뜨 초코링 토핑, 150g, 1개"
CUP = "서울우유 비요뜨 초코링 138g, 12개"
CUP4 = "서울우유 비요뜨 초코링 요거트 138g x 4개"
CRUNCH = "서울우유 비요뜨 크런치볼 138g, 8개"


def _it(title, price, n):
    return {
        "product_name": title,
        "price": price,
        "product_url": f"https://shop.example.com/{n}",
        "platform_name": "coupang",
        "is_coupang": True,
    }


class Shop:
    def __init__(self, items):
        self.items, self.calls = items, []

    def __call__(self, q, priority=None, sid=None):
        self.calls.append(q)
        return {"items": [dict(i) for i in self.items]}


SID = "00000000-0000-4000-8000-000000001218"


def _lists(res):
    return [
        (b["data"].get("title"), [i["title"] for i in b["data"]["items"]])
        for b in res["blocks"]
        if b["type"] == "product_list"
    ]


def test_chat_pdf_case(sqlite_db):
    # 다른 회사 초코룹스가 100g당 가장 싸다 — 예전에는 1등이었다
    items = [
        _it(LOOPS, 20900, 1),
        _it(LUKT_SET, 5900, 2),
        _it(LUKT_GRANOLA, 6400, 3),
        _it(TOPPING, 8870, 4),
        _it(CUP, 15900, 5),
        _it(CUP4, 6900, 6),
        _it(CRUNCH, 11900, 7),
    ]
    s = ChatService(
        sqlite_db, shopping=Shop(items), recipe_chat=RecipeChat(statement_factory=str), keyword_extractor=None
    )
    r = s.handle(SID, message="비요뜨 초코링 추천해 줘")
    got = _lists(r)
    shown = [t for _, ts in got for t in ts]
    first_titles = got[0][1]
    assert set(first_titles) <= {CUP, CUP4}, got
    by_title = {title: ts for title, ts in got}
    assert by_title.get("같은 비요뜨, 다른 형태 (토핑만) 1개") == [TOPPING]
    assert by_title.get("비요뜨 다른 맛·묶음 1개") == [CRUNCH]
    assert sorted(by_title.get("비요뜨가 아닌 비슷한 상품 3개") or []) == sorted([LOOPS, LUKT_SET, LUKT_GRANOLA])
    assert all(t in shown for t, *_ in [(i["product_name"],) for i in items])  # 버리지 않는다
    blob = json.dumps(r["blocks"], ensure_ascii=False)
    assert "끼리만 견줬어요" in blob
    chips = [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "비요뜨 크런치볼 추천해 줘" in chips
    assert "related_note" not in blob and "related_rel" not in blob


def test_chat_unrelated_query_unchanged(sqlite_db):
    items = [_it("매일바이오 그릭요거트 플레인 450g", 5900, 1), _it("풀무원 그릭요거트 400g", 6900, 2)]
    s = ChatService(
        sqlite_db, shopping=Shop(items), recipe_chat=RecipeChat(statement_factory=str), keyword_extractor=None
    )
    r = s.handle(SID, message="그릭요거트 추천해 줘")
    assert not any("비슷한 상품" in (t or "") for t, _ in _lists(r))
