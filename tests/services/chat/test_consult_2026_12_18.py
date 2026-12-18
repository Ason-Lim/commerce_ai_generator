"""2026-12-18 시험 PDF '그래, 그 조건으로 비교해 줘'와 대화 평가 보류 세트 — 조건 유지·조건별 비교·목록 입말."""

from __future__ import annotations

import pytest

from app.services.chat import consult, list_talk, talk_gate
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

SOUP = [
    _cp(
        "올따옴 양반 한끼 즉석국탕 6종 기획세트 (수라김치+수라부대+백합미역+차돌육개장+소고기무국+수라한우사골곰탕), 1개",
        27980,
        701,
    ),
    _cp(
        "즉석국탕 7종 (소고기듬뿍설렁탕+진한소고기미역국+진한육개장+소고기듬뿍무국+황태듬뿍해장국+깊은사골곰탕+두부듬뿍청국장), 460g, 7개",
        29900,
        702,
    ),
    _cp("양반 즉석국 찌개 10종 기획세트 2호, 460g, 1세트", 39980, 703),
]
ONE = [_cp("즉석국 소고기무국 500g", 3480, 711), _cp("즉석국 육개장 500g", 3980, 712)]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "즉석국": SOUP, "즉석국 1인분": ONE})
    return World(sqlite_db)


def test_solo_is_not_trial_and_spicy_menus_count():
    c = talk_gate.remember("혼자 먹을 즉석국 찾아줘. 너무 맵지 않은 걸로.", {})
    assert c.get("solo") and c.get("not_hot") and not c.get("trial")
    c = talk_gate.remember("혼자 먹기 좋은 작은 구성부터", {})
    assert c.get("solo") and not c.get("trial")
    assert talk_gate.remember("싼 대신 큰 묶음으로 바꾸지는 말고.", {}).get("no_big")
    assert consult.hot({"title": "수라김치+수라부대+차돌육개장"}) and not consult.hot({"title": "소고기무국 500g"})
    assert (
        consult.big({"title": "즉석국 찌개 10종 기획세트"})
        and consult.big({"title": "소고기무국 500g", "weight_g": 500}) is False
    )


def test_reads():
    assert consult.read("지금 어떤 조건으로 보고 있어?") == "status"
    assert consult.read("그래, 그 조건으로 비교해 줘") == "compare"
    assert consult.read("싼 대신 큰 묶음으로 바꾸지는 말고.") == "no_big"
    assert consult.read("쿠팡이랑 컬리 비교해 줘") is None
    assert list_talk.read("마지막 거는 어떻게 보관해?") == {"kind": "store", "n": "last"}
    assert list_talk.read("꼴찌로 보여준 건 포장이 어떤데") == {"kind": "pack", "n": "last"}
    assert list_talk.read("저것들 중 지갑 사정에 제일 맞는 놈으로 딱 골라주라")["kind"] == "cheapest"
    assert list_talk.read("두 번째 거 포장 어때?") is None  # 번호로 짚은 말은 원래 카드 질문이 받는다
    assert list_talk.read("용량 모르는 상품이 제일 싼 거야?") is None


def test_soup_flow_keeps_conditions(w):
    w.ask("혼자 먹을 즉석국 찾아줘. 너무 맵지 않은 걸로.")
    r = w.ask("생각보다 비싸네. 만 원 안쪽으로 다시 봐줘.")
    titles = [i["title"] for i in r["items"]]
    assert titles == ["즉석국 소고기무국 500g"]  # 매운 메뉴·큰 묶음·예산 밖은 추천에 없다
    assert "즉석국 1인분" in r["queries"]
    r = w.ask("싼 대신 큰 묶음으로 바꾸지는 말고.")
    assert r["stage"] == "consult_no_big" and not r["queries"] and "큰 묶음은 빼고" in r["text"]
    r = w.ask("지금 어떤 조건으로 보고 있어?")
    assert r["stage"] == "consult_status"
    for part in ("맵지 않게", "혼자 먹을 양", "1만원 이하"):
        assert part in r["text"]
    assert "처음 맛보기" not in r["text"]
    r = w.ask("그래, 그 조건으로 비교해 줘")
    assert r["stage"] == "consult_compare" and not r["queries"] and "| 상품 |" in r["text"]


def test_no_fit_says_so_first(w):
    w.shop.table["즉석국 1인분"] = []
    w.ask("혼자 먹을 즉석국 찾아줘. 너무 맵지 않은 걸로.")
    r = w.ask("생각보다 비싸네. 만 원 안쪽으로 다시 봐줘.")
    assert "찾지 못했어요" in r["text"] and "다시 골랐어요" not in r["text"] and not r["items"]
