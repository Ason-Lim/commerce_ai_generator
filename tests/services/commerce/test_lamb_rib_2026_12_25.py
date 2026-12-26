"""'양갈비'의 1번이 배 쪽 '램 플랩'이던 것 — 랙·찹을 먼저, 다른 부위는 까닭을 적어 뒤로 (as_asked._other_lamb)."""

from __future__ import annotations

import pytest

from app.services.commerce import as_asked
from app.services.public_price import kamis
from tests.services.chat.test_as_asked_2026_12_24 import _got, _titles

FLAP = "[행복미트] 호주산 양고기 통갈비 고기+뼈 램 플랩 Lamb flaps 2kg [당일발송], 2kg, 1개"
RACK = "램스푸드 냉장 양고급갈비 프리미엄 양숄더랙 호주산, 1개, 500g"
FINGER = "램스푸드 냉동고급늑간살 호주산 프리미엄 양고기 캠핑용 홈파티 고급갈비살, 1개, 500g"


@pytest.mark.parametrize(
    ("title", "off"),
    [
        (FLAP, True),
        (FINGER, True),
        ("호주산 양꼬치용 양고기 1kg", True),
        ("양고기 어깨살 정육 500g", True),
        (RACK, False),
        ("프렌치랙 양갈비 어깨살 포함 1kg", False),
        ("호주산 램찹 500g", False),
        ("냉장 양갈비 500g 안심포장", False),
    ],
)
def test_title(title, off):
    assert bool(as_asked.reader("양갈비", "크리스마스 양갈비, 5만 원 안에서 추천해 줘")(title)) is off


def test_other_questions_are_left_alone():
    for query in ("양고기", "소갈비", "돼지갈비", "양꼬치", "양념갈비"):
        look = as_asked.reader(query, f"{query} 추천해줘")
        assert look is None or not look(FLAP), query


def test_rack_comes_first_and_the_flap_says_why():
    p = _got("양갈비 5만원 이하 추천해줘", {"양갈비": [(FLAP, 49900), (RACK, 27900), (FINGER, 28900)]})["picked"]
    assert _titles(p["picks"]) == [RACK]
    assert {FLAP, FINGER} <= set(_titles(p["others"]))
    assert "플랩" in " ".join(w["text"] for c in p["others"] for w in c["why"])


def test_lamb_is_not_compared_with_beef_price():
    row = {"item": "수입 소고기", "kind": "갈비(호주산)", "cls": "소매", "measure": "g", "amount": 100, "price": 4500}
    rows = [dict(row, unit="100g", day="2026-12-24")]
    for title in (FLAP, "호주산 냉장 생 양갈비 양마호크 800g", "호주산 양갈비 프렌치랙 500g", "Lamb 갈비 호주산 500g"):
        assert kamis.reference({"title": title, "price": 20000, "weight_g": 500}, rows) is None, title
    beef = kamis.reference({"title": "호주산 소고기 갈비 500g", "price": 20000, "weight_g": 500}, rows)
    assert beef and beef["item"] == "수입 소고기"


NO_SIZE = "100% 손질 양고기 숄더랙 프렌치렉 양갈비 구이용"
SIZED = "호주산 냉장 생 양갈비 양마호크 800g"


def test_the_one_with_a_known_size_comes_first():
    p = _got("양갈비 5만원 이하 추천해줘", {"양갈비": [(NO_SIZE, 19900), (SIZED, 28900), (FLAP, 49900)]})["picked"]
    assert _titles(p["picks"]) == [SIZED, NO_SIZE]
    assert "용량을 확인한" in p["picks"][0]["why"][0]["text"]
    assert p["picks"][1]["role_label"] == "표시 가격 · 용량 확인 필요"


def test_known_size_is_not_pushed_ahead_when_much_dearer():
    p = _got("양갈비 추천해줘", {"양갈비": [(NO_SIZE, 19900), (SIZED, 58900)]})["picked"]
    assert _titles(p["picks"])[0] == NO_SIZE
