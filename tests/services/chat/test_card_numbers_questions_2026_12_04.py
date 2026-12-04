"""2026-12-04 인계 남은 일 ①②③ + 사용자: 상품 카드 번호 · 비교 카드 사진 · 보여 준 상품 짧은 질문 · 효능 문구 · '1.6KG' 비교."""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.chat import ref_intent
from app.services.chat import service as S
from app.services.chat.service import ChatService
from app.services.recipe_chat import pack_fit
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

ITEMS = [{"product_name": "제주 감귤 3kg", "price": 15900, "product_url": "https://link.coupang.com/a/1",
          "platform_name": "coupang", "image_url": "https://thumbnail.coupangcdn.com/1.jpg", "shipping_fee": 0},
         {"product_name": "제주 감귤 5kg", "price": 22900, "product_url": "https://link.coupang.com/a/2",
          "platform_name": "coupang", "image_url": "https://thumbnail.coupangcdn.com/2.jpg"},
         {"product_name": "하우스 감귤 2kg", "price": 19900, "product_url": "https://link.coupang.com/a/3",
          "platform_name": "coupang", "image_url": "https://thumbnail.coupangcdn.com/3.jpg"}]


def _svc(db):
    return ChatService(db, shopping=FakeShopping(items=ITEMS), recipe_chat=RecipeChat(statement_factory=str))


def _cards(res):
    return [it for b in res["blocks"] if b["type"] == "product_list" for it in b["data"]["items"]]


def test_number_cards_in_screen_order():
    blocks = [{"type": "product_list", "data": {"items": [{"title": "a"}, {"title": "b"}]}},
              {"type": "text", "data": {"md": "x"}},
              {"type": "product_list", "data": {"items": [{"title": "c"}]}}]
    out = S._number_cards(blocks)
    assert [it["no"] for b in out if b["type"] == "product_list" for it in b["data"]["items"]] == [1, 2, 3]
    keep = S._number_cards([{"type": "product_list", "data": {"items": [{"title": "a", "no": 2}]}}])
    assert keep[0]["data"]["items"][0]["no"] == 2                              # '두 번째 거'로 다시 보여 준 카드


def test_cta_gets_thumbs_from_list_above():
    blocks = [{"type": "product_list", "data": {"items": [{"image": "https://a/1.jpg"}, {"image": "http://x/2.jpg"},
                                                          {"image": "https://a/1.jpg"}, {"image": None}]}},
              {"type": "compare_cta", "data": {"label": "l", "send": "s"}}]
    assert S._cta_thumbs(blocks)[1]["data"]["thumbs"] == ["https://a/1.jpg"]   # https 만 · 중복 없이


def test_chat_cards_are_numbered_and_last_items_match(sqlite_db):
    res = _svc(sqlite_db).handle(None, message="감귤 추천해줘")
    nos = [c["no"] for c in _cards(res)]
    assert nos == list(range(1, len(nos) + 1))


def test_card_question_rule():
    assert ref_intent.card_question("왜 이 상품 골랐어?") == {"kind": "why", "n": None}
    assert ref_intent.card_question("두 번째 거 왜 추천했어?") == {"kind": "why", "n": 2}
    assert ref_intent.card_question("②는 무료배송이야?") == {"kind": "shipping", "n": 2}
    for t in ("배송비 포함 사과 추천해줘", "사과 추천해줘", "왜 비싸?", ""):
        assert ref_intent.card_question(t) is None, t


def test_card_questions_answer_from_shown_cards(sqlite_db):
    svc = _svc(sqlite_db)
    first = svc.handle(None, message="감귤 추천해줘")
    sid = first["session_id"]
    why = svc.handle(sid, message="왜 이 상품 골랐어?")
    assert why["stage"] == "card_question" and "①" in why["blocks"][0]["data"]["md"]
    ship = svc.handle(sid, message="1번 배송비 포함이야?")
    md = ship["blocks"][0]["data"]["md"]
    assert ship["stage"] == "card_question" and "①" in md and "②" not in md
    far = svc.handle(sid, message="9번 배송비 얼마야?")
    assert "다시 알려 주세요" in far["blocks"][0]["data"]["md"]


def test_uppercase_kg_in_compare_pack():
    got = pack_fit.package("S.N. FOOD 냉동 인도빵 파라타 Plain1.6KG/20장")
    assert got and got["total"] == 1600 and got["unit"] == "g"


def test_trend_post_health_claims_blocked():
    from app.services.trend_posts import policy
    from app.services.trend_posts.model import Post, PostProduct

    ts = "2026-12-04T00:00:00+00:00"
    post = Post(id="2026-12-03-마테판", topic="마테판", title="마테판 고를 때 볼 것", format="report", created_at=ts,
                updated_at=ts, intro=["마테판은 숙면에 도움을 주는 영양제예요."],
                products=[PostProduct(title="마그네슘 테아닌 숙면 도움 영양제", url="https://link.coupang.com/a/1")])
    issues = policy.check(post, [], datetime(2026, 12, 4, tzinfo=timezone.utc))
    where = [i.get("where") for i in issues if i["code"] == "health_claim"]
    assert where == ["intro[0]"]                                              # 상품명(판매자 표기)은 검사하지 않음
