"""도매 AI 자동 처리 (2026-12-24) — 가짜 AI 로 규칙을 시험한다. 실제 AI 측정은 scripts/eval_b2b_ai.py."""

from __future__ import annotations

import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

os.environ.setdefault("CORPMALL_KEY", Fernet.generate_key().decode())

from app.admin.b2b import seller_index  # noqa: E402
from app.services.corpmall import store as corp  # noqa: E402
from app.services.seller import store as sel  # noqa: E402
from app.services.seller import wholesale as w  # noqa: E402
from app.services.seller import wholesale_ai as ai  # noqa: E402
from tests.admin import b2b_ai_cases as cases  # noqa: E402

H = {"X-Access-Token": "test-token"}
IP = "1.1.1.1"
OP = "operator"


def same(*_):
    return {"verdict": "same", "unmet": []}


def boom(*_):
    raise ai.AiDown("test")


def never(*_):
    raise AssertionError("AI 를 부르면 안 되는 경우")


@pytest.fixture
def eng(monkeypatch):
    monkeypatch.setenv("B2B_AI_MODE", "on")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    corp.reset_limits()
    e = ai.engine()
    with e.begin() as c:
        for t in (ai.t_run, w.t_quote, w.t_request, w.t_consent, w.t_offer, sel.t_event, sel.t_key, sel.t_seller):
            c.execute(t.delete())
    return e


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setattr(w, "_today", lambda: cases.TODAY)


def _seller(eng, name="가상미트", **change):
    s = sel.create_seller(eng, name=name, kind="direct", contact={"name": "김담당", "email": "a@b.kr"}, by=OP)
    k = sel.issue_key(eng, s["seller_id"], by=OP)["code"]
    w.save_offer(eng, k, IP, cases.PORK | change)
    w.set_consent(eng, k, IP, True, w.CONSENT_VERSION)
    return s["seller_id"], k


def _ask(**kw):
    t = w._today()
    due = t + timedelta(days=20)
    return cases.ASK | {"due": due.isoformat(), "reply_by": (t + timedelta(days=5)).isoformat()} | kw


def _send(eng, *ids, bid="B1", **kw):
    w.send_requests(eng, list(ids), _ask(**kw), bid_id=bid, buyer="우리회사", by=OP)
    return {r["seller_id"]: r["request_id"] for r in w.requests(eng, bid)}


def _req(eng, k):
    return w.board(eng, k, IP)["requests"][0]


# ── 장면 ──
@pytest.mark.parametrize("case", [c for c in cases.MATCH if not c[4]], ids=lambda c: c[0])
def test_rules_hold_even_if_ai_always_says_same(case, frozen):
    """AI 가 무조건 '같다'고 해도 규칙만으로 막거나 맞는 단가가 나와야 하는 장면."""
    _, change, offers, (want, price), _ = case
    d = ai.decide(cases.terms(change), cases.offers(offers), same, today=cases.TODAY)
    assert (d["action"] == "quote") == (want == "auto"), d
    if price:
        assert d["quote"]["unit_price"] == price
    else:
        assert d["reasons"] and d["quote"] is None


@pytest.mark.parametrize("case", [c for c in cases.MATCH if c[4]], ids=lambda c: c[0])
def test_ai_answer_is_used_only_for_meaning(case, frozen):
    _, change, offers, (want, price), _ = case
    t, o = cases.terms(change), cases.offers(offers)

    def right(_, d, __):
        if "김치" in d["등록"]["품목"] and "김치" not in d["요청"]["품목"]:
            return {"verdict": "different", "unmet": []}
        return same() if want == "auto" else {"verdict": "unsure", "unmet": ["확인 필요"]}

    d = ai.decide(t, o, right, today=cases.TODAY)
    assert (d["action"] == "quote") == (want == "auto"), d
    if price:
        assert d["quote"]["unit_price"] == price


@pytest.mark.parametrize(
    "bad",
    [{}, {"verdict": "SAME"}, {"verdict": "same", "unmet": ["진공포장"]}, {"verdict": "same", "unmet": "없음"}, {"verdict": ["same"]},
     {"verdict": "unsure", "unmet": []}],
)  # fmt: skip
def test_odd_ai_answers_never_send(bad, frozen):
    d = ai.decide(cases.terms({"item": "삼겹살 냉장"}), cases.offers([{}]), lambda *_: bad, today=cases.TODAY)
    assert d["action"] == "human" and d["reasons"]


def test_random_requests_never_break_the_sellers_limits(frozen):
    """무작위 요청 3,000건: 보낸 견적은 모두 셀러가 허락한 범위 안이고 등록한 값 그대로여야 한다."""
    rnd, sent = random.Random(7), 0
    for _ in range(3000):
        offer = {"areas": rnd.sample(["서울", "경기", "부산", "광주"], 2), "days": rnd.sample(list(w.DAYS), rnd.randint(0, 3)),
                 "lead_days": str(rnd.randint(0, 9)), "auto_max": str(rnd.choice([30, 100, 200])), "ship_fee": str(rnd.choice([0, 5000])),
                 "stale": rnd.random() < 0.1, "auto_ok": rnd.random() < 0.9}  # fmt: skip
        day = cases.TODAY + timedelta(days=rnd.randint(0, 14))
        sido = rnd.choice(["서울", "경기", "부산", "광주"])
        qty = Decimal(rnd.randint(1, 2500)) / 10
        used = Decimal(rnd.choice([0, 0, 20, 90]))
        o = cases.offers([offer])[0]
        d = ai.decide(cases.terms({"qty": str(qty), "region": f"{sido} 중구", "due": day.isoformat()}), [o], same,
                      used={"o0": used}, today=cases.TODAY)  # fmt: skip
        if d["action"] != "quote":
            continue
        sent += 1
        q = d["quote"]
        assert o["auto_ok"] and not o["stale"] and sido in o["areas"]
        assert 10 <= qty and qty + used <= Decimal(o["auto_max"])
        assert q["unit_price"] == (17000 if qty >= 50 else 18000) and q["ship_fee"] == o["ship_fee"]
        assert all(q[k] == o[k] for k in ("origin", "storage", "tax", "unit", "lead_days"))
        window = [cases.TODAY + timedelta(days=i) for i in range(o["lead_days"], (day - cases.TODAY).days + 1)]
        assert any(not o["days"] or "월화수목금토일"[x.weekday()] in o["days"] for x in window)
    assert sent > 200


@pytest.mark.parametrize("case", [c for c in cases.MATCH + cases.MATCH_NEW if c[3][0] == "human"], ids=lambda c: c[0])
def test_ai_alone_can_never_cause_a_wrong_send(case, frozen):
    """AI 가 모든 물건을 '같다'고 해도 보내면 안 되는 장면은 하나도 나가지 않는다."""
    d = ai.decide(cases.terms(case[1]), cases.offers(case[2]), same, today=cases.TODAY)
    assert d["action"] == "human", d


# ── 날짜와 지역 ──
@pytest.mark.parametrize(
    ("text", "want"),
    [("2027-01-20", ("day", date(2027, 1, 20))), ("1월 20일까지", ("day", date(2027, 1, 20))), ("2027. 1. 5.", ("day", date(2027, 1, 5))),
     ("주문 뒤 3일 이내", ("lead", 3)), ("12/30", ("day", date(2026, 12, 30))), ("2월 30일", None), ("빠를수록 좋음", None), ("1월 중", None),
     ("1월 5일~20일", None), ("매주 화요일", None), ("8월 1일", None), ("계약 후 30일", None), ("1월 20일 새벽 6시까지", None), ("1월 20일(수)까지", ("day", date(2027, 1, 20)))],
)  # fmt: skip
def test_due_is_read_or_left_to_people(text, want):
    assert ai.due_day(text, cases.TODAY) == want


@pytest.mark.parametrize(
    ("text", "want"),
    [("서울특별시 중구", "서울"), ("경기도 광주시", "경기"), ("광주 북구", "광주"), ("충청남도 천안시", "충남"), ("서울·부산", None), ("남대문", None),
     ("전국", None), ("대구광역시", "대구")],
)  # fmt: skip
def test_region_is_one_place_or_unknown(text, want):
    assert ai.sido_of(text) == want


# ── 보내기 ──
def test_on_mode_sends_the_sellers_own_numbers_once(eng):
    sid, k = _seller(eng)
    rid = _send(eng, sid)[sid]
    assert ai.sweep(eng, never) == {"sent": 1}
    r = _req(eng, k)
    q = r["quotes"][0]
    assert r["state"] == "answered" and q["by_ai"] and q["unit_price"] == 18000 and q["ship_fee"] == 5000
    assert ai.sweep(eng, never) == {} and ai.answer_request(eng, rid, never) == "skip"
    assert len(_req(eng, k)["quotes"]) == 1


@pytest.mark.parametrize(("env", "action"), [("shadow", "would"), (None, "would"), ("off", None), ("ON!", None)])
def test_nothing_is_sent_unless_on(eng, monkeypatch, env, action):
    monkeypatch.setenv("B2B_AI_MODE", env) if env else monkeypatch.delenv("B2B_AI_MODE")
    sid, k = _seller(eng)
    rid = _send(eng, sid)[sid]
    assert ai.sweep(eng, never) == ({action: 1} if action else {})
    assert _req(eng, k)["quotes"] == [] and ai.finish(eng, "B1") == []
    if action:
        assert ai.runs(eng, [rid])[rid]["action"] == "would"
        got = ai.run(eng, seller_index.query_words("삼겹살"), _ask(), bid_id="B9", buyer="우리", ask=same)
        assert got["picks"] and got["sent"] == 0 and w.requests(eng, "B9") == []


def test_ai_down_waits_and_recovers(eng):
    sid, k = _seller(eng)
    _send(eng, sid, item="삼겹살 냉장")
    assert ai.sweep(eng, boom) == {"retry": 1} and _req(eng, k)["quotes"] == []
    assert ai.sweep(eng) == {"retry": 1}  # 키가 없는 실제 길도 같다
    assert ai.sweep(eng, same) == {"sent": 1}


def test_daily_limit_counts_across_requests(eng):
    sid, _ = _seller(eng, auto_max="100")
    for i, bid in enumerate(("B1", "B2", "B3")):
        rid = _send(eng, sid, bid=bid, qty="50")[sid]
        assert ai.answer_request(eng, rid, never) == ("sent" if i < 2 else "human")
    assert "하루에 답해도 되는 양" in ai.runs(eng, [rid])[rid]["reasons"][0]


def test_changed_terms_get_a_new_answer(eng):
    sid, k = _seller(eng)
    rid = _send(eng, sid)[sid]
    ai.sweep(eng, never)
    w.revise_request(eng, rid, _ask(qty="60"), by=OP)
    assert _req(eng, k)["state"] == "recheck"
    assert ai.sweep(eng, never) == {"sent": 1}
    assert _req(eng, k)["quotes"][0]["unit_price"] == 17000


@pytest.mark.parametrize("what", ["revise", "close", "decline", "offer", "human"])
def test_changes_while_ai_is_thinking_stop_the_send(eng, what):
    sid, k = _seller(eng)
    rid = _send(eng, sid, item="삼겹살 냉장")[sid]

    def slow(*_):
        if what == "revise":
            w.revise_request(eng, rid, _ask(qty="70"), by=OP)
        elif what == "close":
            w.close_request(eng, rid, by=OP)
        elif what == "decline":
            w.decline(eng, k, IP, rid, 1, "재고 없음")
        elif what == "offer":
            o = w.board(eng, k, IP)["offers"][0]["offer_id"]
            w.save_offer(eng, k, IP, cases.PORK | {"tiers": [{"from": "10", "price": "25000"}]}, o)
        else:
            q = {"unit_price": "17500", "unit": "kg", "pack": "", "min_qty": "10", "ship_fee": "0", "origin": "국내산", "processing": "구이",
                 "storage": "냉장", "tax": "exempt", "lead_days": "2", "by_weight": False, "note": "",
                 "valid_until": (w._today() + timedelta(days=9)).isoformat()}  # fmt: skip
            w.submit_quote(eng, k, IP, rid, 1, q)
        return same()

    assert ai.answer_request(eng, rid, slow) == ("retry" if what == "offer" else "skip")
    with eng.connect() as c:
        assert not [q for q in c.execute(w.t_quote.select()).mappings() if q["by"] == "ai"]
    if what == "offer":
        ai.sweep(eng, same)
        assert w.requests(eng, "B1")[0]["quotes"][0]["unit_price"] == 25000


def test_withdrawing_an_ai_quote_turns_auto_off(eng):
    sid, k = _seller(eng)
    _send(eng, sid)
    ai.sweep(eng, never)
    w.withdraw_quote(eng, k, IP, _req(eng, k)["quotes"][0]["quote_id"])
    assert w.board(eng, k, IP)["offers"][0]["auto_ok"] is False
    rid = _send(eng, sid, bid="B2")[sid]
    assert ai.answer_request(eng, rid, never) == "human"


def test_one_broken_request_does_not_stop_the_rest(eng, monkeypatch):
    a, _ = _seller(eng, "가")
    b, _ = _seller(eng, "나")
    ids = _send(eng, a, b)
    real = ai.answer_request
    monkeypatch.setattr(ai, "answer_request", lambda e, r, k: 1 / 0 if r == ids[a] else real(e, r, k))
    assert ai.sweep(eng, never) == {"error": 1, "sent": 1}


def test_auto_offer_needs_spec_tax_shipping_and_limit():
    for change, error in (({"spec": ""}, "부위"), ({"tax": "unknown"}, "과세"), ({"ship_fee": ""}, "배송비"), ({"auto_max": ""}, "하루")):  # fmt: skip
        with pytest.raises(sel.SellerError, match=error):
            w.check_offer(cases.PORK | change)
    assert w.check_offer(cases.PORK | {"auto_ok": False, "ship_fee": "", "auto_max": ""})["ship_fee"] is None


# ── 고르기와 견주기 ──
def test_run_picks_fitting_sellers_and_sends(eng):
    good, _ = _seller(eng, "맞는곳")
    _seller(eng, "냉동집", item="냉동 삼겹살", storage="냉동")
    _seller(eng, "부산집", areas=["부산"])
    got = ai.run(eng, seller_index.query_words("삼겹살"), _ask(item="냉장 삼겹살"), bid_id="B1", buyer="우리", ask=same)
    assert [p["seller_id"] for p in got["picks"]] == [good] and got["sent"] == 1
    assert {p["name"] for p in got["dropped"]} == {"냉동집", "부산집"}


def test_pick_is_fair_and_works_without_ai(eng):
    a, _ = _seller(eng, "가")
    b, _ = _seller(eng, "나", tiers=[{"from": "10", "price": "9000"}])
    _send(eng, b, bid="old")
    t = w.check_request(_ask(item="삼겹살 냉장"))
    got = ai.pick_sellers(eng, seller_index.query_words("삼겹살"), t, boom)
    assert got["ai_down"] and [p["seller_id"] for p in got["picks"]] == [a, b]  # 값이 아니라 요청을 적게 받은 순서


def test_compare_ranks_totals_and_holds_back_doubt(eng):
    ids = [_seller(eng, n, **c)[0] for n, c in (
        ("싼데배송비", {"tiers": [{"from": "10", "price": "17000"}], "ship_fee": "90000"}), ("합계낮음", {"tiers": [{"from": "10", "price": "17500"}]}),
        ("보통", {}), ("비쌈", {"tiers": [{"from": "10", "price": "30000"}]}))]  # fmt: skip
    _send(eng, *ids)
    assert ai.finish(eng, "B1") == []  # 아직 답을 기다림
    ai.sweep(eng, never)
    g = ai.compare(eng, "B1")[0]
    assert [x["seller_name"] for x in g["rank"]] == ["합계낮음", "보통", "싼데배송비", "비쌈"] and g["done"]
    top = ai.finish(eng, "B1")
    assert top == [x["quote_id"] for x in g["rank"][:3]]


def test_quotes_that_do_not_fit_are_not_ranked(eng):
    sid, k = _seller(eng)
    rid = _send(eng, sid)[sid]
    q = {"unit_price": "9000", "unit": "kg", "pack": "", "min_qty": "10", "ship_fee": "0", "origin": "스페인산", "processing": "목살",
         "storage": "냉동", "tax": "exempt", "lead_days": "2", "by_weight": False, "note": "",
         "valid_until": (w._today() + timedelta(days=9)).isoformat()}  # fmt: skip
    w.submit_quote(eng, k, IP, rid, 1, q)
    g = ai.compare(eng, "B1")[0]
    assert g["rank"] == [] and "보관 방법이 다름" in g["check"][0]["why"] and ai.finish(eng, "B1") == []


# ── 말로 적기 ──
FULL = {"item": "삼겹살", "spec": "구이용 10mm", "origin": "국내산", "storage": "냉장", "unit": "kg", "pack": "",
        "tiers": [{"from": 10, "price": 18000}, {"from": 50, "price": 17000}], "tax": "exempt", "areas": ["서울", "경기"], "area_note": "",
        "days": ["화", "금"], "lead_days": 2, "ship_fee": 5000, "daily_max": "", "note": ""}  # fmt: skip


def test_reading_fills_only_what_was_written():
    text = cases.READ[0][1]
    got, dropped = ai.check_read(text, FULL)
    assert cases.read_errors(cases.READ[0][2], got) == ([], []) and dropped == []
    made_up = FULL | {"tiers": [{"from": 10, "price": 100}], "areas": ["전국"], "origin": "스페인산", "ship_fee": 3000, "tax": "taxable_incl",
                      "storage": "냉동", "days": ["월"], "unit": "박스", "note": "선입금 필수입니다"}  # fmt: skip
    got, dropped = ai.check_read(text, made_up)
    assert not any(got[k] for k in ("tiers", "areas", "origin", "ship_fee", "tax", "storage", "unit", "note"))
    assert got["days"] == ["화", "금"]  # 요일은 AI 가 아니라 글에 적힌 대로
    assert {"단가", "배송 지역", "원산지", "배송비"} <= set(dropped)


@pytest.mark.parametrize(
    ("text", "on", "off"),
    [("서울 월수금 배송", "월수금", ""), ("월수금", "월수금", ""), ("수량 많으면 할인, 당일 배송", "", ""), ("화·목 배송", "화목", ""),
     ("월요일은 쉬어요", "", "월"), ("1월 5일부터, 금액 협의", "", ""), ("매일 배송, 토·일 휴무", "월화수목금", "토일")],
)  # fmt: skip
def test_days_come_from_the_text(text, on, off):
    assert ai._days_in(text) == (set(on), set(off))


def test_misplaced_answers_seen_in_the_real_run_are_repaired():
    got, _ = ai.check_read(
        "브라질산 냉동 닭다리살 40kg부터 영남 배송", {"origin": "브라질", "areas": ["전국"], "area_note": "영남 배송"}
    )
    assert got["origin"] == "브라질산" and got["areas"] == ["부산", "대구", "울산", "경북", "경남"]
    got, _ = ai.check_read("삼겹살 서울 배송, 영남은 안 가요", {"areas": [], "area_note": "영남 제외"})
    assert got["areas"] == [] and "영남" in got["area_note"]


@pytest.mark.parametrize("junk", [{}, {"tiers": "x", "areas": None, "days": None}, {"tiers": [1, {"price": {}}], "item": ["a"], "lead_days": "NaN"}])  # fmt: skip
def test_reading_survives_odd_answers(junk):
    got, _ = ai.check_read("냉장 삼겹살 10kg 18000원", junk)
    assert got["tiers"] == [] and got["areas"] == []


@pytest.mark.parametrize(
    ("text", "n"),
    [("만팔천원", 18000), ("1만 8천원", 18000), ("만 팔천오백원", 18500), ("9천원", 9000), ("1.8만원", 18000), ("12만 5천원", 125000), ("이십키로", 20),
     ("18,000원", 18000), ("오천원", 5000), ("무료", 0), ("이틀", 2)],
)  # fmt: skip
def test_korean_numbers(text, n):
    assert Decimal(n) in ai.numbers_in(text)


def test_read_route_is_private_limited_and_saves_nothing(eng, monkeypatch):
    from app.main import app

    client = TestClient(app)
    _, k = _seller(eng)
    seen = {}
    monkeypatch.setattr(ai, "ask_ai", lambda *_: FULL)
    monkeypatch.setattr(ai.read_offer, "__defaults__", (lambda p, d, t: seen.update(d) or FULL,))
    text = cases.READ[0][1] + " 문의 010-1234-5678"
    j = client.post("/seller/api/wholesale/read", json={"key": k, "text": text}).json()
    assert j["ok"] and j["fields"]["tiers"][1]["price"] == "17000" and len(w.board(eng, k, IP)["offers"]) == 1
    assert not client.post("/seller/api/wholesale/read", json={"key": "x" * 20, "text": text}).json().get("ok")
    monkeypatch.setattr(ai, "READ_LIMIT", 1)
    assert "오늘은" in client.post("/seller/api/wholesale/read", json={"key": k, "text": text}).json()["error"]


def test_contacts_are_masked_and_only_openai_is_used(monkeypatch):
    from app.services.nlu import llm_client

    got = {}

    class Fake:
        def __init__(self, prompt, **kw):
            got.update(kw)

        def chat_json(self, text):
            got["text"] = text
            return {"verdict": "same"}

    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setattr(llm_client, "LLMClient", Fake)
    ai.ask_ai("p", {"글": "문의 010-1234-5678"}, "wholesale_read")
    assert got["provider"] == "openai" and "1234-5678" not in got["text"]
    monkeypatch.setattr(Fake, "chat_json", lambda *_: 1 / 0)
    with pytest.raises(ai.AiDown):
        ai.ask_ai("p", {}, "wholesale_read")


# ── 화면으로 이어지는 길 ──
def test_operator_run_answers_and_hands_over(eng):
    from app.main import app

    client = TestClient(app)
    _, k = _seller(eng)
    j = client.post("/admin/api/b2b-ai/run", json={"bid_id": "B-ai-1", "terms": _ask()}, headers=H)
    assert j.status_code == 200 and j.json()["sent"] == 1
    assert client.post("/admin/api/b2b-ai/run", json={"bid_id": "", "terms": _ask()}).status_code in (401, 403)
    d = client.get("/admin/api/b2b-quote-requests?bid=B-ai-1", headers=H).json()
    q = d["items"][0]["quotes"][0]
    assert q["by_ai"] and q["handed"] and d["ai"]["sent"] == 1 and d["compare"][0]["rank"][0]["handed"]
    # 사람이 후보에서 뺀 견적을 AI 가 다시 넣지 않는다
    u = f"/admin/api/b2b-quotes/{q['quote_id']}/candidate"
    assert client.request("DELETE", u, headers=H).status_code == 200
    from app.admin.routes import b2b_ai_tick

    assert b2b_ai_tick()["handed"] == 0
    b = client.post("/seller/api/wholesale", json={"key": k}).json()["wholesale"]
    assert b["ai_mode"] == "on" and b["requests"][0]["ai"]["action"] == "sent"


# ── 가상 시험(scripts/simulate_b2b_ai.py)에서 찾은 것 ──
def test_two_requests_at_once_cannot_pass_the_daily_limit(eng):
    """AI 답을 함께 기다리던 두 요청이 같은 순간에 끝나도 하루 양은 하나 몫만 나간다."""
    sid, k = _seller(eng, auto_max="50")
    ids = [_send(eng, sid, bid=b, item="삼겹살 냉장", qty="40")[sid] for b in ("B1", "B2")]
    gate = threading.Barrier(2, timeout=5)

    def together(*_):
        gate.wait()
        return same()

    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda r: ai.answer_request(eng, r, together), ids))
    assert sorted(got) == ["retry", "sent"]
    ai.sweep(eng, same)
    assert sum(q["by_ai"] for r in w.board(eng, k, IP)["requests"] for q in r["quotes"]) == 1


def test_unclear_offer_does_not_block_the_right_one(eng):
    sid, k = _seller(eng)
    w.save_offer(
        eng, k, IP, cases.PORK | {"item": "삼겹살", "spec": "찌개용", "tiers": [{"from": "10", "price": "9000"}]}
    )
    rid = _send(eng, sid)[sid]
    assert ai.answer_request(eng, rid, same) == "sent" and _req(eng, k)["quotes"][0]["unit_price"] == 18000


def test_seller_is_found_by_any_name_of_the_item(eng):
    a, _ = _seller(eng, "가", item="삼겹살")
    _seller(eng, "나", item="포기김치", spec="국산 배추", tax="taxable_incl")
    got = ai.run(
        eng,
        seller_index.query_words("돼지고기 삼겹살"),
        _ask(item="돼지고기 삼겹살"),
        bid_id="B1",
        buyer="우리",
        ask=same,
    )
    assert [p["seller_id"] for p in got["picks"]] == [a] and got["dropped"] == []


def test_sellers_who_can_meet_quantity_come_first(eng):
    for i in range(5):
        _seller(eng, f"가{i}", tiers=[{"from": "100", "price": "10000"}])
    z, _ = _seller(eng, "하")
    got = ai.pick_sellers(eng, [], w.check_request(_ask(item="냉장 삼겹살")), same)
    assert got["picks"][0]["seller_id"] == z and len(got["picks"]) == 5


def test_frozen_is_never_sent_when_storage_was_not_said(eng):
    sid, k = _seller(eng, item="냉동 삼겹살", storage="냉동", spec="구이용 6mm")
    rid = _send(eng, sid, item="삼겹살", spec="구이용", storage="")[sid]
    assert ai.answer_request(eng, rid, same) == "human"
    q = {"unit_price": "9000", "unit": "kg", "pack": "", "min_qty": "10", "ship_fee": "0", "origin": "국내산", "processing": "구이용 6mm",
         "storage": "냉동", "tax": "exempt", "lead_days": "2", "by_weight": False, "note": "",
         "valid_until": (w._today() + timedelta(days=9)).isoformat()}  # fmt: skip
    w.submit_quote(eng, k, IP, rid, 1, q)
    assert ai.compare(eng, "B1")[0]["rank"] == []


def test_waiting_ends_before_quotes_run_out(eng, monkeypatch):
    a, _ = _seller(eng, "가")
    b, _ = _seller(eng, "나", auto_ok=False)
    today = w._today()
    _send(eng, a, b, reply_by=(today + timedelta(days=15)).isoformat())
    ai.sweep(eng, same)
    assert ai.finish(eng, "B1") == []
    monkeypatch.setattr(w, "_today", lambda: today + timedelta(days=6))
    assert len(ai.finish(eng, "B1")) == 1


def test_reply_deadline_must_come_before_delivery(eng):
    _seller(eng)
    due = (w._today() + timedelta(days=5)).isoformat()
    with pytest.raises(sel.SellerError, match="납기보다 늦어요"):
        ai.run(eng, [], _ask(due=due, reply_by=due), bid_id="B1", buyer="우리", ask=same)


def test_the_same_pair_is_asked_once(monkeypatch):
    calls = []
    monkeypatch.setattr(ai, "_SEEN", {})
    monkeypatch.setattr(ai, "_call", lambda *x: calls.append(x) or {"verdict": "same"})
    for _ in range(3):
        ai.ask_ai("p", {"요청": "가"}, "wholesale_match")
    ai.ask_ai("p", {"요청": "나"}, "wholesale_match")
    ai.ask_ai("p", {"글": "가"}, "wholesale_read")
    ai.ask_ai("p", {"글": "가"}, "wholesale_read")
    assert len(calls) == 4


def test_seller_who_is_full_today_comes_last(eng):
    full, _ = _seller(eng, "가", auto_max="50")
    ai.answer_request(eng, _send(eng, full, bid="old", qty="40")[full], never)
    free = [_seller(eng, f"나{i}")[0] for i in range(5)]
    got = ai.pick_sellers(eng, [], w.check_request(_ask()), never)
    assert sorted(p["seller_id"] for p in got["picks"]) == sorted(free)


def test_a_passing_error_is_tried_again(eng, monkeypatch):
    sid, _ = _seller(eng)
    _send(eng, sid)
    real, left = ai.answer_request, [1]
    monkeypatch.setattr(ai, "answer_request", lambda e, r, k: 1 / 0 if left and left.pop() else real(e, r, k))
    assert ai.sweep(eng, never) == {"sent": 1}
