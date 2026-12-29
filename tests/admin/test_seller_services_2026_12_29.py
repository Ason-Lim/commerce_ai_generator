"""가게마다 서비스 켜고 끄기 (2026-12-29) — 끈 서비스는 서버가 모두 거절하고, 다른 가게 자료는 보이지 않는다."""

from __future__ import annotations

import json
import os
import re
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.setdefault("CORPMALL_KEY", Fernet.generate_key().decode())

from app.api import instagram_routes, seller_routes  # noqa: E402
from app.services.corpmall import store as corp  # noqa: E402
from app.services.instagram import publish, studio  # noqa: E402
from app.services.seller import services as sv  # noqa: E402
from app.services.seller import shop_public, wholesale, wholesale_ai  # noqa: E402
from app.services.seller import store as sel  # noqa: E402

H = {"X-Access-Token": "test-token"}
IP, OP = "9.9.9.9", "operator"
PATHS = sorted(sv.RULES)
FILES = {"/seller/api/tracking", "/seller/api/instagram/photo", "/seller/api/instagram/video"}


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTAGRAM_DIR", str(tmp_path))
    corp.reset_limits()
    e = sv.engine()
    shop_public.engine()
    wholesale_ai.engine()
    with e.begin() as c:
        for t in (sv.t_service, sel.t_view, wholesale.t_quote, wholesale.t_request, wholesale.t_consent, wholesale.t_offer,
                  sel.t_event, sel.t_key, sel.t_seller):  # fmt: skip
            c.execute(t.delete())
    return e


@pytest.fixture
def web():
    from app.main import app

    return TestClient(app)


def _shop(eng, name="햇살과수원", active=True):
    sid = sel.create_seller(eng, name=name, kind="direct", contact={"name": "김담당", "email": "a@b.kr"}, by=OP)["seller_id"]
    if active:
        sel.set_status(eng, sid, "active", by=OP, reason="시험")
    return sid, sel.issue_key(eng, sid, by=OP)["code"]


def _call(web, path, key, **data):
    if path in FILES:
        return web.post(path, data={"key": key}, files={"file": ("a.jpg", b"x", "image/jpeg")})
    if path.startswith("/seller/api/instagram"):
        data = {"action": "post"}
    return web.post(path, json={"key": key} | data)


# ── 목록에 빠진 주소가 없다 ──
def test_every_seller_api_is_listed():
    have = {r.path for m in (seller_routes, instagram_routes) for r in m.router.routes if r.path.startswith("/seller/api/")}
    assert have == set(PATHS)
    for r in seller_routes.router.routes:
        assert isinstance(r, seller_routes.SellerRoute)


@pytest.mark.parametrize("service", list(sv.SERVICES))
def test_off_service_is_refused_everywhere(eng, web, service):
    sid, key = _shop(eng)
    sv.set_state(eng, sid, service, "off", by=OP)
    paths = [p for p in PATHS if sv.RULES[p][0] == service]
    assert paths
    for p in paths:
        r = _call(web, p, key, on=False)
        assert r.status_code == 400 and "쓰지 않는 가게" in r.json()["error"], p


def test_paused_service_can_only_be_seen(eng, web):
    sid, key = _shop(eng)
    for s in sv.SERVICES:
        sv.set_state(eng, sid, s, "paused", by=OP)
    for p in PATHS:
        service, kind = sv.RULES[p]
        r = _call(web, p, key, on=True, channel="naver")
        stopped = r.status_code == 400 and "멈춰 있어" in r.json().get("error", "")
        assert stopped == (service is not None and kind not in ("read", "file", "stop")), p
    assert web.post("/seller/api/products", json={"key": key}).json()["ok"]
    assert web.post("/seller/api/wholesale", json={"key": key}).json()["ok"]
    assert web.post("/seller/api/instagram/act", json={"key": key, "action": "state"}).json()["ok"]
    assert web.post("/seller/api/channel", json={"key": key}).json()["ok"]
    assert web.post("/seller/api/wholesale/consent", json={"key": key, "on": False}).json()["ok"]  # 동의는 언제든 거둔다
    assert web.post("/seller/api/biz/consent", json={"key": key, "on": False}).json()["ok"]


def test_shops_from_before_keep_everything(eng, web):
    sid, key = _shop(eng)
    me = web.post("/seller/api/me", json={"key": key}).json()["seller"]
    assert [x["state"] for x in me["services"]] == ["on"] * 3 and me["view_only"] is False
    sid2, _ = _shop(eng, "새 가게", active=False)
    assert set(sv.states(eng, sel._row(eng, sid2)).values()) == {"trial"}


def test_only_operator_switches_and_it_is_logged(eng):
    sid, _ = _shop(eng)
    for by in ("seller", "ai:x", "system:join", ""):
        with pytest.raises(sel.SellerError):
            sv.set_state(eng, sid, sv.SHOP, "off", by=by)
    for bad in (("shop", "x"), ("x", "on")):
        with pytest.raises(sel.SellerError):
            sv.set_state(eng, sid, *bad, by=OP)
    sv.set_state(eng, sid, sv.SHOP, "off", by=OP)
    sv.set_state(eng, sid, sv.SHOP, "off", by=OP)  # 같은 값은 기록하지 않는다
    got = [e for e in sel.events(eng, sid) if e["kind"] == "service"]
    assert [(e["by"], e["detail"]) for e in got] == [(OP, {"service": "shop", "from": "on", "to": "off"})]
    assert got[0]["at"]


def test_wrong_code_counts_once(eng, web, monkeypatch):
    n = []
    monkeypatch.setattr(corp, "_fail", lambda *a: n.append(a))
    assert web.post("/seller/api/products", json={"key": "nope"}).status_code == 400
    assert len(n) == 1


# ── 뒤에서 저절로 도는 일 ──
def test_mini_shop_closes_when_not_in_use(eng, monkeypatch):
    monkeypatch.setattr(shop_public, "mode", lambda: "test")
    sid, _ = _shop(eng)
    ids = lambda: [s["seller_id"] for s in shop_public.public_sellers(eng)]  # noqa: E731
    assert ids() == [sid]
    for state in ("paused", "off", "trial"):
        sv.set_state(eng, sid, sv.SHOP, state, by=OP)
        assert ids() == [] and not next(x for x in shop_public.biz_list(eng) if x["seller_id"] == sid)["public"]
        with pytest.raises(shop_public.NotPublic):
            shop_public.page_for(eng, sid)
    sv.set_state(eng, sid, sv.SHOP, "on", by=OP)
    assert ids() == [sid]


def _request(eng, sid):
    due = (wholesale._today() + timedelta(days=5)).isoformat()
    raw = {"item": "냉장 삼겹살", "spec": "", "qty": "40", "unit": "kg", "storage": "냉장", "region": "서울 중구", "due": "1월 20일",
           "note": "", "reply_by": due}  # fmt: skip
    return wholesale.send_requests(eng, [sid], raw, bid_id="b1", buyer="우리회사", by=OP)


@pytest.mark.parametrize("state", ["paused", "off"])
def test_no_new_quote_request_and_no_ai_quote(eng, monkeypatch, state):
    sid, key = _shop(eng)
    wholesale.set_consent(eng, key, IP, True, wholesale.CONSENT_VERSION)
    _request(eng, sid)
    rid = wholesale.requests(eng)[0]["request_id"]
    sv.set_state(eng, sid, sv.WHOLESALE, state, by=OP)
    monkeypatch.setattr(wholesale_ai, "mode", lambda: "on")

    def never(*a):
        raise AssertionError("멈춘 가게의 요청을 AI 에 묻지 않는다")

    assert wholesale_ai.answer_request(eng, rid, never) == "skip"
    assert sid not in wholesale._agreed_sellers(eng)
    with pytest.raises(sel.SellerError, match="도매 서비스를 쓰지 않는"):
        _request(eng, sid)
    sv.set_state(eng, sid, sv.WHOLESALE, "on", by=OP)
    assert sid in wholesale._agreed_sellers(eng)


def test_scheduled_posts_wait_while_stopped(eng):
    sid, _ = _shop(eng)
    owner = studio.seller_owner(sid)
    assert publish._in_use(owner) and publish._in_use(studio.STARTER)
    for state in ("paused", "off"):
        sv.set_state(eng, sid, sv.INSTAGRAM, state, by=OP)
        assert not publish._in_use(owner) and publish._due(owner) is None
    sv.set_state(eng, sid, sv.INSTAGRAM, "trial", by=OP)
    assert publish._in_use(owner)
    sel.set_status(eng, sid, "suspended", by=OP, reason="시험")
    assert not publish._in_use(owner)  # 정지한 가게도 올리지 않는다
    assert not publish._in_use("s_none")


# ── 첫 화면 숫자 ──
def test_dashboard_leaves_out_unused_services(eng, web):
    sid, key = _shop(eng)
    d = web.post("/seller/api/dashboard", json={"key": key}).json()["dashboard"]
    assert d["wholesale"]["answer"] == 0 and d["instagram"] == {"ready": [], "failed": 0, "waiting": 0, "made": 0}
    sv.set_state(eng, sid, sv.WHOLESALE, "off", by=OP)
    sv.set_state(eng, sid, sv.INSTAGRAM, "off", by=OP)
    d = web.post("/seller/api/dashboard", json={"key": key}).json()["dashboard"]
    assert d["wholesale"] is None and d["instagram"] is None


# ── 운영자의 고객 화면 보기 ──
def test_view_link_reads_only_and_only_that_shop(eng, web):
    sid, key = _shop(eng, "가 가게")
    _shop(eng, "나 가게")
    link = web.post(f"/admin/api/customers/{sid}/view", headers=H, json={}).json()["link"]
    code = re.search(r"#k=(\S+)", link)[1]
    me = web.post("/seller/api/me", json={"key": code}).json()["seller"]
    assert me["name"] == "가 가게" and me["view_only"] is True
    for p in PATHS:
        kind = sv.RULES[p][1]
        r = _call(web, p, code, on=False, channel="naver")
        if kind == "read":
            assert "보기 전용" not in r.text, p
        else:
            assert r.status_code == 400 and "보기 전용" in r.json()["error"], p
    with pytest.raises(sel.SellerError, match="보기 전용"):  # 문지기를 거치지 않은 길도 막힌다
        sel.update_contact(eng, code, IP, {"name": "나", "email": "x@y.kr"})
    assert web.post("/seller/api/me", json={"key": key}).json()["ok"]  # 가게의 코드는 그대로
    assert [e["by"] for e in sel.events(eng, sid) if e["kind"] == "viewed"] == [OP]
    assert not any(e["kind"] == "key_first_used" and e["by"] != "seller" for e in sel.events(eng, sid))
    with eng.begin() as c:
        c.execute(sel.t_view.update().values(expires_at=sel.now() - timedelta(minutes=1)))
    assert web.post("/seller/api/me", json={"key": code}).status_code == 400


def test_view_stops_with_the_shop(eng, web):
    sid, _ = _shop(eng)
    code = sel.open_view(eng, sid, by=OP)["link"].split("=")[1]
    sel.set_status(eng, sid, "suspended", by=OP, reason="시험")
    assert web.post("/seller/api/me", json={"key": code}).status_code == 400
    with pytest.raises(sel.SellerError):
        sel.open_view(eng, sid, by=OP)
    with pytest.raises(sel.SellerError):
        sel.open_view(eng, sid, by="seller")


# ── 운영자 화면 ──
def test_operator_page_and_api(eng, web):
    sid, _ = _shop(eng)
    assert web.get("/admin/api/customers").status_code in (401, 403)
    assert web.post(f"/admin/api/customers/{sid}/service", json={"service": "shop", "state": "off"}).status_code in (401, 403)
    page = web.get("/admin/customers", headers=H).text
    assert "이용 고객" in page and "입점·상품 검수" in page
    j = web.get("/admin/api/customers", headers=H).json()
    row = next(x for x in j["customers"] if x["seller_id"] == sid)
    assert set(row) == {"seller_id", "name", "status", "status_label", "services", "todo"}  # 연락처는 없다
    got = web.post(f"/admin/api/customers/{sid}/service", headers=H, json={"service": "wholesale", "state": "off"}).json()
    assert got["services"] == {"shop": "on", "wholesale": "off", "instagram": "on"}
    assert web.post(f"/admin/api/customers/{sid}/service", headers=H, json={"service": "x", "state": "off"}).status_code == 422
    more = web.get(f"/admin/api/customers/{sid}", headers=H).json()
    assert more["plan"] is None and more["events"][0]["kind"] == "service"
    assert "a@b.kr" not in json.dumps([j, more])
    assert web.get("/admin/api/customers/none", headers=H).status_code == 404


def test_every_box_belongs_to_a_menu(web):
    page = web.get("/seller").text
    boxes = re.findall(r'<section class="box" aria-labelledby="([\w-]+)"([^>]*)>', page)
    assert len(boxes) == 20 and all("data-v=" in rest for _, rest in boxes)
    menu = web.get("/seller/menu.js")
    assert menu.headers["content-type"].startswith("text/javascript") and "noindex" in menu.headers["x-robots-tag"]
    for h in re.findall(r'h: "/seller#([\w-]+)"', menu.text):
        assert f'id="{h}"' in page
