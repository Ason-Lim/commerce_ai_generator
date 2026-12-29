"""식품 이야기 답의 사진과 유튜브·블로그 목록 — 그림이 뜨고 새 창으로 열리며 화면을 넘치지 않는다 (2026-12-29)."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("playwright.sync_api")

from app.services.chat import blocks as B  # noqa: E402
from app.services.chat import food_talk as ft  # noqa: E402
from tests.e2e.test_header_layout_2026_11_23 import browser, site  # noqa: E402, F401

LONG = "샌드위치 양상추 로메인 예쁘게 넣는 법 무너지지 않게 쌓고 포장하는 순서까지 하나씩 보여 드려요"


def _open(browser, site, width, blocks, wait):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": 812}, device_scale_factor=2)
    page.route(
        "**/api/chat", lambda r: r.fulfill(json={"session_id": "s-foodtalk-0001", "stage": ft.STAGE, "blocks": blocks})
    )
    page.route("https://i.ytimg.com/**", lambda r: r.abort())
    page.goto(site)
    page.fill("#prompt", "찾아 주세요")
    page.keyboard.press("Enter")
    page.get_by_text(wait).first.wait_for()
    return page


def _shot(page, name):
    if out := os.environ.get("SHOT_DIR"):
        page.wait_for_timeout(900)
        page.screenshot(path=f"{out}/{name}.png")


@pytest.mark.parametrize("width", [375, 1280])
def test_media_links(site, browser, width):  # noqa: F811
    videos = [{"title": f"{LONG} {n}", "url": f"https://www.youtube.com/watch?v=a{n}", "source": "채널", "date": "2026-05-01", "thumb": None} for n in range(3)]  # fmt: skip
    posts = [{"title": f"{LONG} {n}", "url": f"https://blog.naver.com/a/{n}", "source": "살림 블로그", "date": "2026-05-01"} for n in range(3)]  # fmt: skip
    posts.append({"title": "여는 주소가 이상한 글", "url": "javascript:alert(1)", "source": "", "date": None})
    more = ft.media_links("샌드위치 양상추 넣는 법", ["blog", "video"])
    page = _open(
        browser,
        site,
        width,
        [B.text("찾아봤어요."), B.media_links(videos, posts, more, note="제목을 보고 골랐어요.")],
        "블로그 글",
    )
    links = page.locator("section[aria-label='유튜브 영상'] a, section[aria-label='블로그 글'] a")
    assert links.count() == 6
    assert all(links.nth(n).get_attribute("target") == "_blank" for n in range(6))
    assert page.locator("a[href^='javascript']").count() == 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    _shot(page, f"media_{width}")
    page.close()


@pytest.mark.parametrize("width", [375, 1280])
def test_photos_from_every_folder(site, browser, width):  # noqa: F811
    pics = ft.photos(["로메인", "양상추", "딸기", "브리치즈"], 4)
    assert len(pics) == 4
    page = _open(browser, site, width, [B.food_photos(pics), B.text("설명이에요.")], "설명이에요.")
    shown = page.locator("figure li img")
    assert shown.count() == 4
    for n in range(4):
        shown.nth(n).scroll_into_view_if_needed()
        page.wait_for_function("e => e.complete && e.naturalWidth > 0", arg=shown.nth(n).element_handle())
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    _shot(page, f"photos_{width}")
    page.close()
