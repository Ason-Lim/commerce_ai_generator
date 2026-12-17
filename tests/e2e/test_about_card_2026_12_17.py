"""카드 [이 상품 질문] → 입력창 위에 상품 이름 → 질문에 고른 상품 key 가 함께 간다 → × 로 풀린다 (2026-12-17)."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_site_browser import DIST  # noqa: E402

CARD = {
    "mall": "쿠팡",
    "total_price": 6900,
    "price": 6900,
    "url": "https://example.com/1",
    "reasons": [],
    "unverified": [],
}
LIST = {
    "session_id": "s-about-0001",
    "stage": "shopping",
    "blocks": [
        {
            "type": "product_list",
            "data": {
                "items": [
                    {**CARD, "rank": 1, "key": "k1", "title": "훈제란 10구"},
                    {**CARD, "rank": 2, "key": "k2", "title": "구운란 30구"},
                ]
            },
        }
    ],
}
ANSWER = {"session_id": "s-about-0001", "stage": "next_say", "blocks": [{"type": "text", "data": {"md": "답이에요"}}]}


@pytest.mark.parametrize("width", [390, 1280])
def test_ask_about_one_card(site, browser, width):  # noqa: F811
    if not any("이 상품 질문" in p.read_text(encoding="utf-8") for p in (DIST / "assets").glob("*.js")):
        pytest.skip("화면 빌드가 예전 것이에요 — npm --prefix frontend run build")
    page = browser.new_page(viewport={"width": width, "height": 900})
    sent = []

    def chat(route):
        sent.append(json.loads(route.request.post_data))
        route.fulfill(json=LIST if len(sent) == 1 else ANSWER)

    page.route("**/api/chat", chat)
    page.goto(site)
    page.fill("#prompt", "구운란 추천해 줘")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="이 상품 질문").nth(1).click()
    assert "구운란 30구" in page.locator("form [role=status]").inner_text()
    page.fill("#prompt", "이거 사도 돼?")
    page.keyboard.press("Enter")
    page.get_by_text("답이에요").wait_for()
    assert "about" not in sent[0] and sent[1]["about"] == "k2"
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.screenshot(path=f"/tmp/about_{width}.png")
    page.get_by_role("button", name="상품 고르기 풀기").click()
    page.fill("#prompt", "고마워")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert "about" not in sent[2]
    page.close()
