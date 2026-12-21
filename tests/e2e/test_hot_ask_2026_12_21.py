"""'지금 뜨는 식품' 입력창 (2026-12-21 사용자 화면): 파란 포커스 줄이 없고, 물으면 보던 식품 수가 대화로 함께 간다."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_site_browser import DIST  # noqa: E402

ITEMS = [
    {
        "keyword": f"식품{i}",
        "status": "surging",
        "times": 5.0,
        "spark": [1, 2, 5],
        "cause": None,
        "ask": f"식품{i} 추천해줘",
    }
    for i in range(1, 19)
]
ANSWER = {"session_id": "s-hot-0001", "stage": "shopping_hot", "blocks": [{"type": "text", "data": {"md": "답이에요"}}]}


@pytest.mark.parametrize(("width", "expand", "seen"), [(390, False, 6), (1280, True, 16)])
def test_ask_from_hot_page(site, browser, width, expand, seen, tmp_path):  # noqa: F811
    if not any("ai-food-pending-hot" in p.read_text(encoding="utf-8") for p in (DIST / "assets").glob("*.js")):
        pytest.skip("화면 빌드가 예전 것이에요 — npm --prefix frontend run build")
    page = browser.new_page(viewport={"width": width, "height": 900})
    sent = []

    def chat(route):
        sent.append(json.loads(route.request.post_data))
        route.fulfill(json=ANSWER)

    page.route("**/api/chat", chat)
    page.route(
        "**/api/trends/surge", lambda r: r.fulfill(json={"status": "ok", "data_until": "2026-12-20", "items": ITEMS})
    )
    page.goto(site + "/#/hot")
    box = page.get_by_label("식품·레시피 질문")
    box.wait_for()
    if expand:
        page.get_by_role("button", name="더 보기").click()
    border = "e => getComputedStyle(e.parentElement).borderColor"
    before = box.evaluate(border)
    box.click()
    page.keyboard.type("더 알려 줄 있나요")
    assert box.evaluate("e => e.matches(':focus-visible') && getComputedStyle(e).outlineStyle") == "none"
    page.wait_for_timeout(300)
    assert box.evaluate(border) != before  # 어디에 쓰는 중인지는 바깥 상자의 은은한 테두리로 보인다
    page.screenshot(path=str(tmp_path / f"hot_{width}.png"))
    page.keyboard.press("Enter")
    page.get_by_text("답이에요").wait_for()
    assert sent[0]["message"] == "더 알려 줄 있나요" and sent[0]["seen_hot"] == seen
    page.fill("#prompt", "고마워")  # 다음 말부터는 대화 기록이 잇는다
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    assert "seen_hot" not in sent[1] and sent[1]["session_id"] == "s-hot-0001"
    # 카드의 [추천 상품 보기]는 그 식품을 묻는 말 — 목록 수를 보내지 않는다
    page.goto(site + "/#/hot")
    page.get_by_role("button", name="추천 상품 보기").first.click()
    page.wait_for_timeout(300)
    assert sent[-1]["message"] == "식품1 추천해줘" and "seen_hot" not in sent[-1]
    page.close()
