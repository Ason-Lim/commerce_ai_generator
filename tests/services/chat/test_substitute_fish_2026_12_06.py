"""2026-12-06 GPT 검토 — '대방어가 비싼데 비슷한 생선을 추천해 주세요' 답 고치기.

1) 대체 요청은 다른 어종 후보로 (대방어 상품을 다시 보여 주지 않음). 더 싸다고 단정하지 않음.
2) 생선 상품명의 '[10kg이상]'은 고기 크기 — 대용량 아님.  '400g 사면 100g 추가증정! 총 500g'은 산 양 400g.
3) 대체 후보 이유에 '검색 결과 앞쪽' 대신 '추가 검색 결과', 표기가 있으면 '표기 없음'이라 하지 않음.
4) 시세: 배수('12배') 표현 없음, 늦은 자료는 '시세 참고'.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import explain as E
from app.services.chat import season_picks as sp
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp, md

DEC = dt.date(2026, 12, 6)
ASK = "대방어가 비싼데 비슷한 생선을 추천해 주세요"


# ── 1. 대체 요청 ──
@pytest.mark.parametrize("text", [ASK, "방어 대신 먹을 회", "대방어랑 비슷한 횟감", "대방어 대체할 만한 생선"])
def test_substitute_excludes_base_fish(text):
    p = sp.detect(text, DEC)
    assert p and p["substitute"]["base"] in ("대방어", "방어")
    names = [r["name"] for r in p["items"]]
    assert not any("방어" in n for n in names)


def test_similar_taste_first_and_premium_last_when_pricy():
    p = sp.detect(ASK, DEC)
    names = [r["name"] for r in p["items"]]
    assert names[0] == "고등어"  # 기름진·고소 둘 다 겹침
    assert names[-1] == "줄가자미 (이시가리)"  # 가격 부담을 말했으면 고급 횟감은 맨 뒤
    assert p["substitute"]["pricy"] is True


def test_taste_word_overrides_base_taste():
    p = sp.detect("대방어 비슷한데 담백한 걸로", DEC)
    assert p["items"][0]["name"] == "참돔"


@pytest.mark.parametrize(
    "text", ["대방어 대신 참돔 추천", "대방어 필렛 추천", "갈치 대신 생선", "참돔이랑 방어 비슷한 거"]
)
def test_not_substitute(text):
    p = sp.detect(text, DEC)
    assert p is None or not p.get("substitute")


def test_intro_shows_similar_and_different_without_cheaper_claim():
    text = sp.intro(sp.detect(ASK, DEC))
    assert text.startswith("**대방어 대신**")
    assert "비슷한 점: 기름진·고소" in text and "다른 점: 담백·쫄깃" in text
    assert "같은 중량·손질 상태의 가격" in text
    for w in ("더 싸", "저렴해요", "싸요", "가성비"):
        assert w not in text


def test_turn_searches_other_fish_not_daebangeo(sqlite_db):
    shop = ByQuery(
        {
            "고등어회": [_cp("고등어회 300g", 15000, 1)],
            "돌돔회": [_cp("줄돔 돌돔회 300g", 30000, 2)],
            "참돔회": [_cp("국내산 참돔회 500g", 30000, 3)],
        }
    )
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message=ASK)
    assert res["stage"] == "season_picks"
    assert shop.calls == ["고등어회", "돌돔회", "참돔회"]
    assert not any("방어" in q for q in shop.calls)
    assert "대방어 대신" in md(res)
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert chips[0] == "대방어 가격 낮은 순으로 보여 줘"  # 같은 어종을 싸게 사는 길은 따로


# ── 2. 중량 ──
def test_bracket_size_tag_is_not_purchase_weight():
    for t in ("[10kg이상] 자연산 대방어회 대방어 필렛", "자연산 대방어회 필렛 10kg이상", "대방어 필렛 (8kg 이상)"):
        assert E.parse_weight(t)["weight"] is None, t
    assert E.parse_weight("절임배추 10kg 이상")["weight"] == 10000  # 생선이 아니면 그대로
    assert E.parse_weight("방어 필렛 1kg이상")["weight"] == 1000  # 3kg 미만은 판매량일 수 있음


def test_bonus_with_total_uses_paid_amount():
    t = "제철 대방어회 원물 8-10kg이상급 400g 사면 100g 추가증정! 총 500g + 초장서비스 자연산 대방어"
    w = E.parse_weight(t)
    assert (w["weight"], w["kind"]) == (400, "bonus_paid")
    note = E.weight_note(t)
    assert note["kind"] == "bonus" and "총 500g" in note["detail"] and "400g 기준" in note["detail"]
    assert E.parse_weight("고구마 3kg+1kg 증정")["weight"] is None  # 총량이 없으면 예전처럼 쓰지 않음
    assert E.parse_weight("방어회 400g + 100g 증정 총 600g")["weight"] is None  # 합이 안 맞으면 쓰지 않음


def test_bulk_not_flagged_for_fish_size_tag():
    card = {"title": "[10kg이상] 자연산 대방어회 대방어 필렛", "price": 36200}
    E.enrich(card, {})
    assert card["weight_g"] is None and E.bulk_size(card) is None


# ── 3. 대체 후보 이유 ──
def test_alt_reason_is_not_search_position_and_mentions_bonus():
    ref = {"title": "필렛 대방어 500g", "price": 35100, "role": "value"}
    E.enrich(ref, {})
    no_w = {"title": "통영 제철 활어 중방어 대방어회 필렛 횟감", "price": 26900}
    E.enrich(no_w, {})
    bonus = {"title": "대방어회 3kg+1kg 증정", "price": 90000}
    E.enrich(bonus, {})
    a, b = E._alt_text(no_w, ref), E._alt_text(bonus, ref)
    assert "검색 결과 앞쪽" not in a + b
    assert a.startswith("추가 검색 결과 · 중량 미확인")
    assert "증정분이 있어요" in b and "표기가 없어" not in b


# ── 5. 중량 모르는 상품은 추천 자리에서 뺌 (2026-12-06 사용자 결정) ──
def test_weightless_products_go_to_others_when_ranked_by_100g():
    titles = [
        ("남해안 자연산 제철 필렛 대방어 500g, 1세트, 초장세트", 35100),
        ("통영 제철 활어 중방어 대방어회 필렛 횟감", 26900),
        ("동해대장 방어회 방어 필렛 두툼하고 적심적은 당일 손질 자연산 회", 27600),
        ("제철 대방어회 원물 8-10kg이상급 400g 사면 100g 추가증정! 총 500g", 29800),
        ("축양(양식) 대방어회 500g (초장세트 포함) 1세트, 500g", 35900),
        ("국내산 중방어 필렛 손질 방어회 횟감 제철 방어, 1개, 600g", 55900),
        ("[10kg이상] 자연산 대방어회 대방어 필렛", 36200),
    ]
    cards = []
    for t, p in titles:
        c = {"title": t, "price": p}
        E.enrich(c, {})
        cards.append(c)
    got = E.choose(cards, ask="대방어")
    assert [p["price"] for p in got["picks"]] == [35100, 29800, 35900, 55900]
    assert all(p.get("per100g") for p in got["picks"])
    assert {26900, 27600, 36200} <= {c["price"] for c in got["others"]}
