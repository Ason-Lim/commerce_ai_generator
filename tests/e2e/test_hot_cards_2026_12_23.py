"""'지금 뜨는 식품' 카드: PC 두 줄·휴대폰 한 줄, 이름이 맞을 때만 음식 사진 (2026-12-23 시안 반영)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.trend_posts import render  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ROWS = [("대게", "seafood"), ("한효주김", "seafood"), ("지리델피아", None), ("오징어튀김", None), ("크리스마스과자세트", "snack")]
ROWS += [(k, "snack") for k in ("없는간식가", "없는간식나", "없는간식다")] + [("하루견과", "snack")]
ITEMS = [
    {"keyword": k, "status": "surging", "times": 5.0, "spark": [1, 2, 5], "cause": None, "ask": f"{k} 추천해줘", "art": a}
    for k, a in ROWS
]


@pytest.mark.parametrize(("width", "columns"), [(390, 1), (1280, 2)])
def test_cards(site, browser, width, columns):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route(
        "**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-22", "items": ITEMS})
    )
    page.goto(site + "/#/hot")
    cards = page.locator("#hot-list > li")
    cards.first.wait_for()
    page.get_by_role("button", name="더 보기").click()
    assert len({round(cards.nth(i).bounding_box()["x"]) for i in range(cards.count())}) == columns
    src = [c.locator("img").get_attribute("src") if c.locator("img").count() else "" for c in cards.all()]
    assert "snow-crab" in src[0] and "gim" in src[1]
    # 모르는 상표에는 엉뚱한 식품 사진 대신 장보기 사진 + '참고 사진' (2026-12-24)
    assert "grocery" in src[2] and "grocery" in src[3] and src[2] != src[3]
    assert "참고 사진" in cards.nth(2).inner_text() and "참고 사진" not in cards.nth(1).inner_text()
    assert "christmas-cookies" in src[4]  # 견과류 사진이 붙던 것
    assert "grocery" in src[7] and "nuts" in src[8]  # 견과류 사진은 이름이 맞을 때만
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


def test_trend_posts_tab_bar_sits_on_the_bottom(browser):  # noqa: F811
    """휴대폰 '트렌드 글'의 아래 메뉴가 바닥에서 14px 떠 있던 것."""
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.route("**/*", lambda r: r.abort())
    page.set_content(render.index_page([]), wait_until="domcontentloaded")
    box = page.locator("nav.tabbar").bounding_box()
    assert box["y"] + box["height"] == 844 and box["x"] == 0 and box["width"] == 390
    page.close()


def test_card_groups_names_and_offers_two_buttons(site, browser):  # noqa: F811
    """2026-12-24: 읽기 쉬운 이름 · 한 줄 설명 · 관련 검색어 · 상품 보기와 고르는 법."""
    row = dict(ITEMS[1], keyword="소문난할아버지김", display="소문난 할아버지김", what="양념해 구운 조미김이에요.",
               aliases=["할아버지김", "한효주김"], event=None, more={"label": "고르는 법", "ask": "조미김 고를 때 뭘 봐야 해?"})
    page = browser.new_page(viewport={"width": 390, "height": 900})
    sent = []
    page.route("**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-23", "items": [row]}))
    page.route("**/api/chat*", lambda r: (sent.append(r.request.post_data_json), r.fulfill(status=503, json={})))
    page.goto(site + "/#/hot")
    card = page.locator("#hot-list > li").first
    card.wait_for()
    text = card.inner_text()
    assert "소문난 할아버지김" in text and "할아버지김 · 한효주김" in text and "조미김이에요" in text
    assert "소문난 할아버지김" in page.get_by_label("식품·레시피 질문").get_attribute("placeholder")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    card.get_by_role("button", name="고르는 법").click()
    page.wait_for_timeout(300)
    assert sent[-1]["message"] == "조미김 고를 때 뭘 봐야 해?"
    page.close()


@pytest.mark.parametrize("width", [390, 1280])
def test_season_guess_is_marked(site, browser, width):  # noqa: F811
    """2026-12-24: 명절·계절 수요는 '추정' 표시로, 확인된 계기가 있으면 그것만."""
    text = "크리스마스를 앞두고 찾는 사람이 늘어난 것으로 보여요"
    rows = [dict(ITEMS[0], keyword="케이크시트", guess=text),
            dict(ITEMS[1], cause="보도에 나왔어요", cause_url="https://a.kr/1", guess=text)]  # fmt: skip
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route("**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-23", "items": rows}))
    page.goto(site + "/#/hot")
    cards = page.locator("#hot-list > li")
    cards.first.wait_for()
    first, second = cards.nth(0), cards.nth(1)
    assert first.get_by_text("추정", exact=True).is_visible() and text in first.inner_text() and "보도·방송" not in first.inner_text()
    assert text not in second.inner_text() and "계기 보도에 나왔어요" in second.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
