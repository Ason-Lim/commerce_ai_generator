"""2026-12-17 사용자 확인: 1큰술 15mL · 1작은술 5mL · '작은 한큰술' 2.5~5mL + 재료별 1큰술 무게 표."""

from __future__ import annotations

import pytest

from app.services.recipe_chat import approx


@pytest.mark.parametrize(
    "say,lo,hi",
    [
        ("1큰술", 15, 15),
        ("테이블스푼 하나", 15, 15),
        ("2T", 30, 30),
        ("밥숟가락 하나", 10, 15),
        ("1작은술", 5, 5),
        ("티스푼 하나", 5, 5),
        ("1t", 5, 5),
        ("작은 한큰술", 2.5, 5),
        ("작은 큰술 하나", 2.5, 5),
        ("커피스푼 하나", 2.5, 5),
    ],
)
def test_spoon_volume(say, lo, hi):
    got = approx.read(say, "국간장")
    assert (got["lo"], got["hi"], got["unit"]) == (lo, hi, "mL")


@pytest.mark.parametrize(
    "name,say,need,want",
    [
        ("설탕", "2큰술", "20g", "enough"),  # 약 24g
        ("설탕", "1큰술", "20g", "short"),
        ("설탕", "1큰술", "12g", "near"),  # 제조사마다 달라 딱 맞으면 손님이 정한다
        ("밀가루", "1큰술", "15g", "short"),  # 물처럼 15g 이 아니라 약 9g
        ("꿀", "1큰술", "20g", "enough"),  # 21g
        ("식용유", "1큰술", "15g", "short"),  # 12g
        ("우유", "종이컵 하나", "150g", "enough"),
        ("밀가루", "종이컵 하나", "100g", "unknown"),  # 컵으로 잰 가루는 바꾸지 않는다
        ("굵은소금", "1큰술", "12g", "unknown"),
        ("부침가루", "1큰술", "10g", "unknown"),  # 표에 없는 가루
    ],
)
def test_weight_by_ingredient(name, say, need, want):
    assert approx.compare(approx.read(say, name), name, need)[0] == want


def test_no_spoon_choice_for_big_powder_need():
    assert approx.options("밀가루", "200g") == [approx.HALF]
    assert "밥숟가락 하나" in approx.options("설탕", "20g")


def test_table_is_tracked_and_sourced():
    rows = approx._weights()
    assert len(rows) == 15 and all(0 < lo <= hi for _rx, lo, hi in rows)
    root = approx.PATH.parents[1]
    assert "!data/spoon_weights.csv" in (root / ".gitignore").read_text(encoding="utf-8")
