"""상품 비교표 칸 너비 (2026-12-28 사용자): 상품·부위·판매자 칸이 한 글자 폭으로 눌리고 값 칸만 넓던 것."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import product_compare  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

SALMON = [
    (
        "영하1도 노르웨이 훈제연어 슬라이스 국내 직접 생산 180g 훈제연어샐러드 연어샐러드 훈제연어샌드위치, 3개, 180g",
        34900,
        [],
    ),
    ("다원 훈제연어필레(통) 1200g~1300g 사이", 32000, []),
    ("동원 연어 훈제프리미엄 세트", 39420, ["프리미엄"]),
]
BEEF = [
    ("한우 1++ 등심 구이용 근내지방도 9 국내산 300g 선물세트 냉장", 52000, ["최상급", "프리미엄", "당일 도축"]),
    ("호주산 와규 채끝 스테이크 200g 3팩", 39900, []),
    ("미국산 초이스 부채살 500g", 15900, []),
]


def _answer(name, items):
    cards = [
        {"key": f"k{i}", "rank": i, "title": t, "price": p, "mall": "쿠팡", "seller_claims": s, "affiliate": True}
        for i, (t, p, s) in enumerate(items, 1)
    ]
    data = product_compare.build(name, {"at": "12/28 12:17", "cards": cards}, None, lambda c: f"/go/{c['key']}")
    return {
        "session_id": "s-width-01",
        "stage": "product_compare",
        "blocks": [{"type": "product_compare", "data": data}],
    }


@pytest.mark.parametrize("name,items", [("훈제연어", SALMON), ("한우", BEEF)])
def test_columns_follow_their_text(site, browser, name, items):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="ko-KR")
    page.route("**/api/chat", lambda r: r.fulfill(json=_answer(name, items)))
    page.goto(site)
    page.fill("#prompt", f"{name} 상품 비교")
    page.get_by_role("button", name="물어보기").click()
    table = page.get_by_label(f"{name} 추천 상품 비교").locator("table")
    table.wait_for()
    widths = dict(
        table.locator("thead th").evaluate_all(
            "els => els.map(e => [e.innerText.trim(), e.getBoundingClientRect().width])"
        )
    )
    product = widths.pop("상품")
    assert product >= 200 and product > max(widths.values())  # 상품 칸이 가장 넓다
    assert min(widths["판매자 표기"], widths.get("부위 · 원산지 · 등급", 999)) >= 80  # 한 글자씩 세로로 눌리지 않는다
    assert widths["상품가"] <= 130 and widths["100g당"] <= 110
    assert table.evaluate("t => t.offsetWidth <= t.parentElement.clientWidth")  # 옆으로 밀지 않아도 다 보인다
    page.close()
