"""2026-11-30 검색어를 스스로 바꾸기 1단계 — 모두 걸러지면 처음 받은 상품 중 검색어 조각만 맞는 것을 '추가 후보' 칸에.

- 쿠팡을 다시 부르지 않는다 (처음 받은 결과만 씀)
- 추천 후보에는 넣지 않는다 · 안내 줄 필수 (broaden 과 같은 선)
- 바꿔 쓸 말 표에 broaden 줄이 있으면 그쪽이 먼저 (test_choco_hoppang_broaden_2026_11_30.py)
"""
from __future__ import annotations

import pytest

from app.services.chat.service import ChatService
from app.services.commerce import coupang_gaps as cg
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

# 2026-11-30 23:2x 쿠팡 파트너스 검색 '초코호빵' 실제 응답 (scripts/coupang_search_probe.py)
REAL_TITLES = [
    "안흥 수제 초코 블랙 찐빵 어린이간식 초코빵 (500g 10입) 2봉",
    "안흥 전통발효반죽 수제 초코블랙 찐빵 20개",
    "[블루존] 오리온 붕어빵 3종세트 참붕어빵174g 우유슈크림맛232g 호떡품은붕어빵맛248g 몽실22g, 1박스, 혼합",
    "[로켓프레시] 삼립 발효미종 정통단팥 호빵",
    "삼립호빵 2026 단팥 고구마 야채 피자 4종 세트",
    "[로켓프레시] 삼립호빵 발효미종 듬뿍피자 호빵",
    "하이원푸드 미니 붕어빵 초코 (냉동)",
    "[로켓프레시] 오뚜기 츄러스 미니붕어빵 초코 (냉동)",
    "[로켓프레시] 무꼬뭐꼬 야채 모양 친구들 찐빵 (냉동)",
    "삼립 호빵 발효미종 단팥",
]
REAL = [_cp(t, 5000 + n * 100, n) for n, t in enumerate(REAL_TITLES, 1)]


@pytest.fixture
def no_table(tmp_path, monkeypatch):
    """바꿔 쓸 말 표를 비워 조각 경로만 본다."""
    p = tmp_path / "query_synonyms.csv"
    p.write_text("from,to,kind,when,note\n", encoding="utf-8")
    monkeypatch.setattr(cg, "SYNONYMS", p)
    monkeypatch.setattr(cg, "_rows_cache", None)
    monkeypatch.setattr(cg, "_cache", None)
    monkeypatch.setattr(cg, "similar_query", lambda q: None)
    monkeypatch.setenv("COUPANG_GAPS_DB", str(tmp_path / "gaps.sqlite3"))
    monkeypatch.setenv("COUPANG_GAPS", "on")
    monkeypatch.delenv("COUPANG_PARTIAL_ON_ZERO", raising=False)
    return p


def _lists(res):
    return {b["data"].get("title"): (b["data"].get("note"), [i["title"] for i in b["data"]["items"]])
            for b in res["blocks"] if b["type"] == "product_list"}


def test_query_parts():
    assert cg.query_parts("초코호빵", REAL_TITLES) == ["초코", "호빵"]          # 둘 다 4번 — 같으면 검색어 앞쪽 조각부터
    assert cg.query_parts("초코호빵", REAL_TITLES[3:6]) == ["호빵"]             # 많이 나온 순
    assert cg.query_parts("초코호빵", ["삼립 단팥 호빵"]) == ["호빵"]
    assert cg.query_parts("초코호빵", ["건전지 AA 4개"]) == []
    assert cg.query_parts("한우선물세트", ["사과 선물세트 3kg"]) == []        # 꾸밈 말만 맞으면 조각 아님
    assert cg.query_parts("저온압착 참기름", ["오뚜기 참기름 320ml"]) == ["참기름"]
    assert cg.query_parts("", REAL_TITLES) == [] and cg.query_parts("초코호빵", []) == []


def test_partial_products_only_in_extra_slot_without_new_calls(no_table, sqlite_db):
    shop = ByQuery({"초코호빵": REAL})
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="초코호빵 추천해줘")
    # 2026-12-08: 'ㅇㅇ빵' 결과에 이름이 든 상품이 적으면 띄어 쓴 말로 한 번 더 (실제로 칸쵸 초코호빵은 '초코호 빵'에서만 나왔다)
    assert shop.calls == ["초코호빵", "초코호 빵"]                           # 조각 후보를 위해서는 다시 부르지 않음
    lists = _lists(res)
    extra = {k: v for k, v in lists.items() if k and "추가 후보" in k}
    # 2026-12-01 조각별 칸 (섞지 않음) — 냉동을 뺀 뒤 '호빵' 4개·'초코' 2개라 많이 나온 '호빵' 칸이 먼저
    assert [k.split("—")[1].split("'")[1] for k in extra] == ["호빵", "초코"]
    (hop_note, hop), (choco_note, choco) = extra.values()
    assert all("초코" in t for t in choco) and all("호빵" in t for t in hop)
    assert any("초코 블랙 찐빵" in t for t in choco)
    items = choco + hop
    note = choco_note
    assert not any("냉동" in t for t in items)                              # 냉동은 찾지 않았으면 뺌
    assert not any("붕어빵 3종세트" in t for t in items)                    # 조각이 없는 상품은 뺌
    assert "넓은 말" in note and "추천이 아니에요" in note
    main = [t for k, (_, v) in lists.items() if not (k and "추가 후보" in k) for t in v]
    assert not main                                                         # 추천 후보는 그대로 0
    g = {r["query"]: r for r in cg.GapStore().overview(28)}["초코호빵"]
    assert g["filtered"] == 1 and g["partial"] == 1 and set(g["parts"][0].split("·")) == {"호빵", "초코"}
    assert g["alts"] == []                                                  # '다시 찾은 말'과 섞지 않음
    from app.services.commerce import synonym_learn as sl            # 2026-12-01 2단계: 칸마다 노출 1 (조각 출처)
    st = sl.LearnStore().stats("2026-01-01")
    assert st[("초코호빵", "호빵")]["shown"] == 1 and st[("초코호빵", "호빵")]["srcs"] == {"partial"}
    assert st[("초코호빵", "초코")]["shown"] == 1


def test_partial_switch_off(no_table, sqlite_db, monkeypatch):
    monkeypatch.setenv("COUPANG_PARTIAL_ON_ZERO", "off")
    svc = ChatService(sqlite_db, shopping=ByQuery({"초코호빵": REAL}), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="초코호빵 추천해줘")
    assert not any(k and "추가 후보" in k for k in _lists(res))


def test_unrelated_filler_shows_nothing(no_table, sqlite_db):
    """쿠팡이 맞는 상품이 없을 때 채우는 무관한 결과(건전지·클렌징 폼)는 조각도 없으니 보이지 않는다."""
    filler = [_cp("듀라셀 건전지 AA 20개", 15900, 1), _cp("클렌징 폼 150ml", 8900, 2)]
    svc = ChatService(sqlite_db, shopping=ByQuery({"초코호빵": filler}), recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message="초코호빵 추천해줘")
    assert not any(k and "추가 후보" in k for k in _lists(res))
