"""종류 목록은 누르는 카드 · 많으면 분류 탭 · 사진 없는 예시 카드는 그림 띠 · PC 고지는 한 줄 + 자세히 (2026-12-23)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import blocks as B  # noqa: E402
from app.services.chat import pick_cards  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

NAMES = {"간식": ["약과", "유과", "양갱"], "음료": ["식혜", "수정과"], "반찬": ["장아찌", "김부각"], "장": ["된장"]}
MD = (
    "**전통 식품**을 종류별로 추렸어요.\n"
    + "".join(f"\n**{g}**" + "".join(f"\n- **{n}** — {n} 설명" for n in ns) for g, ns in NAMES.items())
    + "\n\n달거나 짠 정도는 상품마다 달라요. 원재료·영양정보를 확인해 주세요.\n\n**어느 쪽을 찾으세요?**"
)
CHIPS = ["약과 찾아줘", "유과 찾아줘", "양갱 찾아줘", "식혜 찾아줘", "간식만 보여줘", "선물용으로"]
ANSWER = {
    "session_id": "s-pick-0001",
    "stage": "broad_traditional",
    "blocks": pick_cards.attach([B.text(MD), B.chips(CHIPS)], "broad_traditional"),
}
EXAMPLES = {
    "date": "2099-01-01",
    "items": [
        {"category": "지금 오르는", "icon": "TrendingUp", "keyword": k, "question": f"{k} 추천해 줘", "note": "x", "art": a}
        for k, a in (("대게", "seafood"), ("치킨", "meat"), ("냉동블루베리", "fruit"), ("모르는것", "없는그림"))
    ],
}


@pytest.mark.parametrize("width", [360, 1280])
def test_cards_tabs_and_send(site, browser, width):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    sent = []

    def reply(route):
        sent.append(route.request.post_data_json.get("message"))
        route.fulfill(json=ANSWER)

    page.route("**/api/chat", reply)
    page.goto(site)
    page.fill("#prompt", "전통 식품 쪽으로 보여줘")
    page.keyboard.press("Enter")
    cards = page.get_by_role("button", name="상품 찾기")
    cards.first.wait_for()
    assert cards.count() == 8
    # 카드가 이미 보여 주는 버튼은 되풀이하지 않고, 좁히기 버튼만 남는다
    assert page.get_by_role("button", name="약과 찾아줘").count() == 0
    assert page.get_by_role("button", name="선물용으로").is_visible() and page.get_by_role("button", name="간식 더 보기").is_visible()
    tabs = page.get_by_role("group", name="종류 골라 보기")
    tabs.get_by_role("button", name="반찬").click()
    assert cards.count() == 2 and tabs.get_by_role("button", name="반찬").get_attribute("aria-pressed") == "true"
    tabs.get_by_role("button", name="전체").click()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    # 버튼이 없던 뒤쪽 항목도 눌러서 찾는다
    page.get_by_role("button", name="된장 상품 찾기").click()
    page.wait_for_function("() => document.querySelectorAll('[aria-label=\"내 질문\"]').length === 2")
    assert sent[-1] == "된장 찾아줘"
    page.close()


def test_pc_notice_keeps_fee_and_folds_the_rest(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/api/chat", lambda r: r.fulfill(json=ANSWER))
    page.goto(site)
    page.fill("#prompt", "전통 식품")
    page.keyboard.press("Enter")
    page.get_by_role("button", name="약과 상품 찾기").wait_for()
    foot = page.locator("footer")
    assert foot.get_by_text("일정액의 수수료를 제공받습니다").is_visible()
    assert foot.get_by_text("개인정보는 적지 마세요").is_visible()
    assert not foot.get_by_text("추천 순서에는 반영하지 않아요").is_visible()
    foot.get_by_text("자세히 보기").click()
    assert foot.get_by_text("추천 순서에는 반영하지 않아요").is_visible()
    page.close()


def test_every_example_card_has_a_picture(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/api/trend-examples", lambda r: r.fulfill(json=EXAMPLES))
    page.goto(site)
    page.get_by_text("대게 추천해 줘").wait_for()
    assert page.locator("[data-art]").evaluate_all("els => els.map(e => e.dataset.art)") == ["seafood", "meat", "cook"]
    assert page.get_by_text("참고 이미지").count() == 1  # 냉동블루베리 = 블루베리 사진. 그림에는 적지 않는다
    page.close()
