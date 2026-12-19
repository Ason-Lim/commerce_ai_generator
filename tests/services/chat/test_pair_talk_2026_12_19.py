"""2026-12-19 시험 PDF 11 '조건 일부' · 12 '둘만 비교' — 상품 미정이어도 조건 기억, 배분 수량, 비교 쌍 안에서만 고르기."""

from __future__ import annotations

import pytest

from app.services.chat import cond_say, pair_talk, talk_gate
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

S = [
    _cp("10종 포카칩 꼬북칩 콘칩 과자세트", 13800, 2001),
    _cp("곽과자12종세트 빼빼로 홈런볼", 20800, 2004),
    _cp("사무실 인기 과자 세트 10종 192g", 28800, 2003),
    _cp("인기 과자 15종 세트, 1세트", 23800, 2007),
    _cp("개별포장 미니과자 30봉", 27900, 2008),
]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "과자": S})
    return World(sqlite_db)


def test_remember_group():
    c = talk_gate.remember("아직 뭘 살지는 모르겠고, 서른 명이 하나씩 먹을 거야.", {})
    assert c["people"] == 30 and c["per"] == 1 and talk_gate.need_count(c) == 30
    assert talk_gate.read("예산은 총 사만 원.", False) == "budget_set"
    c = talk_gate.remember("예산은 총 사만 원.", c)
    assert c["budget"] == "4만원 이하" and c["budget_total"]
    assert talk_gate.remember("과자로 할게. 개별 포장이면 좋겠어.", c)["indiv"]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("조건에 맞는 간식 두 개만 비교해 줘.", "pair"),
        ("둘 중 하나만 고르면 뭐야?", "pick"),
        ("왜 다른 하나는 덜 추천해?", "why_other"),
        ("그럼 다른 하나로 할게.", "switch"),
        ("다른 걸로 할게", "switch"),
        ("다른 상품도 보여 줘", None),
    ],
)
def test_read(text, kind):
    assert pair_talk.read(text) == kind


def test_pdf11_flow(w):
    r = w.ask("아직 뭘 살지는 모르겠고, 서른 명이 하나씩 먹을 거야.")
    assert "총 **30개**" in r["text"] and "몇 개씩인지" not in r["text"]
    w.ask("한 곳으로 받으면 돼.")
    r = w.ask("예산은 총 사만 원.")
    assert r["stage"] == "talk_budget_set" and not r["queries"] and "**전체 예산 4만원 이하**로 기록할게요" in r["text"]
    r = w.ask("지금 정한 것부터 정리해 줘.")
    assert r["stage"] == "cond_one_line" and not r["queries"]
    assert r["text"].startswith(
        "지금까지는 **30명에게 하나씩, 총 30개**를 준비하고 한 곳으로 받으며 예산은 **전체 4만원 이하**예요."
    )
    r = w.ask("과자 개별 포장이면 좋겠어.")
    assert "**30명 · 1인당 1개 → 총 30개**가 필요해요" in r["text"] and "1묶음" in r["text"]
    assert "배분 수량 확인 필요" in r["text"] and "예산이 있으면" not in r["text"]


def test_pdf12_flow(w):
    w.ask("아직 뭘 살지는 모르겠고, 서른 명이 하나씩 먹을 거야.")
    w.ask("예산은 총 사만 원.")
    w.ask("과자 개별 포장이면 좋겠어.")
    r = w.ask("조건에 맞는 간식 두 개만 비교해 줘.")
    assert r["stage"] == "pair_pair" and "개별포장 미니과자 30봉" in r["text"] and "1묶음, 합계 27,900원" in r["text"]
    r = w.ask("둘 중 하나만 고르면 뭐야?")
    assert r["stage"] == "pair_pick" and [i["title"] for i in r["items"]] == ["개별포장 미니과자 30봉"]
    assert "맛이나 후기까지 더 낫다는 뜻은 아니에요" in r["text"]
    assert r["text"].count("쿠팡 파트너스 활동") == 1
    r = w.ask("왜 다른 하나는 덜 추천해?")
    assert (
        r["stage"] == "pair_why_other"
        and "나쁜 상품이라서가 아니라" in r["text"]
        and "걸어 둔 조건은 없어요" not in r["text"]
    )
    r = w.ask("그럼 다른 하나로 할게.")
    assert r["stage"] == "pair_switch" and [i["title"] for i in r["items"]] == ["10종 포카칩 꼬북칩 콘칩 과자세트"]
    r = w.ask("그럼 다른 하나로 할게.")
    assert [i["title"] for i in r["items"]] == ["개별포장 미니과자 30봉"]  # 다시 바꾸면 반대편으로


def test_switch_without_pair_asks(w):
    w.ask("과자 추천해 줘")
    r = w.ask("그럼 다른 하나로 할게.")
    assert r["stage"] == "pair_switch" and "아직 견준 두 상품이 없어요" in r["text"] and not r["items"]


def test_pick_without_pair_makes_pair_first(w):
    w.ask("과자 추천해 줘")
    r = w.ask("둘 중 하나만 고르면 뭐야?")
    assert r["stage"] == "pair_pick" and "두 개만 견줬어요" in r["text"] and len(r["items"]) == 1


def test_one_line_food_set():
    st = {"buy_conds": {"people": 30, "per": 1, "budget": "4만원 이하", "budget_total": True}}
    assert "아직 정하지 않았어요" in cond_say.one_line(st)
