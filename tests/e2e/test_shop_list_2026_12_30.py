"""화면 시험 '장보기 체크리스트' (2026-12-30) — 산 표시가 목록을 고친 뒤에도 이어지고, 지난 목록은 접힌다."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_help_page_2026_12_29 import WIDE_JS, _say, page  # noqa: E402,F401
from tests.e2e.test_my_shelf import browser, shelf_site  # noqa: E402,F401


def test_ticks_stay_when_the_list_is_changed_by_words(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/")
    _say(page, "4인 집들이 코스(버터 보드·버섯 라구 파스타·디저트) 장보기 체크리스트 만들어줘")
    card = page.get_by_role("region", name="4인 집들이 장보기 체크리스트")
    card.wait_for()
    card.get_by_role("checkbox", name="래디시").check()
    assert "1가지 챙김" in card.get_by_role("status").first.inner_text()
    assert page.evaluate(WIDE_JS) <= 0
    assert all((b.get_attribute("aria-label") or b.inner_text()).strip() for b in card.get_by_role("button").all())

    _say(page, "바닐라 아이스크림을 레몬 셔벗과 민트 잎으로 바꿔줘")
    page.get_by_text("새로 넣음").first.wait_for()
    assert page.get_by_text("(이전 목록)").count() == 1 and card.count() == 1
    assert card.get_by_role("checkbox", name="래디시").is_checked()
    assert card.get_by_role("checkbox", name="레몬 셔벗").count() == 1 and card.get_by_role("checkbox", name="바닐라 아이스크림").count() == 0
    assert page.evaluate(WIDE_JS) <= 0
