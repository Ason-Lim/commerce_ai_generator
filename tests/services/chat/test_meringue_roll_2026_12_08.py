"""2026-12-08 GPT 검토 — '머랭롤 추천해줘'에 머랭쿠키만, '머랭룰은 어떤 상품인가요?'를 문장째 검색.

1) 찾은 말이 '재료 + 형태'(머랭+롤)인데 상품명이 같은 재료의 다른 형태(머랭쿠키)면 다른 종류 —
   맞는 상품이 있으면 뒤로, 하나도 없으면 '머랭롤 추천이 아니에요' 경고를 먼저
2) '○○은 어떤 상품인가요?' = 설명 질문, 한 글자 오타('머랭룰')는 앞서 찾은 이름('머랭롤')으로 이어 받고 앞 추천을 정정
"""

from __future__ import annotations

from app.services.chat import explain, food_tips
from app.services.chat.service import ChatService, _one_off
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

COOKIES = [("하루쿠키 수제 프리미엄 머랭쿠키 디저트 간식 프레첼맛, 470g, 1개", 28000),
           ("수제 대용량 프리미엄 3종세트 머랭쿠키 어린이집 유치원 답례품, 40g, 3개", 14800),
           ("하루쿠키 수제 프리미엄 머랭쿠키 디저트 간식 솜사탕맛, 1개, 40g", 5500)]


def _items(rows):
    return [{"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
            for i, (t, p) in enumerate(rows)]


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


def test_form_words():
    assert explain.asked_form("머랭롤 추천해줘") == ("머랭", "롤")
    assert explain.form_mismatch("하루쿠키 수제 머랭쿠키", "머랭", "롤") == "머랭쿠키"
    assert explain.form_mismatch("딸기 머랭 롤케이크", "머랭", "롤") is None
    assert explain.form_mismatch("소금빵 생지 10개", "소금", "빵") is None
    assert explain.asked_form("사과 추천해줘") is None


def test_other_form_goes_back_when_right_form_exists():
    cards = [explain.enrich({"key": str(i), "title": t, "price": p}, {}) for i, (t, p) in
             enumerate([("머랭쿠키 470g", 28000), ("딸기 머랭롤 500g", 30000), ("머랭 롤케이크 400g", 26000)])]
    picked = explain.choose(cards, ask="머랭롤 추천해줘")
    assert all("쿠키" not in p["title"] for p in picked["picks"])
    other = next(o for o in picked["others"] if "쿠키" in o["title"])
    assert "상품명이 '머랭쿠키'예요 — 찾으신 머랭롤과 다른 종류일 수 있어" in other["why"][0]["text"]
    assert picked["form_miss"] is None


def test_all_other_form_warns_first(sqlite_db):
    svc = ChatService(sqlite_db, shopping=FakeShopping(items=_items(COOKIES)), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="머랭롤 추천해줘")
    md = _md(res)
    assert "상품명에 **'머랭롤'** 표기가 있는 상품은 찾지 못했어요" in md and "'머랭쿠키'인 **다른 종류**라 머랭롤 추천이 아니에요" in md


def test_kind_question_with_typo_explains_and_corrects(sqlite_db):
    assert food_tips.asks_about("머랭룰은 어떤 상품인가요?") and _one_off("머랭룰", "머랭롤")
    shop = FakeShopping(items=_items(COOKIES))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                      food_tips=lambda t: {"food": "머랭롤", "tips": ["머랭 시트에 크림·과일을 넣어 말아 만든 디저트예요"]})
    sid = svc.handle(None, message="머랭롤 추천해줘")["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message="머랭룰은 어떤 상품인가요?")
    md = _md(res)
    assert res["stage"] == "food_info" and len(shop.calls) == n
    assert "'머랭룰'는 앞서 말씀하신 **머랭롤**을 물으신 거로 보고 답할게요" in md
    assert "상품명이 '머랭쿠키'라 머랭롤과 **다른 종류**였어요 — 그 추천은 정정할게요" in md
    assert not [b for b in res["blocks"] if b.get("type") == "product_list"]
