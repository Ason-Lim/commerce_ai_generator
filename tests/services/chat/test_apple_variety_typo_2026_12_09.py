"""2026-12-09 GPT 검토 + 사용자 PDF '사과 품종별 …' → '강홈 사과를 추천해줘'.

- 앞 답에서 소개한 이름(감홍)의 오타면 고쳐 찾고 밝힌다 (후보가 하나일 때만 · 지역 이름은 고치지 않음)
- 설명한 품종과 상품 칸 품종을 맞춘다 — 답에 보여 준 품종만, 보여 준 순서로 찾는다
- '홍로 부사'처럼 품종이 둘 적힌 상품은 품종 칸에 넣지 않고 '품종 확인 필요'로 따로 ('여러 품종 구성'이라 단정하지 않음)
- 한 화면의 품종 칸들은 같은 단위(1kg당 또는 100g당)로
"""

from __future__ import annotations

from app.services.chat import name_typo
from tests.services.chat.test_season_variety import ByQuery, _svc, it, md

Q = "사과 품종별 맛있는 사과를 추천해줘"
TIPS = {"food": "사과", "tips": [],
        "varieties": [{"name": "부사", "note": "단맛 강하고 과육 단단"},
                      {"name": "홍로", "note": "산미와 단맛 균형"},
                      {"name": "감홍", "note": "당도 높고 향 진함"}]}


def _shop():
    return ByQuery({
        "부사": [it("꿀당도 가정용 햇 부사 사과, 1박스, 5kg", 17900), it("최고품질 경북 부사사과, 1박스, 4kg", 29900)],
        "홍로": [it("당도 높은 홍로 꿀사과 5kg", 11800),
                it("문경 특고당도 햇 홍로 부사 사과 5KG (대과), 1박스, 5KG", 18180)],
        "감홍": [it("문경 감홍 사과 2kg", 25900), it("감홍 사과 가정용 3kg", 29900)],
    })


def _titles(res):
    return {b["data"].get("title"): [i["title"] for i in b["data"]["items"]]
            for b in res["blocks"] if b["type"] == "product_list"}


def test_typo_rule():
    assert name_typo.fix("강홈 사과를 추천해줘", ["부사", "홍로", "감홍"]) == ("강홈", "감홍")
    assert name_typo.fix("부산 사과", ["부사", "홍로", "감홍"]) is None          # 지역 이름
    assert name_typo.fix("감홍 사과", ["감홍"]) is None
    assert name_typo.fix("강홈 사과", []) is None                                 # 앞서 소개한 이름이 없으면 고치지 않음


def test_variety_sections_match_explained_varieties_and_mixed_title_separated(sqlite_db):
    shop = _shop()
    svc = _svc(sqlite_db, shop, tips=TIPS)
    res = svc.handle(None, message=Q)
    boxes = _titles(res)
    assert [k for k in boxes if k.startswith(("부사", "홍로", "감홍"))] == ["부사 상품 2개", "홍로 상품 1개", "감홍 상품 2개"]
    assert boxes["품종 확인 필요 1개"] == ["문경 특고당도 햇 홍로 부사 사과 5KG (대과), 1박스, 5KG"]
    units = {u for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]
             for w in i.get("why") or [] for u in ("1kg당", "100g당") if u in w.get("text", "")}
    assert len(units) <= 1                                                          # 단위를 섞지 않음
    sid = res["session_id"]
    res2 = svc.handle(sid, message="강홈 사과를 추천해줘")
    assert "앞서 소개한 **감홍**을(를) 말씀하신 것으로 보고 찾았어요 ('강홈')" in md(res2)
    assert any("감홍" in q for q in shop.calls[-3:])
    assert any("감홍" in t for ts in _titles(res2).values() for t in ts)
