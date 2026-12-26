"""버섯 답 위의 사진 — 치즈 사진과 다른 폴더의 사진도 나오고 화면을 넘치지 않는다 (2026-12-26)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import blocks as B  # noqa: E402
from app.services.chat import mushroom_talk as mt  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401


@pytest.mark.parametrize("width", [375, 1280])
@pytest.mark.parametrize(
    "say,count",
    [
        ("새송이버섯 뭐야?", 1),
        ("표고랑 느타리 차이", 2),
        ("버섯 종류 알려줘", 6),
        ("참송이버섯이 뭐야?", 0),
        ("참송이버섯 구워 먹는 법", 1),
        ("스테이크에 어울리는 버섯은?", 3),
        ("트러플 종류 알려줘", 3),
    ],
)
def test_mushroom_photos_show_with_credit(site, browser, width, say, count):  # noqa: F811
    got = mt.read(say)
    text, chips = mt.answer(got)
    pics = mt.photos(got)
    assert len(pics) == count
    answer = {
        "session_id": "s-mushroom-0001",
        "stage": "mushroom",
        "blocks": [*([B.food_photos(pics)] if pics else []), B.text(text), B.chips(chips)],
    }
    page = browser.new_page(viewport={"width": width, "height": 812}, device_scale_factor=2)
    page.route("**/api/chat", lambda r: r.fulfill(json=answer))
    page.goto(site)
    page.fill("#prompt", say)
    page.keyboard.press("Enter")
    page.get_by_text(chips[0]).first.wait_for()
    photos = page.locator("figure li img")
    assert photos.count() == count
    for i in range(count):
        photos.nth(i).scroll_into_view_if_needed()
        page.wait_for_function("e => e.complete && e.naturalWidth > 0", arg=photos.nth(i).element_handle())
    if count:
        drawn = sum(bool(p.get("ai")) for p in pics)
        assert page.locator("figure figcaption a[href^='https://commons.wikimedia.org/']").count() == count - drawn
        assert page.locator("figure li").get_by_text("AI로 만든 그림", exact=True).count() == drawn
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if out := os.environ.get("SHOT_DIR"):
        page.screenshot(path=f"{out}/{width}_{say[:6]}_{count}.png")
    page.close()
