"""2026-11-30 '초코호빵 추천해줘' — 쿠팡에 초코호빵이 없어(단팥·피자 호빵, 초코 찐빵·붕어빵만 옴) 모두 걸러져 빈 화면.

바꿔 쓸 말 표에 broaden 두 줄(초코호빵 → 초코 찐빵 · 호빵)을 넣었다.
- 추천 후보는 여전히 0 (단팥호빵을 '초코호빵'으로 추천하지 않음)
- '조건을 넓혀 찾은 추가 후보' 칸에만, '넓은 말' 안내와 함께 초코 찐빵·호빵을 보인다.
"""
from __future__ import annotations

from app.services.chat.service import ChatService
from app.services.commerce import coupang_gaps as cg
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

# 2026-11-30 23:2x 쿠팡 파트너스 검색 '초코호빵' 실제 응답 중 일부 (scripts/coupang_search_probe.py)
REAL = [_cp("[로켓프레시] 삼립 발효미종 정통단팥 호빵", 5200, 1),
        _cp("안흥 전통발효반죽 수제 초코블랙 찐빵 20개", 26500, 2),
        _cp("하이원푸드 미니 붕어빵 초코 (냉동)", 17000, 3)]


def _lists(res):
    return {b["data"].get("title"): [i["title"] for i in b["data"]["items"]]
            for b in res["blocks"] if b["type"] == "product_list"}


def test_real_table_has_choco_hoppang_broaden_rows():
    cg._rows_cache = None
    assert cg.retry_queries("초코호빵") == [] or "초코 찐빵" not in cg.retry_queries("초코호빵")
    assert cg.retry_queries("초코호빵", purpose="few") == ["초코 찐빵", "호빵"]
    assert cg.is_broaden("초코호빵", "초코 찐빵") and cg.is_broaden("초코호빵", "호빵")


def test_choco_hoppang_shows_extra_slot_not_recommendation(sqlite_db, monkeypatch):
    cg._rows_cache = None
    monkeypatch.setattr(cg, "similar_query", lambda q: None)
    monkeypatch.setenv("COUPANG_BROADEN_ON_ZERO", "on")
    shop = ByQuery({
        "초코호빵": REAL,
        "초코 찐빵": [_cp("안흥 수제 초코 블랙 찐빵 어린이간식 초코빵 (500g 10입) 2봉", 26570, 4)],
        "호빵": [_cp("삼립 호빵 발효미종 단팥", 11780, 5)],
    })
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="초코호빵 추천해줘")
    lists = _lists(res)
    extra = [t for k, v in lists.items() if k and "추가 후보" in k for t in v]
    main = [t for k, v in lists.items() if not (k and "추가 후보" in k) for t in v]
    assert any("초코 블랙 찐빵" in t for t in extra)
    assert not any("찐빵" in t or "호빵" in t for t in main)           # 추천 후보로는 들어가지 않음
    note = next(b["data"].get("note") for b in res["blocks"] if b["type"] == "product_list"
                and "추가 후보" in (b["data"].get("title") or ""))
    assert "넓은 말" in note


def test_extra_slots_split_by_search_word(sqlite_db, monkeypatch):
    """2026-12-01 사용자: '초코 찐빵'·'호빵'으로 찾은 상품이 한 목록에 섞이면 안 된다 → 검색어별 칸.
    검색어가 들어간 묶음 상품('슈크림찐빵+초코블랙찐빵')은 그 검색어 칸에 그대로 둔다 (사용자 확인)."""
    cg._rows_cache = None
    monkeypatch.setattr(cg, "similar_query", lambda q: None)
    monkeypatch.setenv("COUPANG_BROADEN_ON_ZERO", "on")
    shop = ByQuery({
        "초코호빵": REAL,
        "초코 찐빵": [_cp("안흥 전통발효반죽 수제 초코블랙 찐빵 20개", 26500, 4),
                     _cp("안흥 전통발효반죽 수제 슈크림찐빵(10개)+초코블랙찐빵(10개)", 26500, 5)],
        "호빵": [_cp("삼립 호빵 발효미종 단팥", 11780, 6), _cp("삼립 삼립호빵 정통단팥1봉+야채1봉+피자1봉", 13070, 7)],
    })
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="초코호빵 추천해줘")
    extra = {k: v for k, v in _lists(res).items() if k and "추가 후보" in k}
    assert list(extra) == ["조건을 넓혀 찾은 추가 후보 — '초코 찐빵' 2개 (추천 후보 아님)",
                           "조건을 넓혀 찾은 추가 후보 — '호빵' 2개 (추천 후보 아님)"]
    choco, hoppang = extra.values()
    assert choco == ["안흥 전통발효반죽 수제 초코블랙 찐빵 20개", "안흥 전통발효반죽 수제 슈크림찐빵(10개)+초코블랙찐빵(10개)"]
    assert hoppang == ["삼립 호빵 발효미종 단팥", "삼립 삼립호빵 정통단팥1봉+야채1봉+피자1봉"]
    notes = [b["data"]["note"] for b in res["blocks"] if b["type"] == "product_list"
             and "추가 후보" in (b["data"].get("title") or "")]
    assert "'초코 찐빵'" in notes[0] and "'호빵'" not in notes[0] and "'호빵'" in notes[1]

