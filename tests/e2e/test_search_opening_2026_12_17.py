"""검색을 시작할 때의 첫 문구 — 손님 말에 맞춘다. '존맛탱'·'혜자'는 손님이 먼저 쓴 때만 (2026-12-17 사용자 결정)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_site_browser import DIST  # noqa: E402

NORMAL = "말씀하신 조건에 맞춰 찾아볼게요"
NEUTRAL = "말씀하신 내용을 살펴보고 있어요"
GIFT = "예산과 구성부터 살펴볼게요"
LABEL = "상품명에 표기가 있는지부터 확인해 볼게요"
VALUE = "가격이랑 양을 같이 놓고 비교해 볼게요"
TASTY = "맛있는 거 찾으시는군요! 후보를 골라 볼게요"
CASES = {
    "사과 추천해 줘": NORMAL,
    "설향 딸기": NORMAL,
    "가성비 좋은 즉석밥 추천해 줘": VALUE,
    "부모님 드릴 맛있는 배 선물 추천해 줘": GIFT,
    "16brix 사과를 추천해 주세요": LABEL,
    "맛있는 유기농 과자 추천해 줘": LABEL,
    "맛있는 디저트 추천해 줘": TASTY,
    "존맛탱 간식 추천해 줘": "존맛탱 후보, 찾아볼게요!",
    "혜자 도시락 있어?": "혜자템, 제가 찾아볼게요!",
    "존맛탱 부모님 선물 추천해 줘": GIFT,
    "당뇨 있는 분 간식 추천해 줘": NORMAL,
    "이거 사도 돼?": NEUTRAL,
    "매운 건 빼고": NEUTRAL,
    "지금 조건을 알려 줘": NEUTRAL,
    "가운데가 축축해": NEUTRAL,
}


def test_opening_line(site, browser):  # noqa: F811
    if not any(NORMAL in p.read_text(encoding="utf-8") for p in (DIST / "assets").glob("*.js")):
        pytest.skip("화면 빌드가 예전 것이에요 — npm --prefix frontend run build")
    page = browser.new_page(viewport={"width": 390, "height": 800})
    page.route("**/api/chat", lambda _route: None)  # 답을 보내지 않고 기다리는 문구만 본다
    got = {}
    for text in CASES:
        page.goto(site)
        page.evaluate("sessionStorage.clear()")
        page.reload()
        page.fill("#prompt", text)
        page.keyboard.press("Enter")
        line = page.locator("main [role=status] [aria-live=polite]").first
        line.wait_for()
        got[text] = line.inner_text()
    assert got == CASES
    # 4초 뒤 바뀌는 문구 — 전체 시험으로 맥이 바쁠 때 4.3초 고정 대기로는 늦게 바뀌어 실패했다 (2026-12-19). 8초까지 기다린다
    page.wait_for_function(
        "() => document.querySelector('main [role=status] [aria-live=polite]')?.innerText === '상품을 찾고 있어요'",
        timeout=8000,
    )
    page.close()


def test_opening_stays_readable_when_answer_is_quick(site, browser):  # noqa: F811
    """답이 바로 와도 '존맛탱 …' 문구는 1초 넘게 보이고, 보통 질문은 늦추지 않는다 (사용자 화면: 문구 없이 결과만)."""
    import json
    import time

    page = browser.new_page(viewport={"width": 390, "height": 800})
    body = json.dumps({"session_id": "s1", "stage": "shopping", "blocks": [{"type": "text", "data": {"md": "답이 왔어요"}}]})
    page.route("**/api/chat", lambda route: route.fulfill(status=200, content_type="application/json", body=body))

    def ask(text: str) -> float:
        page.goto(site)
        page.evaluate("sessionStorage.clear()")
        page.reload()
        page.fill("#prompt", text)
        started = time.monotonic()
        page.keyboard.press("Enter")
        if "존맛" in text:
            page.get_by_text("존맛탱 후보, 찾아볼게요!").wait_for(timeout=1000)
        page.get_by_text("답이 왔어요").wait_for(timeout=5000)
        return time.monotonic() - started

    assert ask("존맛탱 간식 추천해 줘") >= 1.1
    assert ask("사과 추천해 줘") < 1.1
    page.close()
