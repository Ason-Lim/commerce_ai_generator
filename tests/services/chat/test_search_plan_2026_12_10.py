"""검색·재사용 판정 (2026-12-10 · GPT 검토 7절 → 우리 시스템 조건). 사례집 '다시 찾지 않음' 정답을 이 표로 바꾼다."""
from __future__ import annotations

from app.services.chat import search_plan as sp

NOW = 1_000_000.0


def _rows(*results, age=0):
    return [{"no": i + 1, "seen_at": NOW - age, "check": {"result": r}} for i, r in enumerate(results)]


def test_question_never_searches_or_changes():
    assert sp.decide(sp.EXPLAIN, _rows("충족"), now=NOW).action == "info"


def test_add_must_reuses_when_enough_match():
    d = sp.decide(sp.ADD_MUST, _rows("충족", "불일치", "미확인"), now=NOW)
    assert d.action == "reuse_filter" and d.keep_must


def test_add_must_all_unknown_on_coupang_titles_supplements_not_relaxes():
    d = sp.decide(sp.ADD_MUST, _rows("미확인", "미확인", "불일치"), now=NOW)
    assert d.action == "supplement_search" and d.keep_must            # 조건 유지 — 자동으로 풀지 않음


def test_add_must_partner_fields_can_judge_unknown_into_check_column():
    assert sp.decide(sp.ADD_MUST, _rows("미확인"), field_source="partner", now=NOW).action == "reuse_filter"


def test_relax_restores_unfiltered_or_searches():
    assert sp.decide(sp.RELAX, _rows("충족"), unfiltered=_rows("충족", "불일치"), now=NOW).action == "restore_unfiltered"
    assert sp.decide(sp.RELAX, _rows(), now=NOW).action == "supplement_search"


def test_cart_and_checkout_recheck_after_cache_window():
    assert sp.decide(sp.CART, _rows("충족", age=60), now=NOW).action == "reuse"
    assert sp.decide(sp.CART, _rows("충족", age=sp.STALE_SEC + 1), now=NOW).action == "recheck"
    assert sp.decide(sp.CHECKOUT, [], now=NOW).action == "recheck"


def test_lookup_failure_is_not_empty_result():
    d = sp.decide(sp.ADD_MUST, _rows(), lookup_failed=True, now=NOW)
    assert d.action == "report_failure" and "없음" in d.reason


def test_expand_and_new_item():
    assert sp.decide(sp.EXPAND, _rows("충족"), now=NOW).action == "supplement_search"
    assert sp.decide(sp.NEW_ITEM, _rows("충족"), now=NOW).action == "new_search"


def test_select_and_restore_reuse():
    assert sp.decide(sp.SELECT, _rows("충족"), now=NOW).action == "reuse"
    d = sp.decide(sp.RESTORE, _rows("충족", age=sp.STALE_SEC * 10), now=NOW)
    assert d.action == "reuse" and "다시 확인" in d.reason


def test_iso_seen_at_supported():
    rows = [{"seen_at": "1970-01-12T13:46:40+00:00", "check": {"result": "충족"}}]   # = NOW
    assert sp.decide(sp.CART, rows, now=NOW).action == "reuse"
