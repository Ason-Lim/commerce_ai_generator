"""치즈 답 위의 사진 — 한 장·세 장·여섯 장이 화면을 넘치지 않고, 찍은 사람과 사용 조건이 보인다 (2026-12-25)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import blocks as B  # noqa: E402
from app.services.chat import cheese_talk as ct  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401


@pytest.mark.parametrize("width", [375, 1280])
@pytest.mark.parametrize("say,count", [("콩테 뭐야?", 1), ("콩테랑 그뤼에르 차이", 2), ("프랑스 치즈 종류", 6)])
def test_cheese_photos_show_with_credit(site, browser, width, say, count):  # noqa: F811
    got = ct.read(say)
    text, chips = ct.answer(got)
    answer = {
        "session_id": "s-cheese-0001",
        "stage": "shopping",
        "blocks": [B.food_photos(ct.photos(got)), B.text(text), B.chips(chips)],
    }
    page = browser.new_page(viewport={"width": width, "height": 812})
    page.route("**/api/chat", lambda r: r.fulfill(json=answer))
    page.goto(site)
    page.fill("#prompt", say)
    page.keyboard.press("Enter")
    photos = page.locator("figure li img")
    photos.first.wait_for()
    assert photos.count() == count
    for i in range(count):
        photos.nth(i).scroll_into_view_if_needed()
        page.wait_for_function("e => e.complete && e.naturalWidth > 0", arg=photos.nth(i).element_handle())
    credit = page.locator("figure figcaption")
    assert credit.locator("a[href^='https://commons.wikimedia.org/']").count() == count
    assert "CC BY-SA 3.0" in credit.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.close()
