"""Stitch 제안에서 고른 것 (2026-12-31): 단위 가격 표 · 테두리 있는 질문 버튼 · 넓은 PC 대화 옆 칸 · 찾아보기 칸."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_home_answer_layout_2026_12_22 import _card  # noqa: E402

ITEMS = [
    _card(1, no=1, per100g=350, weight_label="1kg", go="/go/s-pick-0001/k/k1"),
    _card(2, no=2, per100g=None),
    _card(3, no=3, per100ml=120, per100g=None),
]
LINKS = [
    {"query": f"떡국떡 {x}", "url": f"https://example.com/{x}", "check": "중량을 견주세요"} for x in ("1kg", "가정용")
]
ANSWER = {
    "session_id": "s-pick-0001",
    "stage": "shopping",
    "blocks": [
        {"type": "product_list", "data": {"items": ITEMS}},
        {"type": "search_links", "data": {"title": "네이버 쇼핑에서 직접 찾아보기", "links": LINKS}},
    ],
}


def _open(browser, site, width, scheme="light"):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    page.route("**/api/chat", lambda r: r.fulfill(json=ANSWER))
    page.route("**/api/chat/saved?**", lambda r: r.fulfill(json={"saved": [ITEMS[0]], "recent": []}))
    page.goto(site)
    return page


def _ask(page, text, n):
    page.fill("#prompt", text)
    page.keyboard.press("Enter")
    page.wait_for_function("n => document.querySelectorAll('[aria-label=\"AI 응답\"]').length === n", arg=n)


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 375, 1280, 1400, 1440])
def test_answer(site, browser, width, scheme):  # noqa: F811
    page = _open(browser, site, width, scheme)
    rail = page.get_by_label("대화 옆 칸")
    assert rail.count() == 0  # 첫 화면에는 없다
    _ask(page, "졸깃한 떡국떡", 1)
    main = page.locator("main")
    # 단위 가격은 아는 상품에만
    assert main.get_by_text("100g당 350원", exact=True).count() == 1
    assert main.get_by_text("100ml당 120원", exact=True).count() == 1
    ask = main.get_by_role("button", name="이 상품 질문").first
    assert ask.evaluate("e => getComputedStyle(e).borderTopWidth") == "1px"
    ask.click()
    assert ask.get_attribute("aria-pressed") == "true"
    boxes = [main.get_by_role("link", name=x["query"]).bounding_box() for x in LINKS]
    assert (abs(boxes[0]["y"] - boxes[1]["y"]) < 1) == (width >= 640)
    assert min(b["height"] for b in boxes) >= 44
    assert rail.is_visible() == (width >= 1400)
    if width >= 1400:
        r, m = rail.bounding_box(), main.bounding_box()
        assert (
            r["x"] >= m["x"] + m["width"] - 32 and r["x"] + r["width"] <= width
        )  # 본문(안쪽 여백 32px)과 겹치지 않는다
        assert abs(m["x"] - (width - 900) / 2) < 10  # 본문 자리는 그대로
        assert rail.get_by_text("1개", exact=True).is_visible() and rail.get_by_text("100g당 350원").is_visible()
        assert rail.get_by_text("확인 가격").is_visible()  # 담아 둔 값이라 언제 본 가격인지 함께
        assert "/k/k1" in rail.get_by_role("link").first.get_attribute("href")
        assert page.get_by_label("물어본 것").count() == 0  # 질문 하나면 목차가 필요 없다
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


def test_rail_goes_to_question(site, browser):  # noqa: F811
    page = _open(browser, site, 1440)
    for n, q in enumerate(("졸깃한 떡국떡", "찹쌀이 들어간 떡", "조랭이떡"), 1):
        _ask(page, q, n)
    toc = page.get_by_label("물어본 것")
    assert toc.get_by_role("button").count() == 3
    toc.get_by_role("button", name="찹쌀이 들어간 떡").click()
    page.wait_for_function(
        "() => { const h = document.querySelector('header').offsetHeight;"
        " const y = document.querySelectorAll('[aria-label=\"내 질문\"]')[1].getBoundingClientRect().top;"
        " return y >= h && y < h + 40; }",
        timeout=5000,
    )
    page.close()
