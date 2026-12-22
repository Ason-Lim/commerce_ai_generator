"""첫 화면은 제목 바로 아래 입력창, 답은 결론·조건·짧은 카드 (2026-12-22 UI/UX 의견 반영)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

SEEN = "2026-12-22T14:00:00+09:00"
LONG = "후보 3개 중 표시 상품가만 가장 낮아요 — 상품명에 용량이 없어 더 경제적인지는 비교하지 못했어요"


def _card(n, **kw):
    return {
        "mall": "쿠팡",
        "title": f"시험 랍스터 {n}",
        "key": f"k{n}",
        "rank": n,
        "price": 30000 + n,
        "total_price": 30000 + n,
        "url": f"https://example.com/{n}",
        "reasons": [],
        "unverified": [],
        "seen_at": SEEN,
        **kw,
    }


ANSWER = {
    "session_id": "s-layout-0001",
    "stage": "shopping",
    "blocks": [
        {
            "type": "season",
            "data": {
                "md": "**지금(12월)은 보통 말하는 제철(5~8월)이 아니에요.**",
                "months": [5, 6, 7, 8],
                "now": 12,
                "in_season": False,
            },
        },
        {
            "type": "product_list",
            "data": {
                "items": [
                    _card(1, why=[{"text": LONG, "short": "후보 3개 중 표시 상품가만 가장 낮아요", "basis": "calc"}]),
                    _card(2),
                ]
            },
        },
    ],
}


@pytest.mark.parametrize("width", [375, 1280])
def test_composer_under_title_then_docked(site, browser, width):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 812})
    page.route("**/api/chat", lambda r: r.fulfill(json=ANSWER))
    page.goto(site)
    box = page.locator("#prompt").bounding_box()
    title = page.get_by_role("heading", level=1).bounding_box()
    notice = page.get_by_text("광고 · 제휴 링크 안내").bounding_box()
    assert page.locator("#prompt").count() == 1
    assert title["y"] < box["y"] < notice["y"] and box["y"] + box["height"] < 812 - 60  # 스크롤 없이 보인다
    page.fill("#prompt", "랍스터 제철이 언제야?")
    page.keyboard.press("Enter")
    page.get_by_label("제철 달력").wait_for()
    assert page.locator("footer #prompt").count() == 1 and page.locator("#prompt").count() == 1
    if width == 1280:
        page.keyboard.type("이어서")  # 입력창이 옮겨 가도 바로 이어 적는다
        assert page.locator("#prompt").input_value() == "이어서"
    assert page.get_by_text("확인 기준이에요").count() == 1 and page.get_by_text("확인 가격 ·").count() == 0
    assert page.get_by_text("후보 3개 중 표시 상품가만 가장 낮아요").first.is_visible()
    assert not page.get_by_text("더 경제적인지는").is_visible()  # 긴 까닭은 접힌 곳에
    page.get_by_text("근거·확인할 점 보기").first.click()
    assert page.get_by_text("더 경제적인지는").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
