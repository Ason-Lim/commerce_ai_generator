"""2026-12-03 '파라타생지 추천해줘' — 냉동을 생과처럼 따로 떼고, '소금빵생지' 상품을 추가 후보로 붙였다 (GPT 검토: 대화 오류 먼저)."""
from __future__ import annotations

import pytest

from app.services.chat import explain
from app.services.commerce import search


@pytest.mark.parametrize("q,core", [("파라타생지", "파라타"), ("소금빵생지", "소금빵"), ("한우선물세트", "한우"),
                                    ("캡슐레이션효소", None), ("딸기", None), ("생지", None)])
def test_item_core(q, core):
    assert search.item_core(q) == core


def test_more_search_keeps_item_name():
    assert search.keeps_head("파라타생지", "파라타 생지") and search.keeps_head("파라타생지", "냉동 파라타")
    assert not search.keeps_head("파라타생지", "소금빵생지") and not search.keeps_head("파라타생지", "생지")
    assert search.keeps_head("캡슐레이션효소", "카무트효소")        # 끝말이 품목(효소)이면 예전처럼


def test_dough_and_frozen_staples_are_not_split():
    assert explain.wants_frozen("파라타생지 추천해줘") and explain.wants_frozen("냉동 딸기")
    assert not explain.wants_frozen("딸기 추천해줘")
    para = [{"title": "Golden Harvest 프리미엄 파라타"}, {"title": "랜시 파라타 PLAIN (냉동)"},
            {"title": "S.N. FOOD 냉동 인도빵 파라타"}, {"title": "새마원 냉동 정통 인도빵 파라타"}]
    assert explain.frozen_by_nature(para)                          # 4개 중 3개 냉동 — 원래 냉동으로 파는 품목
    berry = [{"title": "설향 딸기 500g"}, {"title": "죽향 딸기 1kg"}, {"title": "냉동 딸기 1kg"}]
    assert not explain.frozen_by_nature(berry)                     # 생과가 대부분 — 예전처럼 냉동은 따로
    assert not explain.frozen_by_nature([])
