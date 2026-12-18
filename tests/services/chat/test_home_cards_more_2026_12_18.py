"""홈 카드 새 틀 (2026-12-18 사용자 '메인 카드가 단조롭다') — 맛보기·혼자 한 끼·원산지.

새 틀은 그날 새로 생긴 대화 기능으로 간다: 찾은 뒤 작은 구성부터(맛보기·혼자) · 상품명 국내산 표기만(원산지).
"""

from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path

import pytest

from app.services.trends import card_plan as cp
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp


def test_new_templates_exist_and_fit():
    assert {"r_trial", "d_solo", "f_origin"} <= set(cp.BY_ID)
    assert cp.fits(cp.BY_ID["f_origin"], cp.kinds_of("고등어"))
    assert not cp.fits(cp.BY_ID["f_origin"], cp.kinds_of("해각포"))  # 가공품엔 원산지 틀을 쓰지 않음
    assert not cp.fits(cp.BY_ID["f_origin"], cp.kinds_of("냉동블루베리"))  # 수입·냉동이 흔한 식품엔 원산지 틀 없음
    assert not cp.fits(cp.BY_ID["d_solo"], cp.kinds_of("포춘쿠키"))  # 간식은 혼자 한 끼 아님
    day = dt.date(2026, 12, 18)
    seen = {cp.choose(cp.SLOT_RISING, cp.kinds_of("감자빵"), day, n=n).id for n in range(10)}
    assert "r_trial" in seen


@pytest.fixture
def shop(sqlite_db, monkeypatch):
    monkeypatch.setitem(
        world_mod.EXTRA,
        "곶감",
        [_cp("곶감 1kg 선물세트", 29900, 12), _cp("곶감 300g", 9900, 11), _cp("반건시 곶감 500g", 15900, 13)],
    )
    monkeypatch.setitem(
        world_mod.EXTRA, "만두", [_cp("고기만두 1.5kg 대용량", 15900, 22), _cp("고기만두 400g", 6900, 21)]
    )
    g = [_cp("국내산 고등어 2마리", 12900, 1), _cp("노르웨이 고등어 1kg", 9900, 2)]
    for k in ("고등어", "국내산 고등어"):
        monkeypatch.setitem(world_mod.EXTRA, k, g)
    return sqlite_db


def test_trial_card_puts_small_payment_first(shop):
    r = World(shop).ask(cp.fill(cp.BY_ID["r_trial"].text, "곶감"))
    assert r["stage"] == "buy_trial" and r["queries"] == ["곶감"] and r["items"][0]["title"] == "곶감 300g"


def test_solo_card(shop):
    r = World(shop).ask(cp.fill(cp.BY_ID["d_solo"].text, "만두"))
    assert r["stage"] == "buy_solo" and r["queries"] == ["만두"] and r["items"][0]["title"] == "고기만두 400g"
    assert "혼자 드실 거라" in r["text"]


def test_origin_card(shop):
    r = World(shop).ask(cp.fill(cp.BY_ID["f_origin"].text, "고등어"))
    assert [i["title"] for i in r["items"]] == ["국내산 고등어 2마리"] and "국내산 표기" in r["text"]


def test_verify_searches_the_food(monkeypatch):
    """검증 검색은 '혼자'·'국내산'·'맛만'이 아니라 식품으로 찾는다."""
    spec = importlib.util.spec_from_file_location(
        "vte", Path(__file__).resolve().parents[3] / "scripts" / "verify_trend_examples.py"
    )
    vte = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vte)
    seen = []
    import app.services.commerce.search as search_mod

    monkeypatch.setattr(search_mod, "collect", lambda req, **kw: seen.append(req.text) or {})
    for tpl, kw in (("r_trial", "곶감"), ("d_solo", "만두"), ("f_origin", "고등어")):
        vte.search(cp.fill(cp.BY_ID[tpl].text, kw))
    from app.services.chat.service import shopping_terms

    assert [shopping_terms(t)[0] for t in seen] == ["곶감", "만두", "고등어"], seen
