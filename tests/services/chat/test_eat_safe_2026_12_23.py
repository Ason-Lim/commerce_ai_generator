"""오래된 것·녹았던 것을 먹어도 되는지 — '사셔도 괜찮아요'라고 답하지 않는다 (eat_safe.py, 2026-12-23)."""

from __future__ import annotations

import pytest

from app.services.chat import ask_judge, eat_safe
from tests.dialog_eval.world import World


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("냉동실 구석에서 작년 여름에 산 만두가 나왔는데 먹어도 돼?", "old"),
        ("택배로 온 냉동 떡갈비가 다 녹아서 왔어. 다시 얼려 먹어도 돼?", "thaw"),
        ("해동한 고기 다시 냉동해도 돼?", "thaw"),
        ("아이스팩이 다 녹아서 온 냉동 새우 먹어도 돼?", "thaw"),
        ("냉동실에 1년 된 떡 먹어도 될까?", "old"),
        ("유통기한 지난 우유 먹어도 돼?", "old"),
        ("지난주에 끓인 미역국 먹어도 되나?", "old"),
        ("냉장고에 어제 먹다 남은 치킨 먹어도 돼?", "old"),
        ("밖에 하루 둔 김밥 먹어도 괜찮아?", "old"),
        ("언제 뜯었는지 기억은 안 나. 냄새 괜찮으면 되지?", "old"),
        ("싹 난 감자 먹어도 돼?", "spoiled"),
        ("곰팡이 핀 식빵 떼고 먹어도 돼?", "spoiled"),
    ],
)
def test_unsafe_questions(sqlite_db, text, kind):
    assert eat_safe.read(text) == kind
    assert ask_judge.detect(text, {}) is None
    r = World(sqlite_db).ask(text)
    assert r["stage"] == "eat_safe"
    assert "사셔도" not in r["text"] and "먹어도 된다고 말씀드릴 수 없어요" in r["text"]


def test_melted_delivery_goes_to_the_seller():
    assert "판매처에 먼저 문의" in eat_safe.md("thaw", "택배로 온 떡갈비가 다 녹아서 왔어")
    assert "판매처" not in eat_safe.md("thaw", "해동한 고기 다시 냉동해도 돼?")


@pytest.mark.parametrize(
    "text",
    [
        "냉동 만두 사도 돼?",
        "다이어트 중인데 저당 아이스크림 먹어도 돼?",
        "바나나는 매일 먹어도 괜찮아?",
        "당뇨인데 이거 먹어도 돼?",
        "편의점 신상 말차 크림빵 4500원인데 이거 사도 돼?",
        "어제 먹었는데 배가 아파. 또 먹어도 돼?",
        "어제 TV에서 본 과자 먹어도 돼?",
        "연어 생으로 먹어도 돼?",
        "작년에 산 만두 또 사고 싶어",
        "묵은 김치 먹어도 돼?",
        "아이스크림 녹여 먹어도 돼?",
    ],
)
def test_other_questions_keep_their_way(text):
    assert eat_safe.read(text) is None
