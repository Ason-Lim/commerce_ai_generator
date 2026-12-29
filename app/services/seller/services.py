"""가게마다 쓰는 서비스 켜고 끄기 (2026-12-29 사용자 결정 '화면 나누기부터').

서비스는 셋: 미니숍 · 도매 판매 · 인스타그램. 상태는 넷:
  trial 체험(만들고 저장하기, 미니숍은 손님에게 안 보임) · on 이용 중 · paused 멈춤(보기·내려받기만) · off 안 씀(메뉴도 없고 서버도 거절)

* 바꾸는 것은 운영자만(store._operator). 누가 언제 바꿨는지 seller_event 에 남는다. 끄거나 멈춰도 자료는 지우지 않는다.
* 적어 둔 것이 없으면 '이용 중'으로 본다 — 이 기능 전부터 있던 가게에서 갑자기 사라지는 것이 없게.
* 입점 승인 전(invited) 가게의 '이용 중'은 '체험'으로 보인다.
* 셀러 API 는 모두 RULES 에 적혀 있어야 한다. 빠진 주소는 거절한다(막는 것을 잊은 주소가 열려 있지 않게).
"""

from __future__ import annotations

from sqlalchemy import Column, DateTime, MetaData, String, Table, and_, select

from app.services.corpmall import store as corp
from app.services.seller import store

SHOP, WHOLESALE, INSTAGRAM = "shop", "wholesale", "instagram"
SERVICES = {SHOP: "미니숍", WHOLESALE: "도매 판매", INSTAGRAM: "인스타그램"}
STATES = {"trial": "체험", "on": "이용 중", "paused": "멈춤", "off": "안 씀"}
USABLE = ("trial", "on")

meta = MetaData()
t_service = Table(
    "seller_service",
    meta,
    Column("seller_id", String(12), primary_key=True),
    Column("service", String(12), primary_key=True),
    Column("state", String(8), nullable=False),
    Column("by", String(48)),
    Column("at", DateTime(timezone=True)),
)


class Locked(store.SellerError):
    """쓰지 않거나 멈춘 서비스, 보기 전용 화면에서 고치려 할 때."""


def engine(url: str | None = None):
    eng = store.engine(url)
    corp.ensure(eng, meta)
    return eng


# ── 상태 읽기 ───────────────────────────────────────────────────────────
def _seen(status: str, state: str) -> str:
    return "trial" if state == "on" and status == "invited" else state


def states_of(eng, sellers) -> dict[str, dict[str, str]]:
    """셀러 행(seller_id·status) 여럿 → {seller_id: {service: state}}"""
    corp.ensure(eng, meta)
    sellers = list(sellers)
    out = {s["seller_id"]: dict.fromkeys(SERVICES, _seen(s["status"], "on")) for s in sellers}
    status = {s["seller_id"]: s["status"] for s in sellers}
    q = select(t_service)
    if len(out) == 1:
        q = q.where(t_service.c.seller_id == next(iter(out)))
    with eng.connect() as c:
        for r in c.execute(q).mappings():
            if r["seller_id"] in out and r["service"] in SERVICES:
                out[r["seller_id"]][r["service"]] = _seen(status[r["seller_id"]], r["state"])
    return out


def states(eng, seller) -> dict[str, str]:
    return states_of(eng, [seller])[seller["seller_id"]]


def public_view(eng, seller) -> list[dict]:
    got = states(eng, seller)
    return [{"id": k, "label": v, "state": got[k], "state_label": STATES[got[k]]} for k, v in SERVICES.items()]


def usable(eng, seller_id: str, service: str) -> bool:
    """저절로 도는 일(견적 자동 답변·예약 올리기)이 이 가게에 지금 일해도 되는가. 정지·종료한 가게도 막는다."""
    r = store._row(eng, seller_id)
    return r is not None and r["status"] in store.ENTER_OK and states(eng, r)[service] in USABLE


# ── 운영자 ──────────────────────────────────────────────────────────────
def set_state(eng, seller_id: str, service: str, state: str, *, by: str) -> dict[str, str]:
    by = store._operator(by)
    if service not in SERVICES or state not in STATES:
        raise store.SellerError("서비스와 상태를 다시 골라 주세요")
    r = store._row(eng, seller_id)
    if r is None:
        raise store.SellerError("없는 셀러예요")
    if r["status"] == "ended":
        raise store.SellerError("계약이 끝난 셀러예요")
    corp.ensure(eng, meta)
    here = and_(t_service.c.seller_id == seller_id, t_service.c.service == service)
    with eng.begin() as c:
        old = c.execute(select(t_service.c.state).where(here)).scalar() or "on"
        if old != state:
            vals = {"state": state, "by": by, "at": store.now()}
            if c.execute(t_service.update().where(here).values(**vals)).rowcount == 0:
                c.execute(t_service.insert().values(seller_id=seller_id, service=service, **vals))
            store._event(c, seller_id, "service", by, {"service": service, "from": old, "to": state})
    return states(eng, r)


# ── 셀러 API 문지기 ─────────────────────────────────────────────────────
# read: 보기(멈춰도 됨) · file: 내려받기(멈춰도 됨, 운영자의 보기 전용 화면에서는 안 됨 — 받는 분 정보가 들어 있음)
# stop: 거두기(멈춰도 됨) · write: 나머지
_P = "/seller/api/"
RULES: dict[str, tuple[str | None, str]] = {_P + k: (None, v) for k, v in {
    "me": "read", "contact": "write", "billing": "read", "ask": "write", "asks": "read", "help": "write", "dashboard": "read",
}.items()} | {_P + k: (SHOP, v) for k, v in {
    "products": "read", "products/save": "write", "products/csv": "write", "products/withdraw": "write", "products/listing": "write",
    "stock": "write", "suppliers": "read", "suppliers/save": "write", "supply": "write", "health": "read", "confirm": "write",
    "orders": "read", "orders/csv": "write", "po": "write", "po/file": "file", "tracking": "write",
    "channel": "channel", "convert": "write", "sync": "write",
    "detail": "read", "detail/view": "read", "detail/save": "write", "detail/generate": "write", "detail/sections": "write",
    "detail/submit": "write", "detail/ocr": "write", "shop/view": "read",
    "biz": "read", "biz/save": "write", "biz/consent": "consent",
    "naver": "read", "naver/key": "write", "naver/key/delete": "stop", "naver/look": "write", "naver/sync": "write",
    "design": "read", "design/look": "read", "design/template": "write", "design/save": "write", "design/reset": "write",
    "design/ai": "write", "design/image": "write", "design/logo": "write",
}.items()} | {_P + k: (WHOLESALE, v) for k, v in {
    "wholesale": "read", "wholesale/read": "write", "wholesale/save": "write", "wholesale/offer": "write", "wholesale/consent": "consent",
    "wholesale/quote": "write", "wholesale/withdraw": "stop", "wholesale/decline": "write",
}.items()} | {_P + k: (INSTAGRAM, v) for k, v in {
    "instagram/act": "act", "instagram/file": "read", "instagram/photo": "write", "instagram/video": "write",
}.items()}  # fmt: skip


def _kind(kind: str, data: dict) -> str:
    """보낸 내용에 따라 보기인지 바꾸기인지 달라지는 주소"""
    if kind == "channel":
        return "write" if data.get("channel") else "read"
    if kind == "consent":
        return "stop" if data.get("on") is False else "write"
    if kind == "act":
        return {"state": "read", "disconnect": "stop", "send-cancel": "stop"}.get(str(data.get("action")), "write")
    return kind


def check(eng, path: str, data: dict, client: str) -> dict:
    """이 가게가 이 주소를 지금 쓸 수 있는가. 안 되면 SellerError. 되면 셀러 행."""
    if path not in RULES:
        raise Locked("쓸 수 없는 주소예요")
    service, kind = RULES[path]
    kind = _kind(kind, data)
    with store.viewing(kind == "read"):
        r = store.resolve(eng, data.get("key") if isinstance(data.get("key"), str) else "", client)
    if service is None:
        return r
    state = states(eng, r)[service]
    if state == "off":
        raise Locked(f"{SERVICES[service]} 서비스를 쓰지 않는 가게예요. 쓰고 싶으시면 운영팀에 문의해 주세요")
    if state == "paused" and kind == "write":
        raise Locked(f"{SERVICES[service]} 서비스가 멈춰 있어 지금은 보기와 내려받기만 돼요. 운영팀에 문의해 주세요")
    return r


def may_view(path: str, data: dict) -> bool:
    return path in RULES and _kind(RULES[path][1], data) == "read"
