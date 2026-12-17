"""'내 마음을 맞춰봐' 화면 — 버튼으로 이어 가고, 짧은 답에 '찾아볼게요'라고 하지 않는다 (2026-12-17)."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401


def test_short_answer_is_not_a_search(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 390, "height": 800})
    blocks = [
        {"type": "text", "data": {"md": "어느 쪽이 당기세요?"}},
        {"type": "chips", "data": {"items": ["바삭한 거", "부드러운 거"], "mode": "message"}},
    ]
    body = json.dumps({"session_id": "s1", "stage": "guess", "blocks": blocks})
    asked = []

    def answer(route):
        asked.append(route.request.post_data_json["message"])
        if len(asked) == 1:  # 두 번째는 답하지 않고 기다리는 문구를 본다
            route.fulfill(status=200, content_type="application/json", body=body)

    page.route("**/api/chat", answer)
    page.goto(site)
    page.fill("#prompt", "내 마음을 맞춰봐")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="바삭한 거").wait_for()
    assert page.get_by_text("음식 맞히기").count() == 1 and page.get_by_text("구매 연결").count() == 0
    page.get_by_role("button", name="바삭한 거").click()
    line = page.locator("main [role=status] [aria-live=polite]").first
    line.wait_for()
    assert asked == ["내 마음을 맞춰봐", "바삭한 거"]
    assert line.inner_text() == "말씀하신 내용을 살펴보고 있어요"
    page.close()
