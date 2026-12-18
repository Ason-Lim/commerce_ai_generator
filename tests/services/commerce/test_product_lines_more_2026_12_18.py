"""2026-12-18 저녁: 제품 라인 표 넓히기 — 봉지·컵, 맛, 다른 회사, 형태가 다른 제품에 영양 정보를 붙이지 않기."""

from __future__ import annotations

import pytest

from app.services.commerce import nutrition, product_line as pl


@pytest.mark.parametrize(
    ("ask", "title", "rel"),
    [
        ("신라면", "농심 신라면 120g 20개", "same"),
        ("신라면", "농심 신라면 큰사발 114g 16개", "form"),
        ("신라면", "오뚜기 진라면 순한맛 120g", "other"),
        ("진라면 매운맛", "진라면 순한맛 5개입", "flavor"),
        ("불닭볶음면", "삼양 불닭볶음면 큰컵 6개", "form"),
        ("불닭볶음면", "불닭소스 200g", "form"),
        ("스팸 클래식", "스팸 마일드 200g", "flavor"),
        ("스팸", "햇반 컵반 스팸김치덮밥", "form"),
        ("동원참치 고추참치", "동원 고추참치 100g 10개", "same"),
        ("햇반", "햇반 컵반 스팸김치덮밥", "form"),
        ("햇반", "오뚜기밥 즉석밥 210g", "other"),
        ("카누", "카누 디카페인 라떼 30T", "form"),
        ("빼빼로", "롯데 빼빼로 기획세트", "form"),
        ("3분카레", "오뚜기 3분카레 분말 1kg", "form"),
    ],
)
def test_relation(ask, title, rel):
    line = pl.find(ask)
    assert line, ask
    assert pl.relation(line, title, ask)["rel"] == rel


def test_like_words_do_not_use_line():
    assert pl.find("신라면 같은 매운 라면") is None
    assert pl.find("햇반 말고 다른 즉석밥") is None


def test_every_line_is_well_formed():
    t = pl.table()
    assert len(t) >= 20
    for name, line in t.items():
        assert line["maker"], name
        assert all(len(pl._flat(a)) >= 2 for a in line["aliases"]), name


def test_nutrition_not_shared_across_forms(monkeypatch):
    rec = {"name": "비요뜨 초코링", "protein": 5.0, "sugar": 10.0, "date": "2025-01-01"}
    assert (
        nutrition._same_form("비요뜨 초코링 토핑 30g", [rec]) is False
    )  # 토핑만 든 상품에 요거트 컵 자료를 붙이지 않는다
    assert nutrition._same_form("비요뜨 초코링 138g", [rec]) is True
    assert nutrition._same_form("비요뜨 초코링 토핑 30g", [dict(rec, name="비요뜨 초코링 토핑")]) is True
