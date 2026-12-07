"""2026-12-06 사용자: 피자 관련 상품을 물으면 반죽용 밀가루(백설 강력분 · 카푸토 피제리아/쿠오코)를 함께, 카푸토는 순위와 상관없이,
해외 직구 칸도 함께."""
from app.services.chat import pizza_flour as P
from app.services.chat.service import ChatService
from app.services.direct_buy import items as I


def test_pizza_questions_only():
    assert P.wanted("피자치즈 추천해 줘") and P.wanted("냉동피자 추천") and P.wanted("피자 도우 뭐 사?")
    assert not P.wanted("피자 맛집 알려줘") and not P.wanted("파스타 면 추천")


def test_italian_flour_direct_buy_item():
    it = I.match("카푸토 밀가루", "카푸토 밀가루")
    assert it is not None and it.key == "italian_flour" and it.status == "caution" and it.featured
    assert I.match("밀가루", "밀가루") is None                    # 국내 밀가루 검색에는 직구 칸을 붙이지 않음
    assert I.query_for(it, P.DIRECT_TERM) == it.query             # 브랜드(featured) 칸이 유지되는 검색어


class _Fake:
    def _fetch(self, q, sid, priority):
        titles = {"강력밀가루 1kg": ["곰표 강력분 1kg", "백설 강력밀가루 1kg", "백설 박력밀가루 1kg", "곰표 부침가루"],
                  "카푸토 피제리아 밀가루": ["카푸토 피제리아 00 밀가루 1kg", "카푸토 쿠오코 1kg"],
                  "카푸토 쿠오코 밀가루": ["카푸토 쿠오코 밀가루 1kg"],
                  "이탈리아 티포 00 밀가루": ["5 스타지오니 티포 00 밀가루 1kg", "카푸토 피제리아 00 밀가루 1kg", "이탈리아 쌀가루 00"]}[q]
        return [{"title": t, "url": "u-" + t, "key": f"k{n}{len(q)}", "rank": 0} for n, t in enumerate(titles)]


def test_flour_section_is_separate_from_ranking():
    main = [{"rank": 1, "url": "x", "title": "모짜렐라 피자치즈", "key": "a"}]
    blocks: list = []
    state, items = ChatService._pizza_flour(_Fake(), "s", "피자치즈 추천", "피자치즈", blocks, {}, main)
    lists = [b for b in blocks if b["type"] == "product_list"]
    names = [i["title"] for b in lists for i in b["data"]["items"]]
    # 2026-12-07: 같은 종류(강력분)면 곰표도 — 백설 먼저 · 박력분·부침가루는 빼고 · 카푸토 외 00 밀가루도 한 칸
    assert names == ["백설 강력밀가루 1kg", "곰표 강력분 1kg", "카푸토 피제리아 00 밀가루 1kg", "카푸토 쿠오코 밀가루 1kg",
                     "5 스타지오니 티포 00 밀가루 1kg"]
    assert items[0]["title"] == "모짜렐라 피자치즈" and [i["rank"] for i in items] == [1, 2, 3, 4, 5, 6]
    assert any(b["type"] == "direct_buy" and b["data"]["key"] == "italian_flour" for b in blocks)


def test_no_section_for_other_questions():
    blocks: list = []
    state, items = ChatService._pizza_flour(_Fake(), "s", "파스타 면 추천", "파스타 면", blocks, {}, [])
    assert blocks == [] and items == []
