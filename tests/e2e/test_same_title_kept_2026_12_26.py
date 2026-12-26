"""상품명이 같아도 값이 다르면 둘 다 보인다 — 다른 후보 5개라 적고 ⑤번이 비던 것 (2026-12-26 사용자)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_home_answer_layout_2026_12_22 import _card  # noqa: E402


def test_same_title_different_price(site, browser):  # noqa: F811
    first, same = _card(1, no=1), _card(2, no=2)
    same["title"] = first["title"]
    answer = {
        "session_id": "s-same-0001",
        "stage": "shopping",
        "blocks": [
            {"type": "product_list", "data": {"items": [first]}},
            {
                "type": "product_list",
                "data": {"title": "다른 후보 2개", "range": "②~③", "collapsed": True, "items": [same, _card(3, no=3)]},
            },
        ],
    }
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/api/chat", lambda r: r.fulfill(json=answer))
    page.goto(site)
    page.fill("#prompt", "소고기 찾아줘")
    page.get_by_role("button", name="물어보기").click()
    page.get_by_text("다른 후보 2개").click()
    page.get_by_text(first["title"], exact=False).nth(1).wait_for()
    assert page.get_by_text(first["title"], exact=False).count() >= 2
    page.close()
