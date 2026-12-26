"""급상승 검색어를 읽기 쉽게: 같은 상품 묶기 · 화면 이름 · 한 줄 설명 (2026-12-24 사용자 요청)."""

from __future__ import annotations

from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from app.services.trends import hot_names as H
from app.services.trends import surge as S
from tests.services.chat.conftest import FakeShopping


def item(kw, times=5.0):
    return {"keyword": kw, "status": "surging", "ratio_recent": times, "onset": None, "rank_trend": {},
            "series": [{"value": 1}], "blog": {}, "cross": {"n": 1, "of": 2, "parts": {}}, "ask": f"{kw} 추천해줘"}


def report(*rows):
    return {"data_until": "2026-12-23", "generated_at": "2026-12-24T06:00:00+09:00", "items": [item(*r) for r in rows]}


GIM = [("소문난할아버지김", 17.8), ("할아버지김", 13.2), ("한효주김", 8.8)]


def test_same_product_is_one_card_and_multiples_are_not_added():
    view = S.public_view(report(*GIM, ("박향희김", 6.2), ("팥죽", 38.6), ("팥", 4.1)))
    first, *rest = view["items"]
    assert first["display"] == "소문난 할아버지김" and first["times"] == 17.8
    assert first["aliases"] == ["할아버지김", "한효주김"]
    assert first["ask"] == "소문난할아버지김 추천해줘"  # 찾을 때는 원래 검색어
    assert [r["keyword"] for r in rest] == ["박향희김", "팥", "팥죽"]  # 다른 상표와 다른 음식은 묶지 않는다. 동지가 지난 팥죽은 뒤로 (12-26)


def test_names_that_come_after_the_limit_still_join_their_card():
    view = S.public_view(report(GIM[0], ("웨이파", 9.0), ("생크림", 8.0), GIM[1]), limit=2)
    assert [r["keyword"] for r in view["items"]] == ["소문난할아버지김", "웨이파"]


def test_ingredient_codes_are_left_out_for_customers_only():
    rep = report(("코앤삼백초lhf618", 61.8), ("귤10kg", 4.0))
    assert [r["keyword"] for r in S.public_view(rep)["items"]] == ["귤10kg"]
    assert len(rep["items"]) == 2


def test_unknown_names_are_not_explained_and_events_are_dates_only():
    events = H.events_for("2026-12-23")
    unknown = H.labels("모르는상표", events)
    assert unknown["what"] is None and unknown["event"] is None
    assert unknown["more"] is None  # 모르는 상표는 AI에게 설명시키지 않는다
    assert H.labels("팥죽", events)["event"] == "동지 12/22"
    assert H.labels("팥죽", H.events_for("2026-11-20"))["event"] is None
    assert H.labels("귤10kg", events)["more"]["ask"] == "귤 고를 때 뭘 봐야 해?"
    assert H.display("참치선물세트") == "참치 선물세트" and H.display("크리스마스과자선물세트") == "크리스마스 과자 선물세트"


def chat(db, *rows):
    shop = lambda q, p, s: {"items": [{"product_name": f"{q} 1kg", "price": 9000, "platform_name": "쿠팡", "is_coupang": True,  # noqa: E731
                                       "product_url": "https://www.coupang.com/vp/1"}]}
    return ChatService(db, shopping=type("Shop", (FakeShopping,), {"__call__": lambda self, *a: shop(*a)})(),
                       recipe_chat=RecipeChat(statement_factory=str), trend_report=lambda: report(*rows))


def test_chat_list_and_product_titles_use_the_same_names(sqlite_db):
    res = chat(sqlite_db, *GIM, ("팥죽", 38.6)).handle(None, message="요즘 뜨는 식품")
    [block] = [b["data"] for b in res["blocks"] if b["type"] == "trend_list"]
    assert [i["display"] for i in block["items"]] == ["소문난 할아버지김", "팥죽"]
    titles = [b["data"]["title"] for b in res["blocks"] if b["type"] == "product_list"]
    assert titles[0] == "소문난 할아버지김 — 검색량 평소의 약 17.8배"


def test_the_page_count_matches_the_grouped_list(sqlite_db):
    state = chat(sqlite_db, *GIM, ("팥죽", 38.6), ("생크림", 4.9))._seen_hot_page({}, 2)
    assert state["hot"]["shown"] == ["소문난할아버지김", "생크림"]


def test_product_search_says_what_a_hard_name_is(sqlite_db):
    say = lambda q: "\n".join(b["data"].get("md", "") for b in chat(sqlite_db).handle(None, message=q)["blocks"])  # noqa: E731
    assert "**웨이파**는 돼지와 닭 농축액으로 만든 중국요리 조미료예요." in say("웨이파 추천해줘")
    assert "**소문난 할아버지김**은" in say("소문난 할아버지김 추천해줘")
    assert "크림이에요" not in say("생크림 추천해줘")  # 누구나 아는 식품은 설명하지 않는다


def test_seasoned_gim_products_are_not_dropped():
    """'고르는 법'이 묻는 '조미김' — 상품명에는 '도시락김'·'재래김'이라고만 적혀 있다."""
    from app.services.chat.service import relevant

    for title in ("양반 들기름김 5g 20봉", "곰곰 광천 도시락김 4g 16개", "해농 오롯이 재래김 20g", "동원 양반 조미김"):
        assert relevant(title, ["조미김"]), title
    for title in ("구운 김밥김 100매", "광천 김가루 1kg", "포기김치 3kg", "햇돌 생김 100장", "고구마 튀김"):
        assert not relevant(title, ["조미김"]), title


def test_use_button_is_answered_without_products(sqlite_db):
    more = H.labels("웨이파", [])["more"]
    assert more["label"] == "어떤 요리에 쓰나요"
    res = chat(sqlite_db).handle(None, message=more["ask"])
    assert [b["type"] for b in res["blocks"]] == ["text", "chips"] and "볶음밥" in res["blocks"][0]["data"]["md"]
    assert H.use_answer("한라 참치액 어떤 요리에 써?") and H.use_answer("웨이파 추천해줘") is None
    assert H.use_answer("시금치는 어떤 요리에 써?") is None
