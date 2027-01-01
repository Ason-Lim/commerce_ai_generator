"""'살 재료 상품 보기'를 누르면 답은 한 번만 — 자동 찾기가 같은 상품을 또 찾지 않는다 (2026-12-23 사용자 PDF)."""

from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")

from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401
from tests.e2e.test_my_shelf import _recipe_block  # noqa: E402

ASK = "부족한 재료 상품 보여줘"


def test_shortage_products_come_once(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    asked, state = [], {"대게": None, "마늘": None, "intent": False}

    def reply(route):
        body = route.request.post_data_json
        said = body.get("message") or ""
        out = {"session_id": "s-once-0001", "stage": "recipe_judgement", "blocks": []}
        if said == ASK:
            asked.append(said)
            state["intent"] = True  # 서버도 이 말을 장보기 뜻으로 기록한다
            out.update(stage="recipe_products", blocks=[{"type": "text", "data": {"md": "알려 주신 재료의 상품이에요"}}])
        elif "없어요" in said:
            assert said == "대게 없어요"  # 체크한 마늘은 살 것이 아니다
            state["대게"] = "absent"
        elif said == "마늘 있어요":
            state["마늘"] = "have"
        elif "마늘" in said:
            state["마늘"] = "short"
        elif not body.get("record_only"):
            out.update(stage="recipe_card", blocks=[_recipe_block("대게찜", ["대게", "마늘"])])
        rows = {n: {"status": state[n], "stock": None, "excluded": False} for n in ("대게", "마늘")}
        out["recipe_rows"] = {"recipe_id": "r-대게찜", "rows": rows, "shop_intent": state["intent"]}
        route.fulfill(json=out)

    page.route("**/api/chat", reply)
    page.goto(site)
    page.fill("#prompt", "대게찜 레시피")
    page.keyboard.press("Enter")
    page.get_by_role("checkbox", name="마늘 집에 있어요").click()
    page.get_by_role("button", name="살 재료 상품 보기").click()
    page.get_by_text("알려 주신 재료의 상품이에요").first.wait_for()
    page.wait_for_timeout(2600)  # 자동 찾기가 기다리는 1.8초보다 길게
    assert asked == [ASK] and page.get_by_text("알려 주신 재료의 상품이에요").count() == 1
    page.close()
