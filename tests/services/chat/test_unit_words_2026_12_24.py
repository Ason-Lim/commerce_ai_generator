"""2026-12-24 실제 사이트 — '1키로'를 중량으로 못 읽어 '단가 최저'가 틀렸고, 더 싼 상품을 '추천 상품보다 높다'고 했다."""

from __future__ import annotations

import pytest

from app.services.chat import explain
from app.services.chat.service import _head_split


@pytest.mark.parametrize("title, grams", [
    ("세인트 제로 크래커 호밀맛 1키로 완전 무설탕 당류0g 대체당", 1000), ("절임배추 20킬로그램", 20000), ("고춧가루 500그램", 500),
    ("쌀 10키로, 2개", 20000), ("현미 1.5킬로", 1500), ("과자 300g 당류 5g", 300), ("제로 젤리 0g", None), ("하루 500킬로칼로리 식단", None),
    ("사과 5kg", 5000), ("5kg 10kg 사과", None), ("흑당 500g", 500),
])  # fmt: skip
def test_weight_words(title, grams):
    assert explain.parse_weight(title)["weight"] == grams


def _cards(rows):
    return [explain.enrich({"title": t, "price": p, "mall": "쿠팡", "shipping_fee": None, "total": None}, {}) for t, p in rows]


def test_cheapest_per_100g_is_first():
    rows = [("구운 무설탕 두부과자, 10개, 45g", 17400), ("제로 크래커 1키로 무설탕 당류0g", 12500)]
    got = explain.choose(_cards(rows), ask="무설탕 과자")
    assert "1키로" in got["picks"][0]["title"] and got["picks"][0]["role"] == "value"


def _pick(title, per, **kw):
    return dict({"title": title, "per100g": per, "price": 1000, "key": title}, **kw)


@pytest.mark.parametrize("prices, said", [((6300, 6611), "①보다 높아"), ((9000, 9500), "추천 상품보다 높아")])
def test_not_called_pricier_than_every_pick(prices, said):
    picked = {"picks": [_pick("a", 5918, role="value"), _pick("b", None), _pick("c", 8183), _pick("d", 6855)],
              "others": [_pick("e", None), _pick("f", prices[0]), _pick("g", prices[1])], "unit": "100g"}  # fmt: skip
    _short, more = _head_split("김", 7, 4, picked)
    assert f"**⑥·⑦은** 중량은 확인됐지만 100g당 가격이 {said}" in more


def test_bulk_is_named_when_counting_labels():
    rows = [("글루텐프리 두부과자", 9800), ("글루텐프리 양파 과자", 13990), ("쌀과자", 9100), ("누룽지과자 대용량 30봉 글루텐프리", 8900)]
    got = explain.choose(_cards(rows), ask="글루텐프리 과자")
    short, _more = _head_split("글루텐프리 과자", 4, len(got["picks"]), got)
    assert "대용량 1개는 따로 두고, 상품명에 '글루텐프리' 표기가 있는 2개를" in short
