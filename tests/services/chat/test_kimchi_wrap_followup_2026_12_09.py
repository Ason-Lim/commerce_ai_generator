"""2026-12-09 사용자 PDF('마늘은 집에 있어' · '딸기 추천해 줘') + GPT 검토 — 기억한 조건을 답에 일관되게.

- 김장 중 '전라도식으로 할게' → 담그는 방식만 바꾼다 (전에는 '전라도식 할게'로 검색해 완제품 김치)
- '마늘은 집에 있어' → 보유만 확인 — 추가 구매에서는 빼 두고, 레시피에는 그대로, 말한 재료의 양만 묻는다 → '500g 정도' 기억
- '인절미에 넣을 딸기 추천해 줘' 첫 요청부터 인절미용(단단한 품종 먼저)
- 잼 빼기는 다른 단맛 재료로 바꾸지 않는다
- 품종 칸 사유는 칸에 보이는 상품끼리만 견준다
"""

from __future__ import annotations

from app.services.chat import convo_ctx
from tests.services.chat.test_convo_ctx_2026_12_08 import BAECHU, STRAW, _md, _svc


def test_intents():
    assert convo_ctx.kimchi_intent("전라도식으로 할게") == {"kind": "region", "region": "전라도"}
    assert convo_ctx.kimchi_intent("경상도식으로 담글게요") == {"kind": "region", "region": "경상도"}
    assert convo_ctx.kimchi_intent("전라도 김치 추천해 줘") is None
    assert convo_ctx.kimchi_intent("500g 정도", {"ask_amount": ["마늘"]})["kind"] == "amount"
    assert convo_ctx.kimchi_intent("500g 정도", {}) is None
    got = convo_ctx.kimchi_intent("마늘 1kg 있어", {})
    assert got and got["kind"] == "amount" and got["item"] == "마늘" and got["unit"] == "kg"


def test_kimchi_region_have_amount(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    sid = svc.handle(None, message="절임배추 20kg 사서 김장하려고 해")["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message="전라도식으로 할게")
    assert res["stage"] == "kimchi_region" and len(shop.calls) == n                 # 검색하지 않음
    assert "**전라도식**으로 직접 담그는 기준" in _md(res) and "완제품 김치를 찾지 않고" in _md(res)
    conds = next(b["data"]["items"] for b in res["blocks"] if b["type"] == "conditions")
    assert "전라도식" in conds and "직접 담그기" in conds
    res = svc.handle(sid, message="마늘은 집에 있어")
    md = _md(res)
    assert "우선 추가 구매 추천에서는 빼 둘게요" in md and "레시피에는 마늘을 그대로" in md
    assert "**마늘은 대략 얼마나 있으세요?**" in md and "고춧가루·새우젓" in md and "양까지 알려 주시면" not in md
    res = svc.handle(sid, message="500g 정도")
    assert res["stage"] == "kimchi_amount" and "**마늘 약 500g** 있다고 기억할게요" in _md(res)
    assert "충분한지는 지금 정해 드리지 않고" in _md(res)


def test_wrap_first_request_uses_purpose_and_skip_no_substitute(sqlite_db):
    svc, _shop = _svc(sqlite_db, STRAW)
    res = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")
    md = _md(res)
    assert "인절미 속에 넣을 딸기를 찾으시는 거죠" in md
    assert "실제 단단함·숙도·크기를 확인한 건 아니에요" in md or "인절미에 맞춰 먼저 볼 품종" not in md
    sid = res["session_id"]
    res = svc.handle(sid, message="잼은 안 넣을 거야.")
    assert "다른 단맛 재료(설탕·꿀 등)로 바꿔 넣지는 않아요" in _md(res)
    res = svc.handle(sid, message="딸기 추천해 줘")
    assert "**인절미용 조건**(단단한 품종 먼저·잼 빼기)을 반영해 다시 골랐어요" in _md(res)


def test_variety_section_reasons_refer_to_shown_cards(sqlite_db):
    from tests.services.chat.test_season_variety import ByQuery, it
    from tests.services.chat.test_season_variety import _svc as vsvc

    tips = {"food": "딸기", "tips": [], "varieties": [{"name": "금실", "note": "단단한 편"}]}
    shop = ByQuery({"금실": [it("금실 딸기 500g", 18400), it("금실딸기 2kg", 73000), it("금실 딸기 중과", 15800),
                             it("금실 딸기 1kg 대과", 30000), it("금실 딸기 750g", 22000)]})
    res = vsvc(sqlite_db, shop, tips=tips).handle(None, message="딸기 품종별로 추천해줘")
    box = next(b["data"] for b in res["blocks"] if b["type"] == "product_list" and (b["data"].get("title") or "").startswith("금실"))
    n = len(box["items"])
    whys = [w["text"] for i in box["items"] for w in i.get("why") or []]
    assert not any(f"후보 {k}개" in w for w in whys for k in range(n + 1, 10))   # 화면에 없는 후보 수를 말하지 않음
