"""2026-12-18 사용자: 냉동 과일 모찌 — 홈 카드는 생과일만, 손님이 물으면 까다롭다고 말하고 물기 잡는 법·재료를 알려 준다."""

from __future__ import annotations

from app.services.chat import cook_caution
from app.services.trends import card_plan
from tests.dialog_eval.world import World


def test_mochi_card_only_for_fresh_fruit():
    assert "mochi" not in card_plan.kinds_of("냉동블루베리")
    assert "mochi" in card_plan.kinds_of("딸기") and "mochi" not in card_plan.kinds_of("냉동딸기")


def test_read():
    rule, rest = cook_caution.read("냉동 블루베리로 모찌 만드는 법 알려줘")
    assert rule["id"] == "frozen_fruit_mochi" and "냉동" not in rest
    assert cook_caution.read("딸기 모찌 만드는 법 알려줘") is None
    assert cook_caution.read("냉동 블루베리 추천해 줘") is None


def test_chat_answer_leads_with_caution(sqlite_db):
    w = World(sqlite_db)
    r = w.ask("냉동 블루베리로 모찌 만드는 법 알려줘")
    assert r["text"].index("까다로워요") < 80 and "크림소스파스타" not in r["text"]
    for part in ("반쯤만", "키친타월", "전분", "찹쌀가루", "아이스 모찌"):
        assert part in r["text"], part
