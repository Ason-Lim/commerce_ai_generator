"""2026-12-07 사용자·GPT 검토(해각포): 상품 5개까지 + 다른 점, 손질 형태(깐 것·껍질째·미확인)별로 고르고 같은 형태끼리만 단가 비교.
표기가 없으면 '껍질째'가 아니라 '미확인', '원물 30~45미내외'는 해석하지 않음."""

from __future__ import annotations

import pytest

from app.services.trend_posts import draft


def _it(sec, title, price, per, w, n):
    return {
        "section": sec,
        "product": {"title": title, "weight_g": w},
        "offer": {"product_url": f"https://link.coupang.com/a/{n}", "price_krw": price, "per100g_krw": per},
    }


@pytest.mark.parametrize(
    "title,form",
    [
        ("해각포 깐거 원물 30-45미내외 150g", "peeled"),
        ("말린 홍게다리 마른안주 50g", "unknown"),
        ("영덕 홍게 통다리 해각포 100g", "shell"),
        ("홍게 순살 300g", "peeled"),
        ("국내산 딸기 500g", None),
    ],
)
def test_form_of(title, form):
    assert draft.form_of(title) == form


def test_five_products_with_forms_and_notes():
    res = {
        "items": [
            _it("picks", "해각포 깐거 원물 30-45미내외 150g", 39500, 26333, 150, 1),
            _it("picks", "해각포 깐거 50g", 19800, 39600, 50, 2),
            _it("others", "말린 홍게다리 마른안주 50g", 19800, 39600, 50, 3),
            _it("others", "국내산 홍게 순살 100g", 29000, 29000, 100, 4),
            _it("others", "러시아산 홍게 순살 300g", 39000, 13000, 300, 5),
            _it("others", "홍게 순살 1kg", 99000, 9900, 1000, 6),
        ]
    }
    ps = draft.products_from_result(res)
    assert len(ps) == 5
    assert [p.url[-1] for p in ps[:2]] == ["1", "3"]  # 형태마다 첫 상품을 앞으로
    facts = ["\n".join(p.facts) for p in ps]
    assert "손질 형태가 달라 형태마다" not in facts[0] and "가 달라 형태마다 골랐어요" in facts[0]
    assert "손질 상태 미확인" in facts[1] and "껍질째·통다리 표기 (" not in facts[1]
    assert "100g당 값을 그대로 견주지 않았어요" in facts[1]
    assert "수량 표기: '원물 30-45미내외' — 무엇을 세는 말인지" in facts[0]
    assert "1번보다 100g당 13,267원 비싸요" in facts[2]  # 같은 형태(깐 것)끼리만
    assert "국내산이 아니에요 (러시아산 표기)" in facts[4]


def test_single_form_has_no_form_line():
    res = {
        "items": [_it("picks", "국내산 딸기 500g", 15000, 3000, 500, 1), _it("others", "딸기 250g", 9000, 3600, 250, 2)]
    }
    ps = draft.products_from_result(res)
    assert not any(f.startswith("손질 형태") for p in ps for f in p.facts)
