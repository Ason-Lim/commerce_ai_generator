"""화면 시험 '생활 패턴 기억' (2027-01-01) — 꺼 두면 안 보이고, 동의한 것만 기억하고, 하나씩·모두 지운다.

그림이 필요하면 HABIT_SHOTS=<폴더> 를 주고 돌린다."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")

from tests.e2e.test_my_shelf import browser, shelf_site  # noqa: E402, F401

SIZES = {"pc": {"width": 1280, "height": 900}, "phone": {"width": 390, "height": 844}}


def _shot(page, name):
    if folder := os.getenv("HABIT_SHOTS"):
        page.set_viewport_size(dict(SIZES[page.size], height=2400))  # 아래 탭과 위 줄에 가리지 않게
        page.wait_for_timeout(200)
        page.locator("section[aria-labelledby=shelf-habit]").screenshot(path=str(Path(folder) / f"{name}.png"))
        page.set_viewport_size(SIZES[page.size])


def _ask(page, say):
    key = page.evaluate("localStorage.getItem('ai-food-habit')")
    return page.evaluate(
        "b => fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:b}).then(r=>r.json())",
        json.dumps({"message": say, "habit": key}),
    )


@pytest.fixture
def page(shelf_site, browser, request):  # noqa: F811
    ctx = browser.new_context(viewport=SIZES[request.param], device_scale_factor=2)
    p = ctx.new_page()
    p.size, p.urls = request.param, []
    p.on("request", lambda r: p.urls.append(r.url))
    p.on("dialog", lambda d: d.accept())
    p.goto(f"{shelf_site}/#/me")
    yield p
    ctx.close()


@pytest.mark.parametrize("page", ["pc"], indirect=True)
def test_hidden_while_off(page, monkeypatch):
    monkeypatch.delenv("HABIT_MEMORY", raising=False)
    page.reload()
    page.wait_for_selector("#shelf-prefs")
    page.wait_for_timeout(300)
    assert page.locator("#shelf-habit").count() == 0
    assert "생활 패턴" not in page.inner_text("body")
    page.goto(page.url.replace("#/me", "#/privacy"))
    page.wait_for_timeout(300)
    assert "주량" not in page.inner_text("body")


@pytest.mark.parametrize("page", list(SIZES), indirect=True)
def test_consent_view_drop_stop(page, monkeypatch):
    monkeypatch.setenv("HABIT_MEMORY", "on")
    page.reload()
    page.wait_for_selector("#shelf-habit")
    box = page.locator("section[aria-labelledby=shelf-habit]")
    assert box.locator("input:checked").count() == 0  # 미리 골라 두지 않는다
    agree = box.get_by_role("button", name="고른 것만 기억하기")
    assert agree.is_disabled()
    _shot(page, f"1_동의_{page.size}")
    box.get_by_text("끼니와 준비 방식을 기억하는 데").click()
    assert agree.is_disabled()  # 만 14세 확인 전
    box.get_by_text("민감정보인 몸 상태").click()
    box.get_by_text("만 14세 이상이에요").click()
    agree.click()
    page.wait_for_selector("text=아직 기억한 것이 없어요")
    for say in (
        "간단한 야식 추천해줘",
        "속이 쓰리는데 추천 음식",
        "내 주량은 소주 반 병이야",
        "엄마가 변비인데 뭐 드리지",
    ):
        _ask(page, say)
    page.reload()
    page.wait_for_selector("text=주량 소주 반 병")
    text = box.inner_text()
    assert "야식" in text and "속쓰림" in text and "변비" not in text
    _shot(page, f"2_기억한것_{page.size}")
    box.get_by_role("button", name="속쓰림 지우기").click()
    page.wait_for_selector("text='속쓰림' 기록을 지웠어요")
    key = page.evaluate("localStorage.getItem('ai-food-habit')")
    assert key and not any(key in u for u in page.urls)  # 여는 값은 주소에 싣지 않는다
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    box.get_by_role("button", name="그만 기억하기").click()
    page.wait_for_selector("text=그만 기억할게요")
    assert page.evaluate("localStorage.getItem('ai-food-habit')") is None
    assert agree.is_visible()


@pytest.mark.parametrize("page", ["phone"], indirect=True)
def test_forget_all_clears_it_and_privacy_page_tells(page, monkeypatch):
    monkeypatch.setenv("HABIT_MEMORY", "on")
    page.reload()
    page.wait_for_selector("#shelf-habit")
    for t in ("민감정보인 몸 상태", "만 14세 이상이에요"):
        page.get_by_text(t).click()
    page.get_by_role("button", name="고른 것만 기억하기").click()
    page.wait_for_selector("text=아직 기억한 것이 없어요")
    page.get_by_role("button", name="보관함·최근 대화 기록 지우기").click()
    page.wait_for_selector("text=기록을 모두 지웠어요")
    assert page.evaluate("localStorage.getItem('ai-food-habit')") is None
    page.goto(page.url.replace("#/me", "#/privacy"))
    page.wait_for_selector("text=몸 상태와 주량 (민감정보")
