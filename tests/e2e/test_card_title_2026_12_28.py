"""첫 화면 카드 (2026-12-28): 짧은 제목을 보이고, 누르면 원래 질문을 보낸다. 제목이 없는 카드는 질문을 그대로 보인다."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ROWS = [
    {"category": "지금 오르는", "icon": "TrendingUp", "keyword": "전복", "title": "요즘 뜨는 전복, 어떤 걸로 고를까?",
     "question": "요즘 많이 찾는 전복, 나한테 맞는 걸로 보여줘", "note": "오르는 검색어 · 나에게 맞게"},
    {"category": "선물 고르기", "icon": "Gift", "keyword": "한우선물세트", "title": "한우선물세트, 누구께 드릴까?",
     "question": "한우선물세트 추천해 줘", "note": "선물 고르기 · 받는 분과 예산"},
    {"category": "오늘의 식탁", "icon": "ChefHat", "keyword": "표고버섯", "title": "표고버섯으로 뭐 해 먹을까?",
     "question": "표고버섯으로 만들 수 있는 메뉴 세 가지 추천해 줘", "note": "월요일 · 메뉴 고르기"},
    {"category": "알뜰 장보기", "icon": "Wallet", "keyword": "만두", "question": "만두 2만 원 안쪽으로 추천해 줘",
     "note": "알뜰 장보기 · 예산 2만 원"},
]  # fmt: skip


def test_card_shows_title_and_sends_question(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 1000}, locale="ko-KR")
    page.route("**/api/trend-examples", lambda r: r.fulfill(json={"date": "2099-12-28", "items": ROWS}))
    sent = []

    def answer(route):
        sent.append(route.request.post_data_json)
        route.fulfill(json={"session_id": "s-title-01", "stage": "shopping", "blocks": [{"type": "text", "data": {"md": "답"}}]})

    page.route("**/api/chat", answer)
    page.goto(site)
    card = page.get_by_role("button", name="한우선물세트, 누구께 드릴까?")
    card.wait_for()
    assert page.get_by_text("한우선물세트 추천해 줘").count() == 0
    assert page.get_by_role("button", name="만두 2만 원 안쪽으로 추천해 줘").count() == 1
    card.click()
    page.get_by_text("한우선물세트 추천해 줘").first.wait_for()
    assert sent[0]["message"] == "한우선물세트 추천해 줘"
    page.close()
