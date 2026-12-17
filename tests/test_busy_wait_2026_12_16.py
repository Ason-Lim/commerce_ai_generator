"""2026-12-16 사용자 화면: '삶은 문어 무국' — 서버가 레시피를 52초에 만들었는데 화면이 30초에 먼저 멈췄다."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

SRC = (Path(__file__).resolve().parents[1] / "frontend/src/lib/busyStages.ts").read_text(encoding="utf-8")
DISH = re.compile(re.search(r"const DISH_NAME_RE = /(.+)/;", SRC).group(1))


@pytest.mark.parametrize("text", ["삶은 문어 무국", "문어무국", "김치찌개", "해물 칼국수", "소고기 장조림"])
def test_dish_name_waits_like_recipe(text):
    assert DISH.search(text)


@pytest.mark.parametrize(
    "text", ["갈비탕 밀키트 추천해 줘", "미역국 추천", "갈비탕 가격", "오렌지", "중국", "사과 선물세트"]
)
def test_shopping_words_stay_shopping(text):
    assert not DISH.search(text)


def test_no_wait_is_shorter_than_a_new_recipe():
    waits = {
        k: int(v.replace("_", "")) for k, v in re.findall(r"(\w+): (\d+_000)", SRC[SRC.index("BUSY_TIMEOUT_MS") :])
    }
    assert set(waits) == {"recipe", "menu", "shopping", "research"} and min(waits.values()) >= 90_000
