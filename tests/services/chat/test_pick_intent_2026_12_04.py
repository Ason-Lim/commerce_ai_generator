"""2026-12-04 사용자: 음식 이름만 와도 상품 추천이 먼저 — 뜨는 식품이면 데이터에 맞는 첫 문장, 만드는 법·재료·연관 상품은 칩으로."""
from __future__ import annotations

from app.services.chat import service as S
from app.services.chat import trend_lead as TL
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from app.services.trend_posts.model import Post, PostProduct
from tests.services.chat.conftest import FakeShopping

TS = "2026-12-03T00:00:00+00:00"
ITEMS = [{"product_name": "냉동 파라타 400g, 6개, 400g", "price": 26980, "product_url": "https://link.coupang.com/a/1",
          "platform_name": "coupang"},
         {"product_name": "랜시 파라타 PLAIN (냉동)", "price": 6500, "product_url": "https://link.coupang.com/a/2",
          "platform_name": "coupang"}]
POST = Post(id="2026-12-02-파라타", topic="파라타", title="[광고] 냉동 파라타로 집에서 호떡", format="report",
            status="approved", created_at=TS, updated_at=TS, approved_at=TS,
            summary_lines=["냉동 파라타로 반죽 없이 호떡을 만드는 방법이 SNS에서 퍼진 가운데 '파라타' 검색이 늘었어요."],
            data_events=["12월 1일 레이디경향 보도: 냉동 파라타 호떡 (출처: https://lady.khan.co.kr/a)"],
            products=[PostProduct(title="냉동 파라타", url="https://link.coupang.com/a/1"),
                      PostProduct(title="기버터 500g", url="https://link.coupang.com/a/3", pairing="기버터"),
                      PostProduct(title="통밀가루 1kg", url="https://link.coupang.com/a/4", pairing="통밀가루")])
ITEM = {"keyword": "장어캔", "status": "surging", "ratio_recent": 75.8, "onset": "2026-12-01",
        "rank_trend": {"status": "ok", "first": {"rank": 300}, "last": {"rank": 120}}}
REPORT = {"data_until": "2026-12-03", "generated_at": TS,
          "items": [ITEM, {"keyword": "파라타", "status": "surging", "ratio_recent": 4.9, "onset": "2026-11-25"}]}


def _svc(sqlite_db, posts=(POST,)):
    return ChatService(sqlite_db, shopping=FakeShopping(items=ITEMS), recipe_chat=RecipeChat(statement_factory=str),
                       trend_report=lambda: REPORT, trend_posts=lambda: list(posts))


def test_bare_name_rule():
    assert S.bare_food_name("파라타") == "파라타" and S.bare_food_name("냉동 파라타.") == "냉동 파라타"
    for t in ("파라타 만드는 법", "파라타 추천해줘", "파라타 얼마야?", "파라타는 뭐예요", "아주 긴 음식 이름 세 낱말", ""):
        assert S.bare_food_name(t) is None, t
    assert S._RECO_TAIL.sub("", "파라타 추천해줘") == "파라타" and S._RECO_TAIL.sub("", "장어캔 좀 추천해 주세요") == "장어캔"


def test_lead_follows_the_facts():
    with_post = TL.lead("파라타", REPORT["items"][1], POST)
    assert with_post.startswith("냉동 파라타로 반죽 없이 호떡을") and with_post.endswith(TL.CLOSE)
    eel = TL.lead("장어캔", ITEM)
    assert "장어캔" in eel and "위로" not in eel and eel.endswith(TL.CLOSE)          # 숫자는 한 가지만 (배수)
    new = TL.lead("새식품", {"keyword": "새식품", "status": "new",
                           "rank_trend": {"status": "ok", "first": {"rank": 400}, "last": {"rank": 90}}})
    assert "네이버" in new and "400위에서 90위로" in new                          # 관측 범위 · 배수가 없을 때만 순위
    no_src = POST.model_copy(update={"data_events": []})
    assert not TL.lead("파라타", REPORT["items"][1], no_src).startswith("냉동 파라타로")   # 출처 없는 글 요약은 안 씀
    linked = TL.lead("파라타생지", None, POST)
    assert "파라타생지" in linked and "트렌드 글" in linked                      # 연결로 온 글
    assert "같은 기준" not in " ".join(TL.CLOSE)
    assert TL.lead("장어캔", ITEM) == eel                                # 같은 키워드는 늘 같은 문장
    assert TL.lead("사과", None) is None                                  # 사실이 없으면 문장 없음
    for k in ("장어캔", "해각포", "수박무", "가평잣두부과자", "킹크랩섹션"):
        line = TL.lead(k, dict(ITEM, keyword=k))
        assert "인기" not in line and "최고" not in line and not TL._PRICE.search(line)


def test_chips_from_post_and_dish():
    assert TL.chips("파라타", POST, dish=True) == ["파라타 만드는 법", "기버터 추천해줘", "통밀가루 추천해줘"]
    assert TL.chips("장어캔", None) == []


def test_bare_trending_name_gets_products_first(sqlite_db):
    res = _svc(sqlite_db).handle(None, message="파라타")
    kinds = [b["type"] for b in res["blocks"]]
    assert "product_list" in kinds and "chips" in kinds
    assert any("호떡을 만드는 방법" in str(b["data"]) for b in res["blocks"][:2])          # 첫 문장 (게시 글 요약)
    assert "trend_post" in kinds
    chips = [b for b in res["blocks"] if b["type"] == "chips"][-1]["data"]["items"]
    assert "기버터 추천해줘" in chips and "통밀가루 추천해줘" in chips


EEL = [{"product_name": "동원 장어캔 200g, 3개, 200g", "price": 15900, "product_url": "https://link.coupang.com/a/5",
        "platform_name": "coupang"},
       {"product_name": "장어 통조림 장어캔 150g", "price": 6900, "product_url": "https://link.coupang.com/a/6",
        "platform_name": "coupang"}]


def test_reco_request_for_trending_food_gets_lead(sqlite_db):
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=EEL), recipe_chat=RecipeChat(statement_factory=str),
                      trend_report=lambda: REPORT, trend_posts=lambda: [])
    res = svc.handle(None, message="장어캔 추천해줘")
    assert "product_list" in [b["type"] for b in res["blocks"]]
    assert any("장어캔" in str(b["data"]) and "배" in str(b["data"]) for b in res["blocks"][:2])
