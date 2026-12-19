"""2026-12-19 시험 PDF 9 '인기후기 추천' — 같은 안내 되풀이 · '살지'·'처음' 검색 · '유행이라고 사라고 하지 마'에 첫 인사."""

from __future__ import annotations

import pytest

from app.services.chat import talk_gate
from tests.dialog_eval.world import World


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("그럼 사람들이 맛있어서 산다는 것도 모르는 거네?", "why_buy"),
        ("그래도 내가 살지 판단할 수 있게 설명해 줘.", "decide"),
        ("내가 살지 판단하게 장단점 말해줘", "decide"),
        ("처음 먹는데 양이 많으면 부담돼", "first_small"),
        ("처음이라 대용량은 부담돼", None),
        ("유행이라고 무조건 사라고 하지는 마.", "no_hype"),
        ("광고처럼 말하지 마", "no_hype"),
        ("검색이 늘었다는 상품이면 많이 팔리는 거야?", "popular"),
    ],
)
def test_read(text, kind):
    assert talk_gate.read(text, False) == kind


def test_pdf9_flow(sqlite_db):
    w = World(sqlite_db)
    r1 = w.ask("검색이 늘었다는 상품이면 많이 팔리는 거야?")
    assert r1["stage"] == "talk_popular" and "평소보다 늘었다는 것" in r1["text"]
    r2 = w.ask("그럼 사람들이 맛있어서 산다는 것도 모르는 거네?")
    assert (
        r2["stage"] == "talk_why_buy" and r2["text"] != r1["text"] and "맛 때문에 사는지도 알 수 없어요" in r2["text"]
    )
    r3 = w.ask("그래도 내가 살지 판단할 수 있게 설명해 줘.")
    assert r3["stage"] == "talk_decide" and not r3["queries"] and "살지" not in (r3["queries"] or [])
    assert "처음 내는 돈과 양" in r3["text"] and "보관·조리" in r3["text"]
    r4 = w.ask("처음 먹는데 양이 많으면 부담돼")
    assert r4["stage"] == "talk_first_small" and not r4["queries"] and "작은 구성" in r4["text"]
    r5 = w.ask("유행이라고 무조건 사라고 하지는 마.")
    assert r5["stage"] == "talk_no_hype" and "안녕하세요" not in r5["text"] and "사지 않는 쪽도" in r5["text"]
    r6 = w.ask("최종 조건을 한 문장으로 정리해 줘.")
    assert r6["stage"] == "cond_one_line"
    assert r6["text"] == "아직 식품은 정하지 않았고, 처음 맛보기라 작은 구성을 먼저 봐요, 유행만으로는 권하지 않아요."


def test_popular_twice_is_shorter(sqlite_db):
    w = World(sqlite_db)
    a = w.ask("검색이 늘었다는 상품이면 많이 팔리는 거야?")
    b = w.ask("판매량은 몰라?")
    assert b["stage"] == "talk_popular" and b["text"] != a["text"] and "앞서 말씀드린 대로" in b["text"]


def test_decide_names_food_when_seen(sqlite_db):
    md, chips = talk_gate.answer("decide", {}, "곶감", True)
    assert "**곶감**을 살지" in md and chips == ["곶감 작은 구성으로 보여 줘"]
