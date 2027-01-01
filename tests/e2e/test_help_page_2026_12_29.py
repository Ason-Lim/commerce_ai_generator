"""화면 시험 '문의 나누기' (2026-12-29) — 환불은 산 곳을 묻고, 문의하기에서 보낸 글이 내 보관함에 보인다."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.cs import inquiry  # noqa: E402
from tests.e2e.test_my_shelf import browser, shelf_site  # noqa: E402,F401
from tests.e2e.test_site_browser import NAMELESS_JS  # noqa: E402

SIZES = [(1280, 900), (390, 844), (360, 740)]
WIDE_JS = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"


@pytest.fixture(params=SIZES, ids=lambda s: str(s[0]))
def page(request, browser):  # noqa: F811
    inquiry.reset_limits()
    ctx = browser.new_context(viewport={"width": request.param[0], "height": request.param[1]}, locale="ko-KR")
    yield ctx.new_page()
    ctx.close()


def _say(page, text):
    page.get_by_label("쇼핑 질문").fill(text)
    page.get_by_role("button", name="질문 보내기").click()


def test_refund_to_help_page_to_shelf(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/")
    _say(page, "환불해 주세요")
    page.get_by_role("group", name="어디에서 사셨어요?").get_by_role("button", name="쿠팡", exact=True).click()
    page.get_by_text("쿠팡 앱의 주문 목록").wait_for()
    assert page.get_by_text("문의 도우미").count() == 2
    assert page.get_by_role("group", name="어디에서 사셨어요?").count() == 0  # 지난 질문은 다시 누르지 않는다
    assert page.get_by_role("link", name="쿠팡 열기").get_attribute("href") == "https://www.coupang.com"
    assert page.evaluate(WIDE_JS) <= 0

    page.get_by_role("link", name="문의 남기기").click()
    page.get_by_role("heading", name="문의하기").wait_for()
    assert page.get_by_role("button", name="산 곳에서 해결이 안 돼요").get_attribute("aria-pressed") == "true"
    page.get_by_role("button", name="추천이 이상해요").click()
    page.get_by_role("button", name="문의 보내기").click()
    assert "조금만 더" in page.get_by_role("alert").inner_text()  # 빈 글은 보내지 않는다
    page.get_by_label("무슨 일인지 적어 주세요").fill("떡국 떡을 찾았는데 떡볶이 떡이 나왔어요")
    assert page.evaluate(WIDE_JS) <= 0 and page.evaluate(NAMELESS_JS) == []
    page.get_by_role("button", name="문의 보내기").click()
    page.get_by_text("추천이 맞지 않아 죄송해요").wait_for()  # 2026-12-29: 보내는 즉시 자동 답변
    assert page.get_by_role("link", name="떡국 떡 다시 찾기").is_visible()
    assert page.evaluate(WIDE_JS) <= 0 and page.evaluate(NAMELESS_JS) == []
    page.get_by_role("link", name="내 보관함의 문의").click()
    box = page.get_by_role("region", name="문의")
    box.get_by_text("떡국 떡을 찾았는데").wait_for()
    assert box.get_by_text("자동 답변").is_visible() and page.evaluate(WIDE_JS) <= 0
    page.once("dialog", lambda d: d.accept())
    box.get_by_role("button", name="지우기").first.click()
    page.get_by_text("문의를 지웠어요").wait_for()
    assert page.get_by_text("떡국 떡을 찾았는데").count() == 0


def test_our_mistake_goes_to_a_person(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/#/help/order")
    page.get_by_label("무슨 일인지 적어 주세요").fill("쿠팡에서 산 사과가 늦게 왔는데 환불을 안 해 줘요")
    page.get_by_role("button", name="문의 보내기").click()
    page.get_by_text("1372 소비자상담센터").wait_for()
    page.get_by_role("button", name="여기 정보가 잘못됐어요").click()
    page.get_by_text("사람이 확인할게요").wait_for()


def test_talk_can_be_erased_one_by_one(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/")
    _say(page, "사과 추천해줘")
    page.wait_for_function("() => localStorage.getItem('ai-food-sessions')")
    page.goto(shelf_site + "/#/me/erase")
    page.get_by_role("button", name="사과 대화 지우기").wait_for()
    assert page.get_by_role("button", name="내 기록 모두 지우기").is_visible() and page.evaluate(WIDE_JS) <= 0
    page.once("dialog", lambda d: d.accept())
    page.get_by_role("button", name="사과 대화 지우기").click()
    page.get_by_text("대화를 지웠어요").wait_for()
    assert page.get_by_role("button", name="사과 대화 지우기").count() == 0
    assert page.evaluate("() => localStorage.getItem('ai-food-sessions')") == "[]"


def test_failed_send_keeps_the_text(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/#/help/site")
    page.route("**/api/me/inquiry", lambda route: route.fulfill(status=500, body="{}"))
    page.get_by_label("무슨 일인지 적어 주세요").fill("비교표가 잘려 보여요")
    page.get_by_role("button", name="문의 보내기").click()
    assert "보내지 못했어요" in page.get_by_role("alert").inner_text()
    assert page.get_by_label("무슨 일인지 적어 주세요").input_value() == "비교표가 잘려 보여요"
    assert page.get_by_text("접수했어요", exact=True).count() == 0


def test_footer_links_to_help(shelf_site, page):  # noqa: F811
    page.goto(shelf_site + "/#/hot")
    page.locator("footer").get_by_role("link", name="문의하기").click()
    page.get_by_role("heading", name="문의하기").wait_for()
