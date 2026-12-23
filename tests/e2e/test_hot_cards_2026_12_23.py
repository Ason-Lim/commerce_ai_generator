"""'지금 뜨는 식품' 카드: PC 두 줄·휴대폰 한 줄, 이름이나 종류가 맞을 때만 음식 사진 (2026-12-23 시안 반영)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.trend_posts import render  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ROWS = [("대게", "seafood"), ("한효주김", "seafood"), ("오설록해리포터", None), ("오징어튀김", None), ("크리스마스과자세트", "snack")]
ROWS += [(k, "snack") for k in ("없는간식가", "없는간식나", "케이크시트")] + [("하루견과", "snack")]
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
    page.get_by_role("button", name="더 보기").click()
    assert len({round(cards.nth(i).bounding_box()["x"]) for i in range(cards.count())}) == columns
    src = [c.locator("img").get_attribute("src") if c.locator("img").count() else "" for c in cards.all()]
    assert "snow-crab" in src[0] and "gim" in src[1]
    assert src[2] == "" and "gim" not in src[3]  # 모르는 상표에 엉뚱한 사진을 붙이지 않는다
    assert "christmas-cookies" in src[4]  # 견과류 사진이 붙던 것
    assert src[7] == "" and "nuts" in src[8]  # 견과류 사진은 이름이 맞을 때만
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


def test_trend_posts_tab_bar_sits_on_the_bottom(browser):  # noqa: F811
    """휴대폰 '트렌드 글'의 아래 메뉴가 바닥에서 14px 떠 있던 것."""
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.route("**/*", lambda r: r.abort())
    page.set_content(render.index_page([]), wait_until="domcontentloaded")
    box = page.locator("nav.tabbar").bounding_box()
    assert box["y"] + box["height"] == 844 and box["x"] == 0 and box["width"] == 390
    page.close()
