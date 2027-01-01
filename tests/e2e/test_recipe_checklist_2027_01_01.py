"""화면 시험: 레시피 카드의 재료 장보기 체크리스트 — 갈래 버튼, 체크 = 집에 있음, 체크하지 않은 것만 찾기 (2027-01-01)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import recipe_shop  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

ROWS = [("크로와상", "2개"), ("슬라이스 치즈", "2장"), ("계란", "3개"), ("우유", "2큰술"), ("버터", "1작은술"), ("소금", "약간"), ("후추(선택)", "약간"), ("물", "1큰술")]  # fmt: skip
STEPS = [
    "볼에 계란 3개, 우유, 물, 소금을 넣고 젓가락으로 노른자가 풀어질 때까지 저어 주세요.",
    "크로와상은 빵칼로 옆면을 가르되, 한쪽이 붙어 있게 해 주세요.",
    "프라이팬에 버터를 넣고 약불에서 녹여 주세요.",
    "계란물을 붓고 주걱으로 천천히 저어 주세요. 후추를 쓴다면 이때 뿌려 주세요.",
    "갈라 둔 크로와상에 슬라이스 치즈와 스크램블드에그를 올리고 덮어 주세요.",
]
SHOT = os.environ.get("CHECKLIST_SHOTS")


def _card():
    data = {
        "recipe_id": "ai-c", "title": "치즈 계란 크로와상 샌드위치", "image": None, "meta": ["2인분"], "servings": "2인분",
        "summary": "부드럽게 익힌 스크램블드에그와 치즈를 크로와상에 끼워 넣은 간단한 샌드위치입니다.",
        "source": {"level": "ai_suggestion", "label": "AI 제안 레시피 · 원문 아님", "name": "AI 제안", "ref": ""},
        "ingredients": [{"id": f"i{n}", "name": a, "amount": b, "raw": b, "reference": None, "quantity_known": b != "약간"} for n, (a, b) in enumerate(ROWS)],
        "extra_ingredients": [], "steps": [{"no": n, "text": t, "image": None} for n, t in enumerate(STEPS, 1)],
        "tips": [], "notes": [], "basis": {"cup_ml": None},
    }  # fmt: skip
    recipe_shop.annotate(data)
    return {"type": "recipe_card", "data": data}


@pytest.mark.parametrize(("name", "width"), [("PC", 1280), ("휴대폰", 390)])
def test_checklist(site, browser, name, width):  # noqa: F811
    page = browser.new_page(
        viewport={"width": width, "height": 2200 if SHOT else 900}, device_scale_factor=2 if SHOT else 1
    )
    said, status = [], dict.fromkeys(dict(ROWS))

    def reply(route):
        body = route.request.post_data_json
        msg = body.get("message") or ""
        said.append((msg, bool(body.get("record_only"))))
        out = {"session_id": "s-check-0001", "stage": "recipe_judgement", "blocks": []}
        for n in ROWS:
            if body.get("record_only") and n[0] in msg:
                status[n[0]] = "have" if msg.endswith("있어요") else "absent"
        if msg == "크로와상 샌드위치 만드는 법":
            out.update(stage="recipe_guide", blocks=[_card()])
        elif not body.get("record_only"):
            out.update(stage="recipe_products", blocks=[{"type": "text", "data": {"md": "찾은 상품이에요"}}])
        rows = {n: {"status": s, "stock": None, "gap": None, "excluded": False} for n, s in status.items()}
        out["recipe_rows"] = {"recipe_id": "ai-c", "rows": rows, "shop_intent": False}
        route.fulfill(json=out)

    page.route("**/api/chat", reply)
    page.goto(site)
    page.fill("#prompt", "크로와상 샌드위치 만드는 법")
    page.keyboard.press("Enter")
    box = page.get_by_role("region", name="재료", exact=True)
    box.wait_for()
    assert box.get_by_role("checkbox").count() == 7  # 물은 체크할 것이 아니다
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    if SHOT:
        box.screenshot(path=f"{SHOT}/{name}_1_처음.png")

    chips = box.get_by_role("group", name="재료 갈래")
    chips.get_by_role("button", name="빵·면·곡물").click()
    assert box.get_by_role("checkbox").count() == 1
    if SHOT:
        box.screenshot(path=f"{SHOT}/{name}_2_갈래_고름.png")
    chips.get_by_role("button", name="전체").click()

    for n in ("계란", "우유", "소금"):
        box.get_by_role("checkbox", name=f"{n} 집에 있어요").click()
    box.get_by_text("7가지 중 3가지 있음").wait_for()
    buy = page.get_by_role("region", name="살 재료")
    buy.get_by_text("후추 — 집에 있는지 먼저 봐 주세요", exact=False).wait_for()
    if SHOT:
        page.wait_for_timeout(500)
        page.get_by_role("article").first.screenshot(path=f"{SHOT}/{name}_3_체크한_뒤.png")
    buy.get_by_role("button", name="살 재료 상품 보기").click()
    page.get_by_text("찾은 상품이에요").first.wait_for()
    assert said[-2:] == [("크로와상, 슬라이스 치즈, 버터 없어요", True), ("부족한 재료 상품 보여줘", False)]
    page.close()
