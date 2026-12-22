"""대화 중 휴대폰 입력창은 한 줄, 쓰는 만큼 늘어난다. 안내 글은 지우지 않는다 (2026-12-22)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_home_answer_layout_2026_12_22 import ANSWER  # noqa: E402


def _ask(page, site):  # noqa: F811
    page.route("**/api/chat", lambda r: r.fulfill(json=ANSWER))
    page.goto(site)
    page.fill("#prompt", "랍스터 제철이 언제야?")
    page.keyboard.press("Enter")
    page.get_by_label("제철 달력").wait_for()


@pytest.mark.parametrize("width", [360, 375, 414])
def test_phone_one_line_then_grows(site, browser, width):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 812})
    _ask(page, site)
    height = lambda sel: page.locator(sel).evaluate("e => e.offsetHeight")  # noqa: E731
    one = height("#prompt")
    assert one < 44 and height("footer") < 100
    notice = page.locator("footer").get_by_text("개인정보는 적지 마세요 (외부 AI로 보내져요)")
    assert notice.is_visible() and notice.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.locator("footer").get_by_role("link", name="개인정보처리방침").is_visible()
    page.fill("#prompt", "첫 줄\n둘째 줄\n셋째 줄")
    assert height("#prompt") > one + 40
    page.fill("#prompt", "\n".join(["긴 글"] * 30))
    assert height("#prompt") <= 120
    page.fill("#prompt", "이어서")
    assert height("#prompt") == one
    page.get_by_role("button", name="질문 보내기").click()
    page.wait_for_function("() => document.querySelector('#prompt').value === ''")
    # 옮긴 안내는 대화 끝에 그대로 있다
    for words in (
        "추천 정보는 판매처에서 최종 확인해",
        "일정액의 수수료를 제공받습니다",
        "추천 순서에는 반영하지 않아요",
    ):
        assert page.locator("body").get_by_text(words).last.is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


def test_pc_unchanged(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    _ask(page, site)
    assert page.locator("#prompt").evaluate("e => e.offsetHeight") >= 56
    assert page.locator("footer").get_by_text("일정액의 수수료를 제공받습니다").is_visible()
    page.close()
