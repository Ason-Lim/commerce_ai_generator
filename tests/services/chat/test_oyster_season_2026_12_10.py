"""삼배체굴 (2026-12-10 사용자 PDF '평일 저녁 반찬으로 삼배체굴 괜찮은 거 2~3개' · GPT 검토).

PDF: 12월에 상품명 '여름 제철' 하프쉘 1kg이 첫 추천 · 하프쉘 1kg과 껍데기째 5kg(12-15미)을 100g당으로 견줘 '단가 최저' ·
껍데기째 무게를 KAMIS 굴 시세와 견줘 '45% 낮아요'.
"""
from __future__ import annotations

from app.services.chat import explain
from app.services.public_price import kamis

HALF = "자연산 바위굴 하프쉘 손질완료 생굴 삼배체굴 여름 제철 1kg, 1개, 1kg"
WHOLE = "통영 산지직송 사계절 대왕 삼배체굴 바위굴, 1개, 삼배체5kg(12-15미)"
SHUCKED = "통영 깐굴 생굴 1kg"


def _card(title, price):
    return explain.enrich({"title": title, "price": price, "mall": "쿠팡", "shipping_fee": None, "total": None}, {})


def test_season_claim_against_month():
    assert explain.season_mismatch(HALF, month=12) == "여름"
    assert explain.season_mismatch(HALF, month=7) is None
    assert explain.season_mismatch(WHOLE, month=12) is None                 # '사계절'은 계절 주장이 아님
    assert explain.season_mismatch(HALF, ask="여름 제철 굴", month=12) is None   # 손님이 그 계절을 말함
    assert explain.season_mismatch("겨울 제철 통영 굴 1kg", month=1) is None
    assert explain.season_now(12) == "겨울" and explain.season_now(4) == "봄"


def test_oyster_forms():
    assert explain.oyster_form(HALF) == "half"
    assert explain.oyster_form(WHOLE) == "whole"
    assert explain.oyster_form(SHUCKED) == "shucked"
    assert explain.oyster_form("삼배체굴 1kg") is None


def test_summer_labeled_oyster_is_not_the_lead_in_winter(monkeypatch):
    monkeypatch.setattr(explain, "season_now", lambda month=None: "겨울")
    out = explain.choose([_card(HALF, 13000), _card(SHUCKED, 18000)], ask="평일 저녁 반찬으로 삼배체굴 괜찮은 거")
    assert out["picks"][0]["title"] == SHUCKED
    held = next(c for c in out["others"] + out["picks"] if c["title"] == HALF)
    assert any("여름 제철" in w["text"] for w in held.get("why") or [])


def test_different_oyster_forms_are_not_ranked_per_100g(monkeypatch):
    monkeypatch.setattr(explain, "season_now", lambda month=None: "여름")
    out = explain.choose([_card(HALF, 13000), _card(WHOLE, 36700), _card(SHUCKED, 18000), _card("남해 깐굴 500g", 9500)],
                         ask="삼배체굴")
    every = out["picks"] + out["others"]
    value = next((c for c in every if c.get("role") == "value"), None)
    assert value is None or explain.oyster_form(value["title"]) == "shucked"       # 깐 굴끼리만 단가 최저
    whole = next(c for c in every if c["title"] == WHOLE)
    assert whole.get("per100g") is None


RAW = {"error_code": "000", "price": [
    {"product_cls_code": "01", "category_name": "수산물", "productName": "굴/굴", "unit": "1kg",
     "dpr1": "23,810", "lastest_day": "2026-12-09"}]}


def test_kamis_skips_shell_on_oysters():
    rows = kamis.parse(RAW)
    assert kamis.reference({"title": HALF, "price": 13000, "weight_g": 1000}, rows) is None
    assert kamis.reference({"title": WHOLE, "price": 36700, "weight_g": 5000}, rows) is None
    r = kamis.reference({"title": SHUCKED, "price": 18000, "weight_g": 1000}, rows)
    assert r is not None and r["item"] == "굴"


# ── GPT 검토 남은 것 (2026-12-10 13:47) ─────────────────────────────────────────
def test_conflicting_title_claims_are_flagged_not_confirmed():
    assert explain.title_conflicts(HALF) and "양식 품종" in explain.title_conflicts(HALF)[0]
    assert explain.title_conflicts(WHOLE) == []
    out = explain.choose([_card(HALF, 13000), _card(SHUCKED, 18000)], ask="삼배체굴")
    half = next(c for c in out["picks"] + out["others"] if c["title"] == HALF)
    assert any("자연산" in w["text"] and "확인" in w["text"] for w in half["why"])


def test_naver_links_do_not_use_bulk_candidate_weight():
    from app.services.chat.service import naver_search_links

    bulk = dict(_card(WHOLE, 36700), role="value")
    qs = [q for q, _ in naver_search_links("삼배체굴", "평일 저녁 반찬으로 삼배체굴 괜찮은 거 2~3개 추천해 줘", [bulk])]
    assert "삼배체굴 5kg" not in qs
    small = dict(_card(SHUCKED, 18000), role="value")
    assert "굴 1kg" in [q for q, _ in naver_search_links("굴", "굴 추천해 줘", [small])]
    said = [q for q, _ in naver_search_links("굴", "굴 2kg 추천해 줘", [bulk])]
    assert "굴 2kg" in said                                   # 손님이 말한 중량은 그대로


def test_oyster_cooking_question():
    from app.services.chat.service import _oyster_question

    cards = [_card(HALF, 13000), _card(SHUCKED, 18000)]
    q = _oyster_question("평일 저녁 반찬으로 삼배체굴 괜찮은 거 2~3개 추천해 줘", cards)
    assert q and "알맹이" in q[0]["data"]["md"]
    assert _oyster_question("굴전 할 깐굴 추천해 줘", cards) is None          # 조리법·형태를 말함
    assert _oyster_question("굴 추천해 줘", [_card(SHUCKED, 18000)]) is None  # 깐 굴만 — 물을 필요 없음
    assert _oyster_question("굴비 추천해 줘", cards) is None


def test_chat_shows_question_and_keeps_two_or_three(make_service, shopping, monkeypatch):
    import json

    monkeypatch.setattr(explain, "season_now", lambda month=None: "겨울")
    shopping.items = [{"product_name": t, "price": p, "product_url": f"https://shop.example.com/{i}",
                       "platform_name": "coupang"} for i, (t, p) in enumerate([(HALF, 13000), (WHOLE, 36700),
                                                                               ("통영 삼배체굴 깐굴 1kg", 18000)])]
    res = make_service().handle(None, message="평일 저녁 반찬으로 삼배체굴 괜찮은 거 2~3개 추천해 줘")
    body = json.dumps(res["blocks"], ensure_ascii=False)
    assert "알맹이를 쓰실 건가요" in body
    assert "삼배체굴 5kg" not in body
    assert "45% 낮아요" not in body
