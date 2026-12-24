"""2026-12-24 실제 사이트 — '무설탕 과자 추천해 줘'에 일반 과자만 나오고, 안내의 '④'가 화면의 ③이었다."""

from __future__ import annotations

import re

import pytest

from app.services.chat.service import shopping_terms
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_shop_ask_2026_12_16 import svc

PLAIN = [("포카칩 꼬북칩 과자세트 10종", 13800), ("곽과자 12종세트", 20800), ("미니봉지 과자세트 25종", 27480)]


def _ai(word):
    return lambda _text: {"keyword": word}


@pytest.fixture
def ask(sqlite_db):
    def _ask(rows, say, word=None):
        s, shop = svc(sqlite_db, {})
        if word:
            s.keyword_extractor = _ai(word)
        shop.table = type("T", (dict,), {"get": lambda self, q, d=None: [_cp(t, p, i) for i, (t, p) in enumerate(rows, 1)]})()
        return s.handle(None, message=say)["blocks"], shop.calls

    return _ask


def _items(blocks):
    return [it for b in blocks if b["type"] == "product_list" for it in b["data"]["items"]]


@pytest.mark.parametrize("say, word, query", [
    ("무설탕 과자 추천해 줘", "과자", "무설탕 과자"), ("유기농 무설탕 과자 하나 추천해 줘", "과자", "유기농 무설탕 과자"),
    ("글루텐 프리 과자 추천해 줘", "과자", "글루텐프리 과자"), ("무설탕 과자 추천해 줘", "무설탕 과자", "무설탕 과자"),
    ("무설탕 말고 그냥 과자 추천해 줘", "과자", "과자"), ("아이랑 먹을 과자 추천해 줘", "과자", "과자"),
])  # fmt: skip
def test_condition_word_survives_the_ai_keyword(say, word, query):
    assert shopping_terms(say, _ai(word))[0] == query


def test_labelled_goods_first(ask):
    blocks, calls = ask([*PLAIN, ("무설탕 통곡물 과자 200g", 29000)], "무설탕 과자 추천해 줘", "과자")
    assert calls == ["무설탕 과자"]
    assert _items(blocks)[0]["title"] == "무설탕 통곡물 과자 200g"
    assert "상품명에는 **'무설탕'** 표기가 없어요" not in str(blocks)


def test_says_so_when_nothing_is_labelled(ask):
    blocks, _calls = ask(PLAIN, "무설탕 과자 추천해 줘", "과자")
    assert _items(blocks) and "상품명에는 **'무설탕'** 표기가 없어요" in str(blocks)


def test_note_number_matches_the_screen(ask):
    blocks, _calls = ask([("글루텐프리 동전 쌀 두부과자", 9800), ("구운양파맛 글루텐프리 과자", 13990), ("라라누룽지 무가당 쌀과자", 9100),
                          ("찹쌀 누룽지과자 대용량 30봉 글루텐프리", 8900)], "글루텐 빼고 간식 추천해줘")  # fmt: skip
    items = _items(blocks)
    assert [it["rank"] for it in items] == [1, 2, 3, 4] and "대용량" in items[-1]["title"]
    said = re.search(r"\*\*([①-⑳])은\*\* 상품명에 '글루텐프리' 표기가 없어", str(blocks))[1]
    assert items[ord(said) - 0x2460]["title"] == "라라누룽지 무가당 쌀과자"
