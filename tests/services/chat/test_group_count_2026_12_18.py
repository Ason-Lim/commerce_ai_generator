"""2026-12-18 시험 PDF '아직 구매할 건 아니고 필요한 구성만 정리해 줘' — 인원 × 1인당 = 총수량, 바뀐 것만 고치기."""

from __future__ import annotations

import pytest

from app.services.chat import talk_gate as tg
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

SN = [
    _cp("미니 콩가루 크레페 쿠키 450g 개별포장 간식", 9900, 901),
    _cp("해태제과 에이스 과자 대용량 크래커 40개(개별포장), 40개", 15900, 902),
    _cp("소금크래커 100개+ 커피크래커 100개 개별포장", 14900, 903),
]


def test_korean_numbers():
    assert tg.ko_people("서른 명이고") == "30명이고"
    assert tg.ko_people("스물네 명으로 바꿔줘") == "24명으로 바꿔줘"
    assert tg.ko_people("한 사람당 두 개씩") == "한 사람당 두 개씩"
    assert tg.pack_count("에이스 크래커 40개(개별포장), 40개") == 40
    assert tg.pack_count("소금크래커 100개+ 커피크래커 100개") == 200
    assert tg.pack_count("크레페 쿠키 450g, 1개") is None


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "회사": SN, "과자": SN})
    return World(sqlite_db)


def test_four_regressions(w):
    w.ask("회사에서 나눠 먹을 개별 포장 과자가 필요해.")
    r = w.ask("서른 명이고 한 사람당 두 개씩 줄 거야.")
    assert "총 **60개**" in r["text"] and not r["queries"]
    r = w.ask("한 곳으로 받고, 예산은 전체 오만 원이야.")
    assert "전체 예산 5만원" in r["text"] and "정도" not in r["text"] and "배송비도 그 예산에 포함" in r["text"]
    r = w.ask("참석자가 줄었어. 스물네 명으로 바꿔줘.")
    assert "**24명**으로 바꿨어요" in r["text"] and "총 **48개**" in r["text"] and "배송지 1곳" in r["text"]
    r = w.ask("많이 사면 자동으로 할인되는 건 아니지?")
    assert r["text"].startswith("**아니요") or "**아니요, 많이 산다고 자동으로 할인되는 건 아니에요.**" in r["text"]
    assert "2묶음" in r["text"] and "배분 수량 확인 필요" in r["text"]
    r = w.ask("아직 구매할 건 아니고 필요한 구성만 정리해 줘")
    assert r["stage"] == "talk_plan" and not r["queries"] and not r["items"]
    for part in ("24명", "총 **48개**", "전체 예산 5만원", "배송지 1곳", "나눠 먹기"):
        assert part in r["text"], part
    assert "식품 이름을 말씀해 주세요" not in r["text"]
    r = w.ask("한 사람당 세 개로 바꿔줘")
    assert "총 **72개**" in r["text"] and "24명" in r["text"]
    r = w.ask("예산도 6만 원으로 올려줘")
    assert "6만원" in r["text"] and "총 72개" in r["text"]
