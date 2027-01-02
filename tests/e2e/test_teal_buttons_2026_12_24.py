"""2026-12-24 화면 다듬기: 작은 청록 '상품 보기', 어두운 화면에서도 읽히는 첫 화면, 좁은 휴대폰."""

from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ITEM = {"keyword": "소문난할아버지김", "display": "소문난 할아버지김", "status": "surging", "times": 17.8, "spark": [1, 2, 5],
        "what": "양념해 구운 조미김이에요.", "aliases": ["할아버지김", "한효주김"], "cause": None, "ask": "김 추천해줘",
        "art": "seafood", "more": {"label": "고르는 법", "ask": "조미김 고를 때 뭘 봐야 해?"}}


@pytest.mark.parametrize("width", [320, 360, 390, 430, 1100])
def test_product_button_is_small_and_teal(site, browser, width):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route("**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-23", "items": [ITEM]}))
    page.goto(site + "/#/hot")
    go = page.get_by_role("button", name="소문난 할아버지김 상품 보기")
    go.wait_for()
    more = page.get_by_role("button", name="고르는 법").bounding_box()
    box, card = go.bounding_box(), page.locator("#hot-list > li").bounding_box()
    assert box["width"] < card["width"] * 0.45 and box["height"] <= 40
    assert abs(more["y"] - box["y"]) < 1 and more["x"] < box["x"]  # 두 버튼은 한 줄, 오른쪽 끝
    assert card["x"] + card["width"] - (box["x"] + box["width"]) < 24
    assert go.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(15, 118, 110)"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


def _lum(css: str) -> float:
    ch = [int(x) / 255 for x in re.findall(r"\d+", css)[:3]]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 1100])
def test_home_question_cards_are_readable(site, browser, scheme, width):  # noqa: F811
    """어두운 화면에서 흰 카드에 흰 글자라 질문이 보이지 않던 것."""
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    page.route("**/api/trend-examples", lambda r: r.fulfill(status=503, json={}))
    page.goto(site)
    text = page.get_by_text(re.compile("추천해 ?줘")).first
    text.wait_for()
    fg = text.evaluate("e => getComputedStyle(e).color")
    bg = text.evaluate("e => getComputedStyle(e.closest('button')).backgroundColor")
    hi, lo = sorted((_lum(fg), _lum(bg)), reverse=True)
    assert (hi + 0.05) / (lo + 0.05) >= 4.5
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
