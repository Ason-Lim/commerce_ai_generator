"""2026-12-08 GPT '고객 질문 → 답변 예시 50개' 점검 — 앞 목록을 두고 하는 이어지는 말이 새 검색으로 새지 않는지.

번호는 예시 문서 번호. 앞 목록은 단감(가격 기준 목록) 또는 통밀 주머니빵.
"""

from __future__ import annotations

import pytest

from app.services.chat import shop_faq
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping
from tests.services.chat.test_purpose_followup_2026_12_08 import DANGAM
from tests.services.chat.test_whole_wheat_pocket_2026_12_08 import POCKET


def _items(rows):
    return [{"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
            for i, (t, p) in enumerate(rows)]


def _run(sqlite_db, rows, setup, q):
    shop = FakeShopping(items=_items(rows))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                      food_tips=lambda t: {"food": "", "tips": ["일반 정보 한 줄이에요"]})
    sid = svc.handle(None, message=setup)["session_id"]
    n = len(shop.calls)
    res = svc.handle(sid, message=q)
    md = "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))
    return res, len(shop.calls) - n, md


DANGAM_FOLLOW = [
    (15, "왜 두 번째를 골랐어?", "card_question", "추천 카드에 적은 근거"),
    (16, "첫 번째는 몇 kg야?", "card_question", "**10kg**"),
    (19, "둘이 뭐가 달라?", "product_compare", "비교했어요"),
    (28, "100g당 싼 게 무조건 좋아?", "method_question", "필요한 양보다 많으면"),
    (29, "시세보다 싸면 좋은 상품이야?", "method_question", "값만 나란히"),
    (31, "더 저렴한 걸로.", "shopping_followup", "가격 낮은 순"),
    (32, "작은 걸로 보여줘.", "clarify_small", "포장량(중량)이 적은 상품"),
    (36, "국산으로만.", "shopping_followup", "'국산·국내산' 표기"),
    (37, "샐러드에 몇 번만 쓸 거야.", "purpose", "몇 번만 쓰신다면"),
    (48, "다른 판매처도 비교해 줘.", "method_question", "쿠팡 상품만"),
    (49, "왜 상품이 안 나와?", "why_empty", "보여 드렸어요"),
]


@pytest.mark.parametrize("no,q,stage,phrase", DANGAM_FOLLOW)
def test_dangam_followups_use_shown_list(sqlite_db, no, q, stage, phrase):
    res, searched, md = _run(sqlite_db, DANGAM, "단감 추천", q)
    assert res["stage"] == stage, (no, res["stage"])
    assert searched == 0, no
    assert phrase in md, (no, md[:300])


POCKET_FOLLOW = [
    (23, "냉동이면 별로야?", "method_question", "보관·해동 안내"),
    (24, "100% 통밀이라는 건 확실해?", "method_question", "원재료명 및 함량"),
    (25, "포켓빵은 어떻게 먹어?", "food_info", "검색 결과예요"),
    (26, "같은 상품인데 왜 가격이 달라?", "method_question", "판매 항목"),
    (30, "후기가 많으면 인기 있는 거지?", "method_question", "후기 수가 없어서"),
]


@pytest.mark.parametrize("no,q,stage,phrase", POCKET_FOLLOW)
def test_pocket_followups_explain_without_search(sqlite_db, no, q, stage, phrase):
    res, searched, md = _run(sqlite_db, POCKET, "통밀주머니빵 추천해줘", q)
    assert res["stage"] == stage, (no, res["stage"])
    assert searched == 0, no
    assert phrase in md, (no, md[:300])


def test_multiply_question_answers_total():
    got = shop_faq.faq("400g 3개면 총 얼마야?")
    assert "3개면 총 1.2kg" in got and "상품명의 중량이 전체 중량일 수도" in got


def test_retry_reruns_last_question(sqlite_db):
    res, searched, md = _run(sqlite_db, DANGAM, "단감 추천", "다시 해줘")
    assert searched >= 1 and res["stage"] == "shopping"
    assert "'다시 해줘'" not in md


@pytest.mark.parametrize("text", ["단감 추천해줘", "냉동 블루베리 추천", "국산 참기름 추천해줘", "작은 사과 추천해줘",
                                  "샐러드 추천해줘"])
def test_new_searches_are_not_caught(text):
    assert shop_faq.faq(text) is None
    assert not shop_faq.COMPARE_ASK.search(text) and not shop_faq.RETRY_ASK.search(text)
    assert not shop_faq.SMALL_ASK.search(text)              # '작은 사과 추천해줘'는 새 검색 (품목을 말함)
