"""2026-12-16 사용자: '오렌지 추천'에 선키스트 오렌지 주스가, '국내산' 질문에 수입산이 추천됐다 (실제 서버 상품명으로)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.commerce import asked_for as af
from app.services.region.engine import product_condition

ROOT = Path(__file__).resolve().parents[3]


def _c(*titles):
    return [{"title": t, "key": str(n)} for n, t in enumerate(titles)]


def _t(cards):
    return [c["title"] for c in cards]


@pytest.mark.parametrize(
    "title,want",
    [
        ("썬키스트 오렌지 소다", False),
        ("선키스트 오렌지 쥬스 100%", False),
        ("썬키스트 에너지 오렌지망고, 24개, 355ml", False),
        ("카프리썬 3종 오렌지망고 10개 사과 10개", False),
        ("썬키스트 감귤", False),
        ("썬키스트오렌지 17kg, 1개, 17kg", True),
        ("오렌지 착즙용 10kg", True),
        ("과즙팡팡 오렌지 2L 특대", True),
        ("아이스박스 포장 오렌지", True),
    ],
)
def test_orange(title, want):
    assert af._is_fruit(title, "오렌지") is want


def test_fresh_fruit_filter():
    got, note = af.fresh_fruit(
        _c("썬키스트 오렌지 소다", "고당도 호주산 오렌지 3kg"), "선키스트 오렌지", "선키스트 오렌지 추천"
    )
    assert _t(got) == ["고당도 호주산 오렌지 3kg"] and note is None
    got, _ = af.fresh_fruit(_c("자몽칩 수제 건조과일, 100g", "레드 자몽"), "자몽", "자몽 추천해 줘")
    assert _t(got) == ["레드 자몽"]
    only = _c("썬키스트 오렌지 소다")
    got, note = af.fresh_fruit(only, "오렌지", "오렌지 추천")
    assert got == only and "찾지 못했어요" in note


@pytest.mark.parametrize(
    "q", ["오렌지 주스", "사과즙", "냉동 블루베리", "건조 망고", "딸기 모찌", "고등어", "올리브유"]
)
def test_asked_product_is_left_alone(q):
    cards = _c(f"{q} 1", "오렌지 주스 1L")
    assert af.fresh_fruit(cards, q, f"{q} 추천해 줘") == (cards, None)


def test_domestic():
    cards = _c(
        "곰곰 노르웨이 간고등어살",
        "바다나라씨푸드 국내산 손질 고등어",
        "제주 손질 고등어",
        "다미원 남방대구 스테이크용",
    )
    got, note = af.domestic(cards, "국내산 고등어 추천해 줘")
    assert _t(got) == ["바다나라씨푸드 국내산 손질 고등어", "제주 손질 고등어"] and note == af.NOTE
    got, note = af.domestic(cards[1:2], "국내산 고등어")
    assert len(got) == 1 and note is None
    got, note = af.domestic(cards[:1], "국내산 고등어")
    assert len(got) == 1 and "찾지 못했어요" in note
    for q in ("고등어 추천", "국내산 말고 고등어", "국내산이랑 수입산 고등어 비교"):
        assert af.domestic(cards, q) == (cards, None)


def test_ranking_baseline_candidates_are_untouched():
    """화면 기준점 d11 의 과일 후보가 새 거르기로 바뀌지 않는다 (순위 동결)."""
    d = json.loads((ROOT / "var/ranking_snapshots/display_d11.json").read_text(encoding="utf-8"))
    for q, v in d["queries"].items():
        cards = [{"title": r["title"]} for r in v["rows"]]
        assert af.fresh_fruit(cards, q, q)[0] == cards, q


def test_cod_is_fish_not_city():
    assert product_condition("국내산 대구 추천해 줘") is None
    assert product_condition("대구살 추천해 줘") is None
    assert product_condition("대구 사과 추천해 줘")["food"] == "사과"
    assert product_condition("완도 전복 추천해 줘")["food"] == "전복"


def test_collect_applies_both():
    from app.domain.commerce.requests import SearchRequest
    from app.services.commerce.search import collect

    def run(text, *titles):
        items = [
            {"title": t, "price": 9000 + n, "product_url": f"https://link.coupang.com/a/{n}", "mall_name": "쿠팡"}
            for n, t in enumerate(titles)
        ]
        got = collect(
            SearchRequest(text=text, priority="ranking", session_id=None, limit=10),
            shopping=lambda *a: {"items": items},
            keyword_extractor=None,
            annotate_prices=False,
            allow_preview=False,
        )
        return [c["title"] for c in got["picked"]["picks"] + got["picked"]["others"]], got["search_note"] or ""

    got, _ = run("선키스트 오렌지 추천", "썬키스트 오렌지 소다", "썬키스트 오렌지 3kg", "고당도 호주산 오렌지 5kg")
    assert sorted(got) == ["고당도 호주산 오렌지 5kg", "썬키스트 오렌지 3kg"]
    got, note = run("국내산 고등어 추천해 줘", "곰곰 노르웨이 간고등어살", "국내산 손질 고등어", "제주 손질 고등어")
    assert sorted(got) == ["국내산 손질 고등어", "제주 손질 고등어"] and "원산지는 판매처에서 확인" in note
