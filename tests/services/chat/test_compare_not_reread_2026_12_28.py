"""2026-12-28 실제 사이트: '훈제연어 상품 비교'를 네 번 물으면 한 번은 비교표 대신 새 검색이 나왔다.

비교표인지 보기 전에 AI 가 문장을 먼저 읽고 상품 찾기로 답한 것 — 방금 보여 준 상품이면 AI 에 묻지 않는다.
"""

from app.services.chat import first_read as fr
from app.services.chat import product_compare
from tests.services.chat.test_steak_compare_2026_12_07 import _svc


def _reads_as_find(calls):
    def ask(text):
        calls.append(text)
        return {"confidence": "high", "act": "find", "new": True, "kinds": ["스테이크"]}

    return ask


def test_compare_card_sentence_is_not_read_by_ai(sqlite_db, monkeypatch):
    svc, _ = _svc(sqlite_db, monkeypatch)
    sid = svc.handle(None, message="스테이크 5만원 이하 추천해 줘")["session_id"]
    say, calls = "스테이크 상품 비교", []
    assert fr.worth(say, svc._load(sid)[0])  # 막지 않으면 AI 가 읽는 말이다
    svc.first_reader = _reads_as_find(calls)
    assert svc.handle(sid, message=say)["stage"] == "product_compare" and not calls


def test_food_not_shown_yet_is_not_a_table():
    assert not product_compare.asks_shown("훈제연어 상품 비교", {})
    assert not product_compare.asks_shown("훈제연어 상품 비교", {"seen": [{"query": "만두", "cards": [{}]}]})
    assert not product_compare.asks_shown("훈제연어 추천해줘", {"seen": [{"query": "훈제연어", "cards": [{}]}]})
