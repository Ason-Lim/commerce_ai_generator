"""2026-11-29 폐쇄몰 화면 형태 A·B·C · 제안서 템플릿 디자인 · 확정 전 수정."""
from __future__ import annotations

import os

import pytest
from cryptography.fernet import Fernet

os.environ.setdefault("CORPMALL_KEY", Fernet.generate_key().decode())

from app.services.corpmall import design, store  # noqa: E402


def _spec(slug, **kw):
    return {"slug": slug, "client": "샘플공사", "title": "설 선물", "opens_at": "2026-12-01T09:00",
            "closes_at": "2026-12-10T18:00", "delivery_mode": "individual",
            "items": [{"id": "A", "name": "한과", "tier": "식품"}, {"id": "B", "name": "감귤", "tier": "과일"}], **kw}


@pytest.fixture
def eng():
    store.reset_limits()
    return store.engine()


def test_check_defaults_and_errors():
    assert design.check({})["layout"] == "A"
    assert design.check({"occasion": "birthday"})["layout"] == "C"            # 한 명씩 받는 선물은 단계형 추천
    assert design.check({}, n_items=12)["layout"] == "B"
    d = design.check({"layout": "b", "occasion": "promo", "version": "claude", "accent": "#0b6e99", "headline": " 가  나 "})
    assert d["layout"] == "B" and d["accent"] == "#0B6E99" and d["headline"] == "가 나"
    for bad in ({"layout": "D"}, {"version": "x"}, {"accent": "red"}, {"occasion": "../x"}):
        with pytest.raises(design.DesignError):
            design.check(bad)


def test_accent_is_readable_on_white():
    for d in ({"accent": "#E8F5E9"}, {"occasion": "birthday"}, {"occasion": "nope"}):
        acc = design.accent_of(design.check(d))
        rgb = tuple(int(acc[i:i + 2], 16) for i in (1, 3, 5))
        assert design.contrast_white(rgb) >= 4.5, (d, acc)


def test_create_with_design_and_public(eng):
    m = store.create_mall(eng, _spec("t-dz-a", design={"layout": "C", "occasion": "birthday", "card_message": "축하해요"}))
    assert m["design"]["layout"] == "C"
    pub = store.public_mall(store.get_mall(eng, mall_id=m["mall_id"]))
    assert pub["design"]["layout"] == "C" and pub["design"]["card_message"] == "축하해요"
    assert pub["design"]["headline"] == "샘플공사 설 선물"
    with pytest.raises(store.MallError):
        store.create_mall(eng, _spec("t-dz-bad", design={"layout": "Z"}))
    plain = store.create_mall(eng, _spec("t-dz-plain"))                        # 디자인 없이 만든 몰도 기본값
    assert plain["design"]["layout"] == "A"


def test_update_design_before_confirm_keeps_rules_and_logs(eng):
    m = store.create_mall(eng, _spec("t-dz-up", design={"layout": "A", "occasion": "promo"}))
    d = store.update_design(eng, m["mall_id"], {"layout": "B", "headline": "협의로 바꾼 제목"})
    assert d["layout"] == "B" and d["occasion"] == "promo" and d["headline"] == "협의로 바꾼 제목"
    after = store.get_mall(eng, mall_id=m["mall_id"])
    assert [i["id"] for i in after["items"]] == ["A", "B"] and after["delivery_mode"] == "individual"
    ev = [e for e in store.events(eng, m["mall_id"]) if e["kind"] == "design"]
    assert ev and "layout" in ev[0]["detail"]["changed"]
    with pytest.raises(store.MallError):
        store.update_design(eng, m["mall_id"], {"version": "x"})


def test_look_hides_items_and_prices(eng):
    store.create_mall(eng, _spec("t-dz-look", design={"layout": "B"}))
    got = store.look(eng, "t-dz-look")
    assert got["design"]["layout"] == "B" and "items" not in got and got["client"] == "샘플공사"
    assert store.look(eng, "nope-nope") is None


def test_routes(eng):
    from fastapi.testclient import TestClient

    from app.main import app

    store.create_mall(eng, _spec("t-dz-route", design={"layout": "C", "occasion": "birthday"}))
    c = TestClient(app)
    r = c.get("/corp/api/t-dz-route/look")
    assert r.status_code == 200 and r.json()["design"]["layout"] == "C"
    assert c.get("/corp/api/NOPE!/look").status_code == 404
    assert c.get("/corp/t-dz-route/hero.jpg").status_code in (200, 404)   # 표지 그림이 있는 환경에서만 200
    assert c.post("/admin/api/corpmall/design-preview", json={"design": {}}).status_code in (401, 403)
