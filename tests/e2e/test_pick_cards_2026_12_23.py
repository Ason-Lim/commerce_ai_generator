"""종류 목록은 누르는 카드 · 많으면 분류 탭 · 예시 카드는 늘 음식 사진 · PC 고지는 한 줄 + 자세히 (2026-12-23)."""

from __future__ import annotations

import re
from pathlib import Path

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


def _examples(*rows):
    items = [
        {
            "category": "지금 오르는",
            "icon": "TrendingUp",
            "keyword": k,
            "question": f"{k} 추천해 줘",
            "note": "x",
            "art": a,
        }
        for k, a in rows
    ]
    return {"date": "2099-01-01", "items": items}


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
    assert (
        page.get_by_role("button", name="선물용으로").is_visible()
        and page.get_by_role("button", name="간식 더 보기").is_visible()
    )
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


@pytest.mark.parametrize(
    ("rows", "files"),
    [
        # 이름이 맞는 사진. '대맛조개미역국'은 미역국 사진
        (
            (("대게", "seafood"), ("치킨", "meat"), ("대맛조개미역국", "cook"), ("유자", "fruit")),
            ["snow-crab", "fried-chicken", "seaweed-soup", "yuzu"],
        ),
        # 맞는 사진이 없으면 종류 사진. 같은 종류가 겹쳐도 다른 사진이고, 건새우에 생새우 사진을 쓰지 않는다
        (
            (("시금치무침", "cook"), ("도라지", "cook"), ("건새우", "seafood"), ("냉동블루베리", "fruit")),
            ["grocery-table", "grocery-bags", "seafood-mix", "blueberry"],
        ),
        # 2026-12-24 사용자 '이미지가 한라봉 그리고 파스타 같지 않아요' — 한라봉에 포도·망고 사진이 붙던 것
        (
            (("한라봉", "fruit"), ("파스타", "cook"), ("새조개맑은국", "cook"), ("단감", "fruit")),
            ["hallabong", "pasta", "clam-soup", "persimmon"],
        ),
        # 산지·품종이 붙어도 같은 식품 사진, 처음 보는 과일·빵·고기에는 다른 식품 하나가 크게 나온 사진을 쓰지 않는다
        (
            (("문경감홍사과", "fruit"), ("하스카프베리", "fruit"), ("파라타빵", "snack"), ("족발", "meat")),
            ["apple", "fruit-market", "grocery-bags", "grocery-table"],
        ),
        # 2026-12-25 사용자: 참송이버섯에 비빔밥 상차림 사진이 붙던 것
        (
            (("참송이버섯", "cook"), ("양갈비", "meat"), ("호빵", "snack"), ("복숭아사과", "fruit")),
            ["chamsongi", "lamb-chop", "steamed-bun", "apple"],
        ),
    ],
)
def test_example_cards_have_food_photos(site, browser, rows, files):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/api/trend-examples", lambda r: r.fulfill(json=_examples(*rows)))
    page.goto(site)
    page.get_by_text(f"{rows[0][0]} 추천해 줘").wait_for()
    cards = page.locator("button", has_text="추천해 줘")
    srcs = cards.locator("img").evaluate_all("els => els.map(e => e.getAttribute('src').split('/').pop())")
    assert len(srcs) == 4 and all(s.startswith(f) for s, f in zip(srcs, files, strict=True)), srcs
    assert page.get_by_text("참고 이미지").count() == 4
    page.close()


def test_unknown_kind_shows_small_icon_not_a_big_empty_band(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    rows = (("대게", "seafood"), ("치킨", "meat"), ("모르는것", "없는종류"))
    page.route("**/api/trend-examples", lambda r: r.fulfill(json=_examples(*rows)))
    page.goto(site)
    page.get_by_text("모르는것 추천해 줘").wait_for()
    card = page.locator("button", has_text="모르는것 추천해 줘")
    assert card.locator("img").count() == 0
    assert card.locator("[data-art]").bounding_box()["height"] <= 48
    page.close()


def test_recipe_question_uses_the_dish_photo(site, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    data = _examples(("대맛조개", "cook"), ("대게", "seafood"), ("치킨", "meat"))
    data["items"][0]["question"] = "대맛조개미역국 레시피 알려줘"
    page.route("**/api/trend-examples", lambda r: r.fulfill(json=data))
    page.goto(site)
    card = page.locator("button", has_text="대맛조개미역국 레시피")
    assert "seaweed-soup" in card.locator("img").get_attribute("src")
    page.close()


def test_every_named_food_photo_exists():
    """이름만 적고 사진이 없으면 카드가 조용히 비게 된다. 사진마다 출처도 있어야 한다."""
    root = Path(__file__).resolve().parents[2] / "frontend" / "src"
    food = root / "assets" / "food"
    code = (root / "lib" / "foodPhotos.ts").read_text(encoding="utf-8")
    tables = code[code.index("const NAMES") : code.index("const bare")]
    names = set(re.findall(r'"([a-z]+(?:-[a-z]+)*)"', tables))
    assert len(names) > 100 and not [n for n in names if not (food / f"{n}.jpg").exists()]
