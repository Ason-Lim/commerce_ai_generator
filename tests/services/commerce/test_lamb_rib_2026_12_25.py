"""'양갈비'의 1번이 배 쪽 '램 플랩'이던 것 — 랙·찹을 먼저, 다른 부위는 까닭을 적어 뒤로 (as_asked._other_lamb)."""

from __future__ import annotations

import pytest

from app.services.commerce import as_asked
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
