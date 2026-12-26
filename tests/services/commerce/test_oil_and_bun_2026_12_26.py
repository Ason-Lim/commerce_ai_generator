"""'참기름'의 1번이 '참고소한기름'이던 것, '4개입 380g'을 '용량이 없어'라고 하던 것 (2026-12-26 실제 상품 확인)."""

from __future__ import annotations

import pytest

from app.services.chat.explain import parse_weight, unclear_amount
from app.services.commerce import as_asked
from tests.services.chat.test_as_asked_2026_12_24 import _got, _titles

FAKE = "호은 참고소한기름 1.8L"
BUN = "[보아스몰] 삼립호빵 정통 단팥호빵 4개입 380g"


@pytest.mark.parametrize(
    ("query", "title", "off"),
    [
        ("참기름", FAKE, True),
        ("참기름", "옛날 참진한기름 1.8L", True),
        ("참기름", "참기름 향미유 1.8L", True),
        ("참기름", "참기름맛 김 20봉", True),
        ("참기름", "오뚜기옛날 참기름", False),
        ("참기름", "저온압착 볶음참깨 참 기름 300ml, 2개", False),
        ("참기름", "참기름 들기름 선물세트 300ml 2병", False),
        ("국산 참기름", "통참깨 참기름 320ml", False),
        ("들기름", "고소한 참기름 300ml", True),
        ("들기름", "저온압착 생들기름 300ml", False),
    ],
)
def test_oil_title(query, title, off):
    assert bool(as_asked.reader(query, f"{query} 추천해줘")(title)) is off


def test_real_sesame_oil_comes_first():
    shelf = [
        (FAKE, 15990),
        ("오뚜기옛날 참기름", 6980),
        ("현대방앗간 참기름 300ml, 2개", 17890),
        ("동명 참기름 700ml", 18900),
    ]
    p = _got("참기름 추천해줘", {"참기름": shelf})["picked"]
    assert FAKE not in _titles(p["picks"]) and FAKE in _titles(p["others"])
    assert as_asked.reader("식용유", "식용유 추천해줘") is None


@pytest.mark.parametrize(
    ("title", "grams"),
    [
        (BUN, 380),
        ("삼립 단팥호빵 380g 4개입", 380),
        ("삼립 호빵 90g 4개입", None),
        ("만두 500g 10개입", None),
    ],
)
def test_bun_weight_is_the_whole_pack(title, grams):
    assert parse_weight(title)["weight"] == grams


def test_unclear_weight_is_not_called_missing():
    assert unclear_amount("단팥 찐만두 4개입 380g") == "380g · 4개입"
    assert unclear_amount("단팥 찐만두") is None and unclear_amount("단팥 찐만두 380g") is None
    p = _got("만두 추천해줘", {"만두": [("고기 만두 4개입 380g", 9900), ("김치 만두 봉지", 11900)]})["picked"]
    said = " ".join(w["text"] for c in p["picks"] for w in c["why"])
    assert "380g · 4개입 표기만으로는 전체 중량을 알 수 없어" in said
    assert "상품명에 용량이 없어" not in said


def test_bun_answer_says_the_weight():
    p = _got("호빵 추천해줘", {"호빵": [(BUN, 11480), ("발효미종 단팥 호빵", 11780)]})["picked"]
    first = p["picks"][0]
    assert first["title"] == BUN and first["weight_g"] == 380 and first["role_label"] == "표시가 최저"
