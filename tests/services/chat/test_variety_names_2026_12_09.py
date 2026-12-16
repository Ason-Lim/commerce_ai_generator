"""2026-12-09 사용자 PDF 2차 ('사과 품종마다 맛이 어떻게 달라?' → '강홈 사과를 추천해줘') + 구글 답.

- 검토에서 맞지 않다고 본 것은 맛 설명이지 품종이 아니다 — 실제 품종(시나노골드)이면 설명만 빼고 품종·상품 칸은 남긴다
- 품종 하나를 물었을 때('감홍 사과') '홍로감홍부사'처럼 품종이 여럿 적힌 상품은 추천에서 빼 '품종 확인 필요'(접힘)로
- 품종이 여럿 적힌 상품은 후지 시세와 할인율로 견주지 않는다
- 앞 답에 없던 오타('강홈')는 고쳐 찾지 않고 묻는다 (칩)
- 출하 달이 확인된 품종은 철 지난 달에 '저장 물량'이라고 짚는다 (농진청 자료)
- '품종 확인 필요' 칸 카드에는 다른 칸의 비교 문구를 남기지 않는다
"""

from __future__ import annotations

from app.services.chat import variety_names
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_season_variety import ByQuery, _svc, it, md


def _titles(res):
    return {b["data"].get("title"): b["data"] for b in res["blocks"] if b["type"] == "product_list"}


def test_names_rules():
    assert variety_names.asked("감홍 사과 추천해줘") == ("사과", "감홍")
    assert variety_names.asked("시나노골드 사과") == ("사과", "시나노골드")
    assert variety_names.asked("부산 사과 추천") is None and variety_names.asked("홍로 감홍 비교") is None
    assert variety_names.suggest("강홈 사과를 추천해줘") == ("강홈", "감홍", "사과")
    assert variety_names.suggest("감홍 사과") is None
    assert variety_names.mixed("깨비네 제철사과 당도선별 홍로감홍부사, 1박스", "사과") == ["홍로", "감홍", "부사"]
    assert variety_names.mixed("문경 감홍사과 5kg", "사과") is None
    note = variety_names.season_note("사과", "감홍", 12)
    assert "감홍은 10월에 나오는 품종" in note and "저장해 둔 물량" in note and "동녹" in note
    assert "저장" not in variety_names.season_note("사과", "감홍", 10)


def test_mixed_title_not_graded_against_fuji():
    from app.services.public_price import kamis

    rows = [{"item": "사과", "kind": "후지(상품)", "cls": "도매", "measure": "g", "amount": 10000, "price": 57300,
             "day": "2026-12-08"}]
    mixed = kamis.reference({"title": "깨비네 [특상품] 제철사과 당도선별 홍로감홍부사, 1박스, 5kg 특상품 대과", "price": 58000,
                             "weight_g": 5000}, rows)
    plain = kamis.reference({"title": "경북 부사 사과 상품 5kg", "price": 29000, "weight_g": 5000}, rows)
    assert mixed is not None and mixed["graded"] is False
    assert plain is not None and plain["graded"] is True


def test_single_variety_query_moves_mixed_titles_out_of_picks(sqlite_db, monkeypatch):
    from app.services.chat import service as svc_mod

    monkeypatch.setattr(svc_mod, "_month_now", lambda: 12)
    shop = ByQuery({"감홍": [it("꿀당도 감홍사과 특품 중대과 3kg", 30900), it("선별포장 고당도 감홍사과 3kg", 40590),
                             it("깨비네 제철사과 당도선별 홍로감홍부사, 1박스, 5kg 특상품 대과", 58000)]})
    res = _svc(sqlite_db, shop).handle(None, message="감홍 사과 추천해줘")
    boxes = _titles(res)
    unsure = next(d for t, d in boxes.items() if t and t.startswith("품종 확인 필요"))
    assert unsure.get("collapsed") and [i["title"] for i in unsure["items"]] == [
        "깨비네 제철사과 당도선별 홍로감홍부사, 1박스, 5kg 특상품 대과"]
    card = unsure["items"][0]
    assert not card.get("role") and not card.get("why") and not card.get("reason")
    picks = [i["title"] for t, d in boxes.items() if d is not unsure for i in d["items"]]
    assert picks and all("홍로" not in p for p in picks)
    assert "저장해 둔 물량" in md(res) and "동녹" in md(res)


def test_cold_typo_is_asked_not_replaced(sqlite_db):
    shop = ByQuery({"감홍": [it("감홍 사과 3kg", 30000)]})
    res = _svc(sqlite_db, shop).handle(None, message="강홈 사과를 추천해줘")
    assert "혹시 **감홍 사과**를 찾으셨나요?" in md(res)
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "감홍 사과 추천해 줘" in chips
    assert not any("감홍" in q for q in shop.calls)                     # 묻기만 — 고쳐 찾지 않음


def test_review_flagged_note_keeps_real_variety(sqlite_db):
    tips = {"food": "사과", "tips": [],
            "varieties": [{"name": "부사", "note": "단맛 강하고 과육 단단"},
                          {"name": "홍로", "note": "산미와 단맛 균형"},
                          {"name": "시나노골드", "note": "산미 적고 과육 부드러움"},
                          {"name": "감홍", "note": "당도 높고 향 진함"}]}

    def review(_ctx, lines):
        return [{"ok": "시나노골드" not in t, "note": "과육은 단단한 편" if "시나노골드" in t else ""} for t in lines]

    shop = ByQuery({"부사": [it("경북 부사 사과 5kg", 17900)], "홍로": [it("홍로 사과 5kg", 11800)],
                    "시나노골드": [it("아삭달콤 시나노골드 사과 3kg", 15900)], "감홍": [it("감홍 사과 3kg", 30900)]})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                      food_tips=lambda t: tips, food_review=review)
    res = svc.handle(None, message="사과 품종별 맛있는 사과를 추천해줘")
    text = md(res)
    assert "**시나노골드**: _(맛 설명은 다른 AI 검토에서 맞지 않다고 봐서 뺐어요)_" in text
    assert "과육 부드러움" not in text and "과육은 단단한 편" not in text
    boxes = [t for t in _titles(res) if t]
    assert [b.split(" 상품")[0] for b in boxes[:4]] == ["부사", "홍로", "시나노골드", "감홍"]
    sn = _titles(res)["시나노골드 상품 1개"]
    assert "AI 정리" not in sn["note"] and "검토에서 뺐어요" in sn["note"]
