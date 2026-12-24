"""셀러 도매 조건 · 입찰 이용 동의 · 견적 요청과 답변 (B2B 2단계, 2026-12-24)."""

from __future__ import annotations

import os
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.setdefault("CORPMALL_KEY", Fernet.generate_key().decode())

from app.admin.b2b import seller_index  # noqa: E402
from app.services.corpmall import store as corp  # noqa: E402
from app.services.seller import store as sel  # noqa: E402
from app.services.seller import wholesale as w  # noqa: E402

H = {"X-Access-Token": "test-token"}
IP = "1.1.1.1"
OP = "operator"
PORK = {"item": "냉장 삼겹살", "spec": "구이용 10mm", "origin": "국내산", "storage": "냉장", "unit": "kg", "pack": "",
        "tiers": [{"from": "10", "price": "18,000"}, {"from": "50", "price": "17,000"}], "tax": "exempt",
        "areas": ["서울", "경기"], "area_note": "", "days": ["금", "화"], "lead_days": "2", "daily_max": "300kg",
        "note": ""}  # fmt: skip


@pytest.fixture
def eng():
    corp.reset_limits()
    e = w.engine()
    with e.begin() as c:
        for t in (w.t_quote, w.t_request, w.t_consent, w.t_offer, sel.t_event, sel.t_key, sel.t_seller):
            c.execute(t.delete())
    return e


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def _seller(eng, name="가상미트", *, offer=True, agree=True):
    s = sel.create_seller(eng, name=name, kind="direct", contact={"name": "김담당", "email": "a@b.kr"}, by=OP)
    k = sel.issue_key(eng, s["seller_id"], by=OP)["code"]
    if offer:
        w.save_offer(eng, k, IP, PORK)
    if agree:
        w.set_consent(eng, k, IP, True, w.CONSENT_VERSION)
    return s["seller_id"], k


def _ask(**kw):
    due = (w._today() + timedelta(days=5)).isoformat()
    base = {"item": "냉장 삼겹살", "spec": "", "qty": "40", "unit": "kg", "storage": "냉장", "region": "서울 중구", "due": "1월 20일",
            "note": "", "reply_by": due}  # fmt: skip
    return base | kw


def _quote(**kw):
    base = {"unit_price": "17500", "unit": "kg", "pack": "", "min_qty": "10", "ship_fee": "5000", "origin": "국내산",
            "processing": "구이용 10mm", "storage": "냉장", "tax": "exempt", "lead_days": "2", "by_weight": False,
            "valid_until": (w._today() + timedelta(days=14)).isoformat(), "note": ""}  # fmt: skip
    return base | kw


def _send(eng, *ids, bid="", **kw):
    return w.send_requests(eng, list(ids), _ask(**kw), bid_id=bid, buyer="우리회사", by=OP)


def _find(eng, q="삼겹살", near=None):
    return [x["seller_id"] for x in w.for_bids(eng, seller_index.query_words(q), near)]


# ── 도매 조건 ──
def test_offer_is_saved_checked_and_isolated(eng):
    _, a = _seller(eng, "가")
    _, b = _seller(eng, "나", offer=False)
    o = w.board(eng, a, IP)["offers"][0]
    assert o["tiers"] == [{"from": "10", "price": 18000}, {"from": "50", "price": 17000}]
    assert o["days"] == ["화", "금"] and o["tax_hint"].startswith("면세 후보") and not o["stale"]
    assert w.board(eng, b, IP)["offers"] == []
    for act in (lambda: w.save_offer(eng, b, IP, PORK, o["offer_id"]), lambda: w.touch_offer(eng, b, IP, o["offer_id"], "delete")):  # fmt: skip
        with pytest.raises(sel.SellerError, match="없는 도매 조건"):
            act()


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"tiers": []}, "최소 주문량과 단가"),
        ({"tiers": [{"from": "50", "price": "1000"}, {"from": "10", "price": "900"}]}, "적은 수량부터"),
        ({"tiers": [{"from": "10", "price": "1000"}, {"from": "50", "price": "9000"}]}, "단가가 더 높아요"),
        ({"tiers": [{"from": "NaN", "price": "1000"}]}, "숫자|0보다"),
        ({"unit": "박스"}, "한 박스에 든 양"),
        ({"areas": []}, "배송할 수 있는 지역"),
        ({"areas": ["화성"]}, "배송 지역"),
        ({"tax": ""}, "과세·면세"),
        ({"origin": ""}, "원산지"),
        ({"seller_id": "S1"}, "받지 않는 칸"),
    ],
)
def test_offer_rejects_bad_values(change, error):
    with pytest.raises(sel.SellerError, match=error):
        w.check_offer(PORK | change)


def test_areas_match_the_seller_finder():
    assert w.AREAS[1:] == tuple(seller_index.SIDO)


@pytest.mark.parametrize(
    ("text", "hint"),
    [("한우 등심", "면세 후보"), ("돼지 불고기용", "면세 후보"), ("양념 돼지갈비", "과세 후보"), ("염지 닭다리", "확인 필요"), ("소불고기 한우", "확인 필요"),
     ("김치", "확인 필요")],
)  # fmt: skip
def test_tax_hint_only_speaks_about_meat(text, hint):
    assert w.tax_hint(text).startswith(hint)


# ── 동의 ──
def test_only_consented_sellers_are_found_and_asked(eng, monkeypatch):
    sid, k = _seller(eng, agree=False)
    assert _find(eng) == []
    with pytest.raises(sel.SellerError, match="동의하지 않은"):
        _send(eng, sid)
    with pytest.raises(sel.SellerError, match="안내문이 바뀌었어요"):
        w.set_consent(eng, k, IP, True, "2020-01-01")
    w.set_consent(eng, k, IP, True, w.CONSENT_VERSION)
    assert _find(eng) == [sid] and _find(eng, "김치") == [] and _find(eng, "") == []
    w.set_consent(eng, k, IP, False, "")
    assert _find(eng) == []
    w.set_consent(eng, k, IP, True, w.CONSENT_VERSION)
    with eng.connect() as c:
        assert [r.on for r in c.execute(w.t_consent.select().order_by(w.t_consent.c.id))] == [True, False, True]
    monkeypatch.setattr(w, "CONSENT_VERSION", "2027-01-01")  # 안내문이 바뀌면 다시 동의해야 한다
    assert _find(eng) == [] and w.board(eng, k, IP)["consent"]["changed"]
    w.set_consent(eng, k, IP, False, "")
    assert not w.board(eng, k, IP)["consent"]["changed"]


def test_suspended_seller_and_turned_off_offer_disappear(eng):
    sid, k = _seller(eng)
    oid = w.board(eng, k, IP)["offers"][0]["offer_id"]
    w.touch_offer(eng, k, IP, oid, "off")
    assert _find(eng) == []
    w.touch_offer(eng, k, IP, oid, "on")
    assert _find(eng) == [sid]
    sel.set_status(eng, sid, "active", by=OP, reason="확인")
    sel.set_status(eng, sid, "suspended", by=OP, reason="점검")
    assert _find(eng) == []


def test_delivery_area_is_shown_not_guessed(eng):
    _seller(eng)
    pick = lambda near: w.for_bids(eng, [["삼겹살"]], near)[0]["offers"][0]["delivers"]  # noqa: E731
    assert (pick("서울"), pick("부산"), pick(None)) == (True, False, None)


# ── 요청과 견적 ──
def test_request_and_quote_flow_with_versions(eng):
    sid, k = _seller(eng)
    assert _send(eng, sid) == {"sent": 1, "already": 0}
    assert _send(eng, sid) == {"sent": 0, "already": 1}  # 두 번 눌러도 하나
    with pytest.raises(sel.SellerError, match="조건을 고쳐"):
        _send(eng, sid, qty="60")
    b = w.board(eng, k, IP)
    r = b["requests"][0]
    assert r["state"] == "waiting" and b["todo"]["answer"] == 1 and r["buyer"] == "우리회사"
    assert r["prefill"]["fields"]["unit_price"] == 18000  # 40kg 은 10kg 구간

    w.submit_quote(eng, k, IP, r["request_id"], 1, _quote())
    w.submit_quote(eng, k, IP, r["request_id"], 1, _quote())
    q = w.requests(eng)[0]["quotes"]
    assert len(q) == 1 and q[0]["state"] == "submitted"
    assert q[0]["total"]["total"] == 40 * 17500 + 5000 and not q[0]["total"]["below_min"]

    assert w.revise_request(eng, r["request_id"], _ask(reply_by=w._today().isoformat()), by=OP) == 1  # 기한만 바꿈
    assert w.requests(eng)[0]["state"] == "answered"
    assert w.revise_request(eng, r["request_id"], _ask(qty="60"), by=OP) == 2
    b = w.board(eng, k, IP)
    assert b["requests"][0]["state"] == "recheck" and b["todo"]["recheck"] == 1
    assert b["requests"][0]["quotes"][0]["total"]["goods"] == 40 * 17500  # 낼 때의 수량으로 계산한 값
    with pytest.raises(sel.SellerError, match="그사이 요청 조건"):
        w.submit_quote(eng, k, IP, r["request_id"], 1, _quote())
    with pytest.raises(sel.SellerError, match="재확인 필요"):
        w.hand_over(eng, q[0]["quote_id"], by=OP)

    w.submit_quote(eng, k, IP, r["request_id"], 2, _quote(unit_price="17000"))
    assert [x["state"] for x in w.requests(eng)[0]["quotes"]] == ["submitted", "replaced"]  # 덮어쓰지 않음
    w.withdraw_quote(eng, k, IP, w.requests(eng)[0]["quotes"][0]["quote_id"])
    assert [x["state"] for x in w.requests(eng)[0]["quotes"]] == ["withdrawn", "replaced"]
    assert w.requests(eng)[0]["state"] == "waiting"

    w.close_request(eng, r["request_id"], by=OP)
    with pytest.raises(sel.SellerError, match="마감한"):
        w.submit_quote(eng, k, IP, r["request_id"], 2, _quote())


def test_expired_quote_needs_a_new_answer(eng, monkeypatch):
    sid, k = _seller(eng)
    _send(eng, sid)
    rid = w.board(eng, k, IP)["requests"][0]["request_id"]
    w.submit_quote(eng, k, IP, rid, 1, _quote(valid_until=(w._today() + timedelta(days=2)).isoformat()))
    assert w.board(eng, k, IP)["todo"]["ending"] == 1
    later = w._today() + timedelta(days=3)
    monkeypatch.setattr(w, "_today", lambda: later)
    r = w.requests(eng)[0]
    assert r["quotes"][0]["state"] == "expired" and r["state"] == "waiting"
    with pytest.raises(sel.SellerError, match="만료"):
        w.hand_over(eng, r["quotes"][0]["quote_id"], by=OP)


def test_decline_and_revive_when_terms_change(eng):
    sid, k = _seller(eng)
    _send(eng, sid)
    rid = w.board(eng, k, IP)["requests"][0]["request_id"]
    w.decline(eng, k, IP, rid, 1, "물량 부족")
    r = w.requests(eng)[0]
    assert (r["state"], r["decline_note"]) == ("declined", "물량 부족")
    w.revise_request(eng, rid, _ask(qty="20"), by=OP)
    assert w.requests(eng)[0]["state"] == "waiting"


def test_sellers_cannot_see_or_touch_each_other(eng):
    a_id, a = _seller(eng, "가")
    b_id, b = _seller(eng, "나")
    _send(eng, a_id, b_id, bid="G2B-1")
    ra = w.board(eng, a, IP)["requests"]
    assert len(ra) == 1 and "seller_id" not in ra[0] and "bid_id" not in ra[0]  # 몇 곳에 보냈는지, 어느 공고인지 모름
    w.submit_quote(eng, a, IP, ra[0]["request_id"], 1, _quote())
    qid = w.board(eng, a, IP)["requests"][0]["quotes"][0]["quote_id"]
    assert w.board(eng, b, IP)["requests"][0]["quotes"] == []
    for act in (lambda: w.submit_quote(eng, b, IP, ra[0]["request_id"], 1, _quote()),
                lambda: w.decline(eng, b, IP, ra[0]["request_id"], 1, ""), lambda: w.withdraw_quote(eng, b, IP, qid)):  # fmt: skip
        with pytest.raises(sel.SellerError, match="없는"):
            act()


def test_withdrawn_consent_blocks_changed_request(eng):
    sid, k = _seller(eng)
    _send(eng, sid)
    rid = w.requests(eng)[0]["request_id"]
    w.set_consent(eng, k, IP, False, "")
    with pytest.raises(sel.SellerError, match="동의를 거뒀어요"):
        w.revise_request(eng, rid, _ask(qty="99"), by=OP)


@pytest.mark.parametrize("by", ["ai:agent", "system:job", ""])
def test_only_operator_sends(eng, by):
    sid, _ = _seller(eng)
    with pytest.raises(sel.SellerError):
        w.send_requests(eng, [sid], _ask(), bid_id="", buyer="x", by=by)


def test_budget_has_no_place_in_request():
    with pytest.raises(sel.SellerError, match="받지 않는 칸"):
        w.check_request(_ask(budget="총 500만원"))


def test_total_rules():
    t = _ask(qty="2.5")
    q = w.check_quote(_quote(unit_price="9999", tax="taxable_excl", ship_fee="0", by_weight=True, min_qty="5"))
    got = w.quote_total(t, q)
    assert (got["goods"], got["vat"], got["total"]) == (24998, 2500, 27498)
    assert got["below_min"] and "실제 무게" in got["label"]
    assert w.quote_total(t | {"unit": "박스"}, q) is None


# ── API ──
def test_http_flow_and_candidate(eng, client):
    from app.admin.b2b import evidence

    sid, k = _seller(eng)
    post = lambda path, **kw: client.post("/seller/api/wholesale" + path, json={"key": k, **kw})  # noqa: E731
    for path in ("/admin/api/b2b-joined-sellers", "/admin/api/b2b-quote-requests"):
        assert client.get(path).status_code == 401
    assert client.post("/admin/api/b2b-quote-requests", json={"seller_ids": [sid], "terms": _ask()}).status_code == 401
    assert client.post("/seller/api/wholesale", json={"key": "x" * 24}).status_code == 400
    assert post("", seller_id=sid).status_code == 422  # 셀러 번호는 받지 않는다

    got = client.get("/admin/api/b2b-joined-sellers", params={"q": "삼겹살", "near": "서울 중구"}, headers=H).json()
    assert got["items"][0]["name"] == "가상미트" and got["items"][0]["offers"][0]["delivers"] is True
    body = {"seller_ids": [sid], "bid_id": "G2B-1", "terms": _ask()}
    assert client.post("/admin/api/b2b-quote-requests", json=body, headers=H).json()["sent"] == 1
    r = post("").json()["wholesale"]["requests"][0]
    fields = _quote(tax="taxable_excl", unit_price="10000")
    j = post("/quote", request_id=r["request_id"], version=1, fields=fields).json()
    qid = j["wholesale"]["requests"][0]["quotes"][0]["quote_id"]
    assert client.get("/admin/api/b2b-quote-requests?bid=OTHER", headers=H).json()["items"] == []

    url, cid = f"/admin/api/b2b-quotes/{qid}/candidate", "sellerquote-" + r["request_id"]
    assert client.post(url, headers=H).json() == {"ok": True}
    c = next(x for x in evidence.all_candidates() if x.candidate_id == cid)
    assert c.unit_price_quote == 11000 and c.price_kind == "supplier_quote" and c.shipping_cost is None
    post("/withdraw", quote_id=qid)
    q = client.get("/admin/api/b2b-quote-requests", headers=H).json()["items"][0]["quotes"][0]
    assert q["state"] == "withdrawn" and q["handed"]  # 거둔 뒤에도 후보에 남아 있음을 운영자에게 알림
    assert client.delete(url, headers=H).json() == {"ok": True}
    assert all(x.candidate_id != cid for x in evidence.all_candidates())


def test_unknown_tax_cannot_become_candidate(eng):
    sid, k = _seller(eng)
    _send(eng, sid)
    rid = w.requests(eng)[0]["request_id"]
    w.submit_quote(eng, k, IP, rid, 1, _quote(tax="unknown"))
    with pytest.raises(sel.SellerError, match="아직 모름"):
        w.hand_over(eng, w.requests(eng)[0]["quotes"][0]["quote_id"], by=OP)


def test_dashboard_counts_open_requests(eng, client):
    from app.services.seller import scm

    scm.engine()  # 상품·주문 표 만들기
    sid, k = _seller(eng)
    _send(eng, sid)
    d = client.post("/seller/api/dashboard", json={"key": k, "period": "week"}).json()["dashboard"]
    assert d["wholesale"]["answer"] == 1
