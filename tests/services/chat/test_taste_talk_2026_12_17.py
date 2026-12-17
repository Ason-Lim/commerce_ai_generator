"""맛·값을 말하는 말투('존맛탱'·'혜자')와 '있어?'는 검색어가 아니다 (2026-12-17 사용자 PDF)."""

from __future__ import annotations

import pytest

from app.services.chat.service import _talk_only, shopping_terms


@pytest.mark.parametrize("text, query", [
    ("존맛탱 간식 추천해 줘", "간식"),          # '존맛탱'으로 찾아 곰탕이 나왔다
    ("혜자 도시락 있어?", "도시락"),            # '혜자 도시락 있어'로 찾았다
    ("JMT 과자 추천", "과자"),
    ("혜자로운 과자 추천해 줘", "과자"),
    ("맛있는 간식 추천해 줘", "간식"),          # '맛있'으로 찾았다
    ("사과 있어?", "사과"),
    ("김혜자 도시락", "김혜자 도시락"),         # 상품 이름은 그대로
    ("두바이 쫀득쿠키", "두바이 쫀득쿠키"),
])
def test_query(text, query):
    assert shopping_terms(text)[0] == query


@pytest.mark.parametrize("text", ["존맛탱 추천해 줘", "존맛탱 뭐 있어?", "맛있는 거 추천해 줘", "혜자템 추천해 줘"])
def test_no_food_name_asks_back(sqlite_db, text):
    from tests.dialog_eval.world import World

    got = World(sqlite_db).ask(text)
    assert got["stage"] == "clarify_product" and not got["items"]
    assert "어느 쪽이 당기세요" in got["text"]


def test_food_name_is_not_talk():
    assert not _talk_only("도시락 있어") and not _talk_only("") and not _talk_only(None)
