"""재료 '청주'에 청주의 시설 이용권이 섞이지 않는다 (2026-12-23 사용자 PDF)."""

from app.services.recipe_chat import pack_fit


def test_ticket_is_not_an_ingredient():
    cards = [{"title": "(청주오스코) 오후권(15시이후입장) 1인권"}, {"title": "백화수복 청주 700ml"}, {"title": "청주 1인용 180ml"}]
    kept, line = pack_fit.arrange(cards, {"name": "청주", "amount": "30", "unit": "mL", "display": "2큰술", "basis": None})
    assert {c["title"] for c in kept} == {"백화수복 청주 700ml", "청주 1인용 180ml"}
    assert "이용권 1개는 뺐어요" in line
