"""시안(stitch) 반영 (2026-12-23): 지금 뜨는 식품 = PC 두 줄 카드 + 그림, 트렌드 글 = 앱과 같은 로고·탭 아이콘 + 큰 사진 카드."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser  # noqa: E402, F401
from tests.e2e.test_site_browser import site  # noqa: E402, F401

ROWS = [("팥죽", "cook"), ("소문난할아버지김", "seafood"), ("오설록해리포터", None), ("크리스마스과자선물세트", "gift")]
ITEMS = [
    {"keyword": k, "status": "surging", "times": 40.5, "spark": [1, 2, 5], "cause": None, "ask": f"{k} 추천해줘", "art": a}
    for k, a in ROWS
]


@pytest.mark.parametrize(("width", "columns"), [(360, 1), (1100, 2)])
def test_hot_cards_have_a_matching_picture(site, browser, width, columns):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route("**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-22", "items": ITEMS}))
    page.goto(site[0] + "/#/hot")
    cards = page.locator("li.card")
    cards.first.wait_for()
    assert cards.nth(0).locator("img").count() == 1 and cards.nth(0).get_by_text("참고 이미지").is_visible()
    assert cards.nth(1).locator("img").count() == 0 and cards.nth(1).locator("[data-art=seafood]").count() == 1
    # 무엇인지 모르는 이름에는 음식 그림을 그리지 않는다
    assert cards.nth(2).locator("img, [data-art]").count() == 0
    assert len({round(c.bounding_box()["x"]) for c in cards.all()}) == columns
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


@pytest.mark.parametrize("width", [360, 640, 1100])
def test_posts_page_wears_the_app_header(site, browser, width):  # noqa: F811
    base, post = site
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(base + "/trends")
    assert "trendguide" in page.locator("header .logo").inner_text().replace("\n", "")
    assert page.locator("nav.tabbar svg").count() == 4
    card = page.locator(".list .card").first
    assert card.locator(".lthumb").bounding_box()["width"] >= card.bounding_box()["width"] - 4  # 사진은 카드 폭 가득
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    box = card.locator(".lthumb").bounding_box()  # 사진 자리를 눌러도 글이 열린다 (카드 전체가 링크)
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 30)
    page.get_by_role("heading", name=post.title).wait_for()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
