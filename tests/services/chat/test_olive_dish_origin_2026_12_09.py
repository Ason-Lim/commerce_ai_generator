"""2026-12-09 사용자 PDF: '알리오 올리오에 사용하는 엑스트라 버진 올리브유' · '이탈리아에서 흔히 사용하는 올리브유'가
요리·원산지를 버리고 일반 검색과 같은 답이었다 — 요리는 재료 조건(엑스트라버진)으로, 원산지는 상품명 표기로 짚는다."""

from __future__ import annotations

from app.services.chat import olive_guide
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp


def _md(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def test_detect():
    d = olive_guide.detect("알리오 올리오에 사용하는 엑스트라 버진 올리브유를 추천해 주세요.")
    assert d["dish"] == "알리오 올리오" and d["asked_grade"] and d["query"] == "엑스트라버진 올리브유"
    assert olive_guide.detect("알리오 올리오에 쓸 올리브유")["query"] == "올리브유"      # 요리 권장은 선호 (12-09 GPT 검토)
    d = olive_guide.detect("이탈이아에서 흔히 사용하는 올리브유를 추천해 주세요.")      # 오타도
    assert d["origin"] == "이탈리아" and d["common"] and not d["dish"]
    assert olive_guide.detect("올리브유") is None
    assert olive_guide.detect("알리오 올리오 레시피 알려줘") is None
    assert olive_guide.detect("포마스 올리브유 파스타용") is None             # 다른 등급을 말하면 평소 검색


def test_dish_turns_into_grade_condition(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    evoo = _cp("올리타리아 엑스트라 버진 올리브유, 1L, 1개", 15900, 5)
    shop = ByQuery({"올리브유": [evoo, _cp("해표 압착 올리브유", 6900, 1)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="알리오 올리오에 쓸 올리브유 추천해 주세요")
    md = _md(res)
    assert shop.calls[0] == "올리브유"                     # 요리 권장은 선호 — 등급으로 거르지 않고 등급별 칸
    assert "**알리오 올리오용 올리브유**" in md and "엑스트라버진을 권해요" in md
    # 2026-12-09 GPT 검토(봉골레): 나눠 쓰기는 선택 · IOC 는 산도와 맛·향 평가를 함께
    assert "한 병으로도 충분해요" in md and "(선택)" in md and "산도(0.8% 이하)" in md and "맛·향 평가" in md
    items = [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert items[0].startswith("올리타리아")


def test_origin_marks_titles_and_direct_term(sqlite_db, monkeypatch):
    monkeypatch.setenv("DIRECT_IN_CHAT", "1")
    monkeypatch.setenv("SHOPIFY_CATALOG", "1")
    shop = ByQuery({"올리브유": [_cp("해표 압착 올리브유", 6900, 1)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="이탈리아에서 흔히 사용하는 올리브유를 추천해 주세요.")
    md = _md(res)
    assert "**이탈리아 요리에 흔히 쓰는 올리브유**를 찾았어요. 흔히 쓰는 건 엑스트라버진이에요" in md
    assert "'이탈리아' 원산지 표기가 없어요" in md
    direct = [b for b in res["blocks"] if b["type"] == "direct_buy"]
    assert direct and direct[0]["data"]["term"] == "이탈리아 올리브유"
    assert direct[0]["data"]["term"] == "이탈리아 올리브유"


def test_origin_title_marks():
    cards = [{"title": "프라테피에트로 이탈리아산 엑스트라버진 올리브오일 500ml DOP", "why": []}, {"title": "해표 압착 올리브유", "why": []}]
    line = olive_guide.mark_origin({"origin": "이탈리아"}, cards)
    assert "1개예요" in line and "원산지 표기 '이탈리아'" in str(cards[0]["why"]) and "DOP" in str(cards[0]["why"])
