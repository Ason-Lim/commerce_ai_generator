"""떡의 원재료를 제조사 신고로 — 회사와 종류가 분명할 때만 (2026-12-30)."""

from __future__ import annotations

import pytest

from app.services.commerce import ingredients, raw_facts

ROWS = (
    ("(주)송학식품(제1공장)", "담백한떡국떡", "쌀, 정제소금, 주정", "20170419"),
    ("(주)송학식품(제1공장)", "농협 떡국떡", "주정, 정제소금, 쌀", "20201216"),
    ("별가식품", "조랭이떡", "쌀가루, 정제소금, 주정, 혼합제제", "20250219"),
    ("칠갑농산 주식회사", "떡국떡", "쌀, 정제소금", "20230711"),
    ("칠갑농산(주)", "찰진 떡국떡", "쌀, 찹쌀, 정제소금", "20240711"),
    ("대진농산", "조랭이떡", "주정, 정제염, 쌀", "20130708"),
    ("하나떡집", "현미떡국떡", "현미멥쌀, 찹쌀", "20230708"),
    ("하나떡집", "떡국떡", "쌀", "20230708"),
)


@pytest.fixture(autouse=True)
def reports(monkeypatch):
    rows = {str(i): dict(report=str(i), maker=m, name=n, raw=r, permit=d) for i, (m, n, r, d) in enumerate(ROWS)}
    monkeypatch.setattr(ingredients, "table", lambda: rows)
    raw_facts._index.cache_clear()
    yield
    raw_facts._index.cache_clear()


def test_known_when_every_report_agrees():
    got = raw_facts.has("[송학식품] 떡국떡 3.75kg 대용량", "찹쌀")
    assert got["has"] is False and got["n"] == 2 and got["maker"] == "송학식품" and "쌀" in got["raw"]
    assert raw_facts.has("별가식품 조랭이떡 1kg", "쌀")["has"] is True


@pytest.mark.parametrize(
    "title",
    [
        "칠갑농산 우리쌀 떡국 2kg",  # 신고마다 다르다
        "풀무원 쌀 떡국떡",  # 신고를 모른다
        "대진농산 조랭이떡 800g",  # 2013년 신고
        "송학식품 조랭이떡 1kg",  # 그 회사의 다른 종류
        "송학식품 쑥 떡국떡 1kg",  # 다른 재료가 더 든 것
        "송학식품 칼국수",
        "명품별가 조랭이떡",  # 회사 이름이 다른 말에 끼어 있다
        "",
    ],
)
def test_unknown_stays_unknown(title):
    assert raw_facts.has(title, "찹쌀") is None


def test_other_ingredients_are_compared_apart():
    assert raw_facts.has("하나떡집 떡국떡 1kg", "찹쌀")["has"] is False
    assert raw_facts.has("하나떡집 현미 떡국떡 1kg", "찹쌀")["has"] is True


def test_shows_only_what_every_report_has(monkeypatch):
    """어느 신고가 그 상품인지 모르므로 모두에 적힌 것만 (12-30 사이트 답 확인)."""
    rows = [("칠갑농산", "떡국떡", "쌀, 정제소금, 밀전분"), ("칠갑농산", "우리 떡국떡", "쌀, 정제소금, 주정")]
    table = {str(i): dict(report=str(i), maker=m, name=n, raw=r, permit="20240101") for i, (m, n, r) in enumerate(rows)}
    monkeypatch.setattr(ingredients, "table", lambda: table)
    raw_facts._index.cache_clear()
    assert raw_facts.has("칠갑농산 떡국떡 1kg", "찹쌀")["same"] is False
    text = raw_facts.line("칠갑농산 떡국떡 1kg")
    assert "쌀, 정제소금" in text and "밀전분" not in text and "신고 2건" in text


def test_line_never_says_ratio():
    text = raw_facts.line("별가식품 조랭이떡 1kg")
    assert "쌀가루, 정제소금" in text and "순서는 아니에요" in text and "%" not in text
