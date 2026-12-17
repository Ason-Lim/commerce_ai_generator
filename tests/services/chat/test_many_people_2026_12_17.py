"""2026-12-17 사용자 결정: 모임·4명 이상이면 '가정용 3kg 이하' 기준을 푼다."""

from __future__ import annotations

import pytest

from app.services.chat import explain
from tests.services.chat.test_shop_ask_2026_12_16 import svc
from tests.services.chat.test_shown_ask_2026_12_17 import GALBI


def _cards(db, say):
    s, _ = svc(db, {"LA갈비": GALBI, "연말": GALBI, "연말 모임 LA갈비": GALBI, "4명이": GALBI})
    r = s.handle(None, message=say)
    return [i for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]


@pytest.mark.parametrize(
    "say,want",
    [
        ("연말 모임 LA갈비", True),
        ("홈파티용 스테이크", True),
        ("4명이 먹을 LA갈비", True),
        ("5인분 불고기", True),
        ("4인 가족 귤", True),
        ("3~4명 먹을 귤", True),
        ("여섯 명이 먹을 회", True),
        ("LA갈비 추천", False),
        ("2명이 먹을 LA갈비", False),
        ("3인분 불고기", False),
        ("혼자 먹을 귤", False),
        ("1명", False),
    ],
)
def test_many_people(say, want):
    assert explain.many_people(say) is want


def test_gathering_compares_big_pack_and_warns(sqlite_db):
    items = _cards(sqlite_db, "연말 모임 LA갈비 추천해 줘")
    top = items[0]
    assert top["title"].startswith("임성근") and top["role_label"] == "단가 최저"
    assert "여럿이 드신다고" in str(top) and "구성 전체의 가격인지" in str(top)
    assert "이하 단가 최저" not in str(items)


def test_plain_question_keeps_house_size(sqlite_db):
    items = _cards(sqlite_db, "LA갈비 추천해 줘")
    assert items[0]["role_label"] == "3kg 이하 단가 최저" and "여럿이" not in str(items)
