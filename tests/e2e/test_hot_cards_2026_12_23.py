"""'지금 뜨는 식품' 카드: PC 두 줄·휴대폰 한 줄, 이름이나 종류가 맞을 때만 음식 사진 (2026-12-23 시안 반영)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ROWS = [("대게", "seafood"), ("한효주김", "seafood"), ("오설록해리포터", None), ("오징어튀김", None)]
ITEMS = [
    {"keyword": k, "status": "surging", "times": 5.0, "spark": [1, 2, 5], "cause": None, "ask": f"{k} 추천해줘", "art": a}
    for k, a in ROWS
]


@pytest.mark.parametrize(("width", "columns"), [(390, 1), (1280, 2)])
def test_cards(site, browser, width, columns):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route(
        "**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-22", "items": ITEMS})
    )
    page.goto(site + "/#/hot")
    cards = page.locator("#hot-list > li")
    cards.first.wait_for()
    assert len({round(cards.nth(i).bounding_box()["x"]) for i in range(cards.count())}) == columns
    src = [c.locator("img").get_attribute("src") if c.locator("img").count() else "" for c in cards.all()]
    assert "snow-crab" in src[0] and "gim" in src[1]
    assert src[2] == "" and "gim" not in src[3]  # 모르는 상표에 엉뚱한 사진을 붙이지 않는다
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
