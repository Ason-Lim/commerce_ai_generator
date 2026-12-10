"""홈 '함께 보면 좋은 상품' 관계별 추천 (2026-12-10 사용자 PDF · GPT 검토).

검수 세 사례: 양파(무관한 상품이 '같은 요리'로 붙지 않음) · 해물파전(반쎄오가 이색 요리 대안으로 따로) ·
블루베리 샐러드(준비 목록과 빼기 조건 유지). 그리고 기본 재료를 집에 있다고 가정하지 않기 · 같은 품목 반복 막기 ·
관련 없는 상품으로 채우지 않기 · 대화 준비 목록이 클릭보다 먼저 · 맞춤을 꺼도 대화 요청은 반영.
"""
from __future__ import annotations

import datetime as dt

import pytest

from app.services.trends import coupang_best as cb, together as tg

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 12, 10, 14, 30, tzinfo=KST)
NO_POSTS = type("P", (), {"published": lambda self: []})()

ROWS = ["국내산 깐마늘", "서울우유 목장의 신선함이 살아있는 우유", "곰곰 아삭한 콩나물", "강원도 햇 감자", "국내산 흙당근",
        "오뚜기 바몬드 카레 약간매운맛", "[로켓프레시] 국내산 깐양파 2개입", "창녕 깐마늘", "의성 깐마늘",
        "한돈 앞다리살 제육용 돼지고기", "손질 쪽파", "백설 해물파전 부침가루", "국내산 손질 오징어", "곰곰 냉동 새우살",
        "곰곰 무항생제 특란", "해표 콩기름 식용유", "서울우유치즈 체다 슬라이스", "국산 냉동 블루베리 1kg",
        "곰곰 하루견과", "풀무원 그릭 요거트", "돌 스위티오 바나나", "곰곰 우유식빵", "곰곰 샐러드 채소 믹스",
        "국내산 양파 3kg"]


def snap():
    data = [{"rank": i, "productId": 100 + i, "productName": t, "productPrice": 1000 + i,
             "productImage": f"https://img1a.coupangcdn.com/{i}.jpg",
             "productUrl": f"https://link.coupang.com/re/AFFSDP?pageKey={100 + i}", "isRocket": True,
             "isFreeShipping": False, "categoryName": "식품"} for i, t in enumerate(ROWS, 1)]
    return cb.normalize({"rCode": "0", "data": data}, "2026-12-10T14:30+09:00")


def search_stub(calls):
    def search(query, limit=10):
        calls.append(query)
        if "반쎄오" in query:
            return [{"product_name": "베트남 반쎄오 쌀국수 세트", "product_url": "https://link.coupang.com/a/x0",
                     "product_id": "1", "price": 9000},                        # 믹스가 아님 → 빼기
                    {"product_name": "베트남 미코 봇반세오 부침가루 라이스 팬케이크 믹스 500g",
                     "product_url": "https://link.coupang.com/a/x1", "product_id": "8424543409", "price": 4870,
                     "image_url": "https://thumbnail.coupangcdn.com/x.jpg"}]
        if "오코노미야키" in query:
            return [{"product_name": "오타후쿠 오코노미야키 믹스 가루", "product_url": "https://link.coupang.com/a/y1",
                     "product_id": "777", "price": 6000}]
        return []
    return search


@pytest.fixture(autouse=True)
def _fresh(monkeypatch, tmp_path):
    cb.clear()
    monkeypatch.setenv("COUPANG_BEST_DIR", str(tmp_path))
    yield
    cb.clear()


def build(seeds, plan=None, calls=None):
    return tg.build(seeds, "home", plan=plan, today=NOW.date(), now=NOW, posts=NO_POSTS, snap=snap(),
                    recipe=lambda s: ("", ()), search=search_stub(calls if calls is not None else []))


def test_onion_never_calls_milk_same_dish_or_same_kind():
    """사례 1: 양파만 봤으면 '카레를 만든다면' 처럼 제안, 우유·치즈·식빵은 '같은 요리/같은 종류'로 붙지 않는다."""
    out = build(["깐양파"])
    by_title = {it["title"]: it for it in out["items"]}
    assert by_title["강원도 햇 감자"]["why"] == "카레를 만든다면 함께 볼 감자"
    assert by_title["강원도 햇 감자"]["kind"] == "recipe" and by_title["강원도 햇 감자"]["relation"] == "maybe"
    for title in ("서울우유 목장의 신선함이 살아있는 우유", "서울우유치즈 체다 슬라이스", "곰곰 우유식빵"):
        assert by_title.get(title, {}).get("kind") in (None, "explore")
    tags = [it for it in out["items"] if it["kind"] == "tag"]
    assert tags and all(it["why"].endswith("같은 채소류") for it in tags) and len(tags) <= tg.CAPS["tag"]
    assert all("요리/식재료" not in it["why"] for it in out["items"])
    # 같은 품목(깐마늘 셋)은 한 번만
    assert sum(it["seed"] == "깐마늘" for it in out["items"]) <= 1


def test_no_filler_and_explore_capped():
    out = build(["깐양파"])
    assert len(out["items"]) < len(ROWS)                                    # 60개를 채우지 않음
    assert sum(it["kind"] == "explore" for it in out["items"]) <= tg.CAPS["explore_personal"]


def test_basic_ingredients_kept_but_after_main():
    """소금·마늘·식용유를 집에 있다고 가정하지 않는다 — 빼지 않고 뒤로."""
    plan = {"dish": "제육볶음", "ingredients": ["대파", "돼지고기", "양파", "고추장"], "skip": [], "exclude": []}
    out = build([], plan=plan)
    rec = [it for it in out["items"] if it["kind"] == "recipe"]
    assert [it["ingredient"] for it in rec][:2] == ["돼지고기", "양파"]       # 대파(기본 재료)는 뒤로
    assert out["note"].startswith("준비 중인 제육볶음 기준") and out["plan_dish"] == "제육볶음"


def test_pajeon_plan_shows_banhxeo_as_separate_alternative():
    """사례 2: 준비 중인 해물파전 — 기본 재료는 '준비 중인 해물파전에 쓸', 반쎄오 믹스는 '이색 요리 대안'으로 따로."""
    calls = []
    plan = {"dish": "해물파전", "ingredients": ["쪽파", "오징어", "새우", "부침가루", "계란"], "skip": ["쪽파"],
            "exclude": []}
    out = build(["깐양파"], plan=plan, calls=calls)
    rec = [it for it in out["items"] if it["kind"] == "recipe" and it.get("relation") == "plan"]
    assert rec and rec[0]["why"].startswith("준비 중인 해물파전에 쓸 ")
    assert "쪽파" not in [it["ingredient"] for it in rec]                    # '집에 있어요' → 추가 추천 보류
    assert out["items"].index(rec[0]) < min(i for i, it in enumerate(out["items"]) if it.get("relation") == "maybe")
    alts = [it for it in out["items"] if it["kind"] == "alt_dish"]
    assert [a["dish"] for a in alts] == ["반쎄오", "오코노미야키"] and len(alts) <= tg.CAPS["alt_dish"]
    banh = alts[0]
    assert banh["title"].startswith("베트남 미코 봇반세오") and banh["product_id"] == "8424543409"
    assert banh["go_url"].startswith("/home/hgo/") and banh["from_dish"] == "해물파전"
    assert "다른 스타일의 해물 부침 요리" in banh["why"] and banh["note"] == tg.ALT_NOTE
    assert [a["text"] for a in banh["asks"]] == ["반쎄오 만드는 법이랑 필요한 재료 알려줘", "반쎄오 만들고 싶어"]
    assert all("인기" not in (it["why"] + it.get("note", "")) for it in out["items"])
    assert calls == ["반쎄오 믹스", "오코노미야키 믹스"]


def test_blueberry_salad_keeps_exclusion():
    """사례 3: 블루베리 샐러드에서 치즈를 뺐으면 치즈 상품은 어느 칸에도 없다. 견과는 그대로."""
    plan = {"dish": "블루베리 샐러드", "ingredients": ["블루베리", "샐러드", "견과", "요거트", "치즈"], "skip": [],
            "exclude": ["치즈"]}
    out = build(["블루베리"], plan=plan)
    titles = [it["title"] for it in out["items"]]
    assert not any("치즈" in t for t in titles)
    assert "곰곰 하루견과" in titles


def test_no_alt_search_for_general_recommendation():
    calls = []
    out = build([], calls=calls)
    assert out["personal"] is False and calls == [] and not any(it["kind"] == "alt_dish" for it in out["items"])


def test_group_of_splits_broad_cook_tag():
    assert tg.group_of("양파")[1] == "채소류" and tg.group_of("우유")[1] == "우유·유제품"
    assert tg.group_of("특란")[1] == "계란류" and tg.group_of("우삼겹")[1] == "고기류"
    assert tg.inferred_dishes("깐양파") == ["카레", "제육볶음"]


def test_plan_context_from_chat_state(monkeypatch):
    from app.services.chat.service import ChatService

    state = {"plan": {"dish": {"name": "해물파전"}, "items": [
        {"ingredient": "쪽파", "status": "have_unknown", "must": []},
        {"ingredient": "오징어", "status": "to_buy", "must": [{"kind": "exclude", "value": "냉동"}]},
        {"ingredient": "부침가루", "status": "chosen", "must": []}]}}
    svc = ChatService.__new__(ChatService)
    monkeypatch.setattr(ChatService, "_load", lambda self, sid: (state, 1, True), raising=False)
    sid = "0f0f0f0f-0000-4000-8000-000000000000"
    assert svc.plan_context(sid) == {"dish": "해물파전", "ingredients": ["오징어"], "skip": ["쪽파", "부침가루"],
                                     "exclude": ["냉동"]}
    assert svc.plan_context("not-a-session") is None


def test_route_passes_session_plan_even_when_clicks_off(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api import chat_routes, trend_routes

    seen = {}

    class Svc:
        def plan_context(self, sid):
            seen["sid"] = sid
            return {"dish": "해물파전", "ingredients": ["오징어"], "skip": [], "exclude": []}

    monkeypatch.setattr(chat_routes, "get_chat_service", lambda: Svc())
    monkeypatch.setattr(tg, "build", lambda seeds, view, plan=None: {"status": "ok", "seeds": seeds, "plan": plan})
    app = FastAPI()
    app.include_router(trend_routes.router)
    sid = "0f0f0f0f-0000-4000-8000-000000000000"
    r = TestClient(app).post("/api/home/together", json={"seeds": [], "view": "home", "session_id": sid}).json()
    assert seen["sid"] == sid and r["seeds"] == [] and r["plan"]["dish"] == "해물파전"
