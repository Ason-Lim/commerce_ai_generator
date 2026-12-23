"""비교를 부탁한 답은 바로 나란히 · 예시 질문의 음식 사진은 '참고 이미지' (2026-12-22 Stitch 제안에서 고른 것)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_home_answer_layout_2026_12_22 import _card  # noqa: E402

ANSWER = {
    "session_id": "s-side-0001",
    "stage": "shopping",
    "blocks": [
        {"type": "text", "data": {"md": "**고른 기준** 100g당 가격", "box": True}},
        {
            "type": "product_list",
            "data": {
                "side": True,
                "items": [
                    _card(1, no=1, label_marks=["국내산찹쌀 50.8%"], seller_claims=["국내산 표기", "HACCP"]),
                    _card(2, no=2),
                    _card(3, no=3),
                ],
            },
        },
        {
            "type": "product_list",
            "data": {"title": "다른 후보 1개", "range": "④", "collapsed": True, "items": [_card(4, no=4)]},
        },
    ],
}
EXAMPLES = {
    "date": "2099-01-01",
    "items": [
        {
            "category": "때·행사",
            "icon": "CalendarDays",
            "keyword": k,
            "question": f"{k} 비교해서 추천해 줘",
            "note": "x",
        }
        for k in ("새알심", "랍스터", "이름없는음식", "블루베리")
    ],
}


@pytest.mark.parametrize("width", [375, 1280])
def test_side_by_side(site, browser, width):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.route("**/api/chat", lambda r: r.fulfill(json=ANSWER))
    page.route("**/api/trend-examples", lambda r: r.fulfill(json=EXAMPLES))
    page.goto(site)
    page.get_by_text("이름없는음식 비교해서").wait_for()
    assert page.get_by_text("참고 이미지").count() == 3  # 이름이 맞는 사진이 없으면 종류 그림
    page.fill("#prompt", "새알심 2~3개 비교해서 추천해 줘")
    page.get_by_role("button", name="물어보기").click()
    side = page.get_by_label("나란히 비교")
    side.wait_for()
    cards = side.locator("ul > li")
    # 답이 뜨며 스크롤되는 동안에도 어긋나지 않게 한 번에 잰다
    boxes = cards.evaluate_all("els => els.map(e => { const b = e.getBoundingClientRect(); return {x: b.x, y: b.y}; })")
    rows = cards.evaluate_all("els => els.map(e => e.querySelector('dl').getBoundingClientRect().y)")
    if width == 1280:
        assert len({round(b["y"]) for b in boxes}) == 1 and boxes[0]["x"] < boxes[1]["x"] < boxes[2]["x"]
        assert max(rows) - min(rows) < 1.5  # 같은 항목은 같은 높이
    else:
        assert (
            boxes[0]["x"] < width < boxes[1]["x"] + 60 and max(rows) - min(rows) < 1.5
        )  # 옆으로 넘기고 줄 높이는 같다
        strip = page.get_by_label("상품별 가격").get_by_role("button")
        assert strip.count() == 3 and "30,003원" in strip.nth(2).inner_text()
        assert side.get_by_text("1 / 3").is_visible()
        strip.nth(2).click()
        side.get_by_text("3 / 3").wait_for()
        # 부드럽게 넘어가는 중일 수 있어, 세 번째 카드가 화면 안에 다 들어올 때까지 기다린다
        page.wait_for_function(
            "() => { const b = document.querySelectorAll('[aria-label=\"나란히 비교\"] ul > li')[2].getBoundingClientRect();"
            " return b.left >= 0 && b.right <= innerWidth; }",
            timeout=5000,
        )
    first = cards.nth(0).inner_text()
    assert "국내산찹쌀 50.8% · HACCP" in first and "국내산 표기" not in first
    assert "적힌 것 없음" in cards.nth(1).inner_text()
    assert page.get_by_text("우리가 확인한 내용은 아니에요").is_visible()
    assert not page.get_by_text("시험 랍스터 4").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()
