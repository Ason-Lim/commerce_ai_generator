"""2026-12-16 사용자 PDF: '도시락 반찬으로 해각포 추천해 줘' 뒤 '도시락 반찬으로 해각포가 괜찮나요? 마른 반찬인가요?'에
같은 상품 목록을 다시 보여 줬다 — 쓰임에 맞는지·어떤 식품인지 묻는 말은 설명으로 (다시 찾지 않음)."""

from app.services.chat import food_tips
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_pasquier_2026_12_15 import Shop, _titles


def test_suits_and_kind_questions_are_about():
    assert food_tips.asks_about("도시락 반찬으로 해각포가 괜찮나요? 마른 반찬인가요?")
    assert food_tips.asks_about("이거 국산인가요?")
    assert food_tips.asks_about("도시락 반찬으로 해각포가 괜찮은가요? 마른 반찬 같은 건가요?")      # 둘째 판 (12-16 13:06)
    assert food_tips.asks_about("해각포는 마른 반찬 같은 거예요?")
    assert food_tips.asks_about("아이 간식으로 해각포 어울릴까요?")
    for shop_ask in ("해각포 추천해 줘", "저녁 반찬으로 괜찮은 거 추천해 줘", "3만원 이하로 골라줘"):
        assert not food_tips.asks_about(shop_ask)


def test_followup_question_is_answered_without_new_search(sqlite_db):
    shop = Shop([_cp("씨트리 해각포", 13800, 1), _cp("국산 통 해각포 대게다리 및 홍게다리", 17600, 2)])
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    sid = svc.handle(None, message="도시락 반찬으로 해각포 추천해 줘")["session_id"]
    n = len(shop.calls)
    for q in ("도시락 반찬으로 해각포가 괜찮나요? 마른 반찬인가요?", "도시락 반찬으로 해각포가 괜찮은가요? 마른 반찬 같은 건가요?"):
        r = svc.handle(sid, message=q)
        assert r["stage"] == "food_info" and len(shop.calls) == n and not _titles(r), q
