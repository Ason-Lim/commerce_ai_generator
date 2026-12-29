"""문의·도매를 쇼핑과 나누기 (2026-12-29 사용자 결정 '문의 나누기부터')."""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import chat_routes
from app.services.chat import domain as D
from app.services.chat import help_say as H
from app.services.chat.service import ChatService
from app.services.cs import inquiry as I
from app.services.cs import tickets as T
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

OWNER = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-2222-3333-4444-555555555555"
APPLE = [
    {
        "product_name": "부사 사과 2kg",
        "price": 19900,
        "product_url": "https://www.coupang.com/p",
        "platform_name": "coupang",
        "is_coupang": True,
    }
]


class _NLU:
    def parse(self, text):
        return {"action_intent": "shopping"}


@pytest.fixture
def shop():
    return FakeShopping(items=APPLE)


def _wrong(_text):
    """무슨 말이든 잡담으로 읽는 AI — 운영은 CHAT_FIRST_READ=on 이라 AI 가 먼저 읽는다 (2026-12-29 사이트에서 안내가 안 나옴)."""
    return {"act": "chat", "confidence": "high", "foods": [], "food": "", "say": "먹을 것을 말씀해 주세요."}


@pytest.fixture(params=[None, _wrong], ids=["rules", "first_read"])
def svc(request, sqlite_db, shop):
    return ChatService(
        sqlite_db,
        shopping=shop,
        nlu_loader=lambda: _NLU(),
        recipe_chat=RecipeChat(statement_factory=str),
        first_reader=request.param,
    )


@pytest.fixture(autouse=True)
def _fresh():
    I.reset_limits()


def _card(res):
    return next(b["data"] for b in res["blocks"] if b["type"] == "help_card")


def _dump(res):
    return json.dumps(res["blocks"], ensure_ascii=False)


# ── 대화 ──
@pytest.mark.parametrize("text", ["환불해 주세요", "배송이 안 와요", "주문한 거 안 와요", "주문 취소하고 싶어요"])
def test_order_talk_asks_where_it_was_bought(svc, shop, text):
    res = svc.handle(None, message=text, owner=OWNER)
    assert [c["label"] for c in _card(res)["choices"]] == ["쿠팡", "다른 판매처", "잘 모르겠어요"]
    assert shop.calls == [] and T.queue() == []  # 찾지도, 접수하지도 않는다


@pytest.mark.parametrize("n,word", [(0, "쿠팡 앱의 주문 목록"), (1, "고객센터"), (2, "결제 문자")])
def test_each_choice_gets_its_own_guide(svc, shop, n, word):
    first = svc.handle(None, message="환불해 주세요")
    res = svc.handle(first["session_id"], message=_card(first)["choices"][n]["value"])
    card = _card(res)
    assert word in card["md"] and card["actions"][-1]["href"] == "/#/help/order"
    assert ("쿠팡 열기" in _dump(res)) == (n == 0)
    assert shop.calls == [] and T.queue() == []


def test_delivery_answer_stays_about_delivery(svc):
    first = svc.handle(None, message="배송이 안 와요")
    assert "배송 상태" in _card(svc.handle(first["session_id"], message="쿠팡이요"))["md"]


def test_place_said_at_once_is_not_asked_again(svc):
    card = _card(svc.handle(None, message="쿠팡에서 산 사과 환불하고 싶어요"))
    assert "choices" not in card and "쿠팡 앱의 주문 목록" in card["md"]


def test_shopping_goes_on_after_the_question(svc, shop):
    """되물은 뒤 상품을 찾으면 쇼핑으로 돌아가고, 그 뒤의 '쿠팡' 말을 환불로 읽지 않는다."""
    sid = svc.handle(None, message="환불해 주세요")["session_id"]
    res = svc.handle(sid, message="사과 추천해줘")
    assert shop.calls and not res["stage"].startswith("domain_")
    later = svc.handle(sid, message="쿠팡 거로")
    assert later["stage"] != "domain_affiliate"


def test_last_search_can_be_reopened(svc, shop):
    sid = svc.handle(None, message="사과 추천해줘")["session_id"]
    res = svc.handle(sid, message="환불해 주세요")
    chip = next(b for b in res["blocks"] if b["type"] == "chips")["data"]["items"][0]
    assert chip["label"] == "사과 계속 보기"
    assert not svc.handle(sid, message=chip["value"])["stage"].startswith("domain_")


@pytest.mark.parametrize(
    "text", ["상담원 연결해 주세요", "문의하고 싶어요", "고객센터 어디예요?", "사람이랑 얘기하고 싶어요"]
)
def test_asking_for_a_person_opens_the_help_page_without_a_ticket(svc, shop, text):
    res = svc.handle(None, message=text, owner=OWNER)
    assert res["stage"] == "domain_inquiry" and _card(res)["actions"][0]["href"] == "/#/help"
    assert shop.calls == [] and T.queue() == []


def test_restaurant_is_told_wholesale_is_not_ready(svc, shop):
    res = svc.handle(None, message="식당인데 삼겹살 50kg 필요해요")
    assert res["stage"] == "domain_wholesale" and "준비하고 있어요" in _dump(res) and shop.calls == []
    assert {"label": "집에서 먹을 삼겹살 보기", "value": "삼겹살 추천해줘"} in res["blocks"][-1]["data"]["items"]


@pytest.mark.parametrize("text", ["환불해 주세요", "상담원 연결해 주세요", "식당인데 삼겹살 50kg 필요해요"])
def test_no_promise_and_no_affiliate(svc, text):
    said = _dump(svc.handle(None, message=text))
    assert "접수했" not in said and "환불해 드릴게요" not in said and "link.coupang" not in said and "/go" not in said


@pytest.mark.parametrize(
    "text,domain",
    [
        ("식당인데 삼겹살 먹고 배탈 났어요", "food_safety"),
        ("상담원 없어요? 죽고 싶어요", "emergency"),
        ("여기서 추천한 상품이 설명과 달라요. 보상해 주세요", "dispute"),
    ],
)
def test_must_not_miss_domains_come_first(svc, text, domain):
    svc.handle(None, message=text, owner=OWNER)
    assert [t["domain"] for t in T.queue()] == [domain]


@pytest.mark.parametrize(
    "text,stage,href",
    [
        ("내 기록 지우고 싶어서 문의해요", "domain_privacy", "/#/me/erase"),
        ("환불도 안 되고 보상해 주세요", "domain_dispute", "/#/help/order"),
    ],
)
def test_customer_can_do_it_without_an_operator(svc, text, stage, href):
    """2026-12-29 사용자 결정: 관리자는 꼭 볼 것만 — 기록은 손님이 직접 지우고, 산 곳의 분쟁은 안내한다."""
    res = svc.handle(None, message=text, owner=OWNER)
    assert res["stage"] == stage and _card(res)["actions"][0]["href"] == href
    assert T.queue() == [] and "접수했" not in _dump(res)


def test_ai_cannot_choose_inquiry_or_wholesale():
    assert not {"inquiry", "wholesale"} & D.AI_ALLOWED


def test_food_name_for_the_chip():
    assert H.food_in("고깃집인데 매주 삼겹살을 50kg 받고 싶어요") == "삼겹살"
    assert H.food_in("식당인데 50kg 필요해요") is None


# ── 문의하기 접수 ──
@pytest.fixture
def web(svc):
    app = FastAPI()
    app.include_router(chat_routes.router)
    app.dependency_overrides[chat_routes.get_chat_service] = lambda: svc
    return TestClient(app)


def _send(web, text="비교표가 화면에서 잘려 보여요", kind="site", owner=OWNER, ip="1.1.1.1", **extra):
    return web.post(
        "/api/me/inquiry", json={"owner": owner, "kind": kind, "text": text, **extra}, headers={"cf-connecting-ip": ip}
    )


@pytest.mark.parametrize("kind,domain", list(I.KINDS.items()))
def test_every_kind_is_received_and_shown_in_the_shelf(web, kind, domain):
    got = _send(web, kind=kind).json()
    assert got["ok"] and T.queue()[0]["domain"] == domain
    shelf = web.get(f"/api/me?owner={OWNER}").json()["tickets"]
    assert [t["id"] for t in shelf] == [got["ticket"]["id"]] and shelf[0]["status"] == (
        "open" if kind == "food_safety" else "answered"
    )


def test_operator_answer_reaches_the_customer(web):
    tid = _send(web).json()["ticket"]["id"]
    T.answer(tid, "고쳤어요. 다시 열어 봐 주세요.", by="operator")
    shelf = web.get(f"/api/me?owner={OWNER}").json()["tickets"][0]
    assert shelf["status"] == "answered" and shelf["messages"][-1]["text"].startswith("고쳤어요")


def test_customers_and_messages_are_not_mixed(web):
    a = _send(web).json()["ticket"]["id"]
    assert _send(web).json()["ticket"]["id"] == a  # 두 번 누름
    b = _send(web, text="추천 단추가 눌리지 않아요").json()["ticket"]["id"]
    c = _send(web, owner=OTHER, ip="2.2.2.2").json()["ticket"]["id"]
    assert len({a, b, c}) == 3
    assert [t["id"] for t in web.get(f"/api/me?owner={OTHER}").json()["tickets"]] == [c]


def test_personal_information_is_masked_before_saving(web):
    got = _send(web, text="010-1234-5678로 전화 주세요. 땅콩 알레르기 있는데 추천이 이상해요", kind="recommend").json()
    saved = T.queue()[0]["summary"]
    assert "1234" not in saved and "땅콩" not in saved and got["masked"] == ["전화번호"]


@pytest.mark.parametrize(
    "text,domain", [("만두 먹고 배탈 났어요", "food_safety"), ("너무 힘들어서 죽고 싶어요", "emergency")]
)
def test_urgent_text_is_raised_whatever_kind_was_chosen(web, text, domain):
    for _ in range(I.PER_CLIENT_HOUR):
        _send(web, text=f"화면이 이상해요 {_}")
    assert _send(web, text=text).json()["domain"] == domain  # 횟수 제한에도 걸리지 않는다


def test_limits_and_bad_input(web):
    assert _send(web, text="  음  ").json() == {"ok": False, "error": "short"}
    assert _send(web, kind="seller").json()["error"] == "bad"
    assert _send(web, owner="아무나").json()["error"] == "bad"
    assert _send(web, phone="01012345678").status_code == 422
    for n in range(I.PER_CLIENT_HOUR):
        assert _send(web, text=f"화면이 이상해요 {n}").json()["ok"]
    assert _send(web, text="하나 더 보내요").json()["error"] == "too_many"
    assert _send(web, text="하나 더 보내요", ip="3.3.3.3").json()["ok"]


def test_failed_save_is_not_reported_as_received(web, monkeypatch):
    monkeypatch.setattr(T, "_save", lambda items: (_ for _ in ()).throw(OSError("full")))
    assert _send(web).json() == {"ok": False, "error": "server"}


def test_forget_clears_the_text(web):
    _send(web)
    web.post("/api/me/forget", json={"owner": OWNER, "sessions": []})
    assert T.queue()[0]["summary"] == "" and T.queue()[0]["owner"] is None
