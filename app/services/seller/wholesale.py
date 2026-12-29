"""셀러 도매 조건 · 입찰 이용 동의 · 견적 요청과 답변 (B2B 2단계, 2026-12-24) — 설명 docs/claude/b2b_seller_wholesale_2026-12-24.md.

* **도매 조건.** 품목·규격·원산지·보관·단가 구간·배송 지역과 요일. 가격은 셀러가 정한 값만, 확인한 날과 함께 보여 준다.
* **입찰 이용 동의는 따로.** 입점하려고 낸 자료를 우리 입찰에 쓰려면 셀러가 셀러 센터에서 따로 동의해야 한다.
  동의가 없거나, 거뒀거나, 안내문이 바뀌면 운영자의 판매자 찾기에 나오지 않고 새 요청도 보낼 수 없다. 켜고 끈 기록은 지우지 않는다.
* **요청과 견적.** 우리가 사는 쪽이다. 요청 조건을 고치면 판 번호가 오르고, 옛 판에 낸 견적은 '재확인 필요'가 된다.
  새 견적은 이전 견적을 덮어쓰지 않는다. 같은 내용을 두 번 눌러도 견적은 하나다. 견적은 발주가 아니다.
* **우리 예산은 요청에 넣을 칸이 없다.** 셀러에게는 다른 셀러의 견적이나 요청받은 곳의 수도 알리지 않는다.
* **격리.** 셀러 쪽 함수는 코드로 셀러를 정하고, 남의 조건·요청·견적은 '없는 …'으로 답한다.
* 금액은 규칙으로 계산한다. 과세·면세는 셀러가 고르고 여기서는 힌트만 준다. 셀러가 쓴 글은 자료일 뿐 지시로 읽지 않는다.
* **AI 자동 처리**는 ``wholesale_ai.py``. 셀러가 조건마다 허락한 범위 안에서만 견적을 보내고, 여기의 검사와 기록을 똑같이 거친다.
* 노출 없음: 손님 화면·추천과 연결하지 않는다.
"""

from __future__ import annotations

import re
import secrets
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    and_,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError

from app.services.corpmall import store as corp
from app.services.seller import store
from app.services.seller.products import _int, _txt

STORAGE = ("냉장", "냉동", "실온")
UNITS = ("kg", "박스", "개", "팩", "세트")
DAYS = ("월", "화", "수", "목", "금", "토", "일")
AREAS = ("전국", "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남",
         "전북", "전남", "경북", "경남", "제주")  # fmt: skip
TAX = {
    "exempt": "면세",
    "taxable_incl": "과세 (부가세 포함 단가)",
    "taxable_excl": "과세 (부가세 별도)",
    "unknown": "아직 모름",
}
QUOTE_STATE = {
    "submitted": "제출됨",
    "recheck": "재확인 필요",
    "expired": "만료",
    "withdrawn": "거둠",
    "replaced": "지난 견적",
}
MAX_OFFERS = 300
MAX_TIERS = 5
MAX_SEND = 5  # 한 번에 요청할 수 있는 셀러 수
AI_BY = "ai:wholesale"
VALID_MAX_DAYS = 180
STALE_DAYS = 30  # 확인한 지 이만큼 지나면 다시 확인을 부탁
SOON_DAYS = 3  # 곧 끝나는 견적

CONSENT_VERSION = "2026-12-24"
CONSENT_TEXT = (
    "쓰는 곳: 운영사가 공공기관·기업 입찰에 낼 물건을 살 때, 공급할 업체를 찾고 견적을 요청하는 일",
    "쓰는 자료: 상호와 여기에 등록한 도매 조건 (꺼 둔 조건은 빼요)",
    "보는 사람: 운영팀만. 다른 셀러와 손님에게는 보이지 않아요",
    "요청과 등록 조건이 맞는지는 AI가 견줘요. 연락처를 가린 조건 글을 OpenAI로 보내요. AI가 견적까지 보내는 것은 셀러가 조건마다 허락했을 때만이에요",
    "동의하지 않아도 셀러 센터는 그대로 쓸 수 있고, 언제든 거둘 수 있어요",
    "거두면 새 요청이 오지 않아요. 이미 받은 요청과 보낸 견적은 남고, 견적은 따로 거둘 수 있어요",
)

meta = MetaData()
t_offer = Table(
    "seller_wholesale_offer",
    meta,
    Column("offer_id", String(12), primary_key=True),
    Column("seller_id", String(12), index=True, nullable=False),
    Column("fields", JSON, nullable=False),
    Column("is_on", Boolean, nullable=False, default=True),
    Column("confirmed_at", DateTime(timezone=True), nullable=False),  # 셀러가 마지막으로 '맞다'고 한 때
    Column("created_at", DateTime(timezone=True), nullable=False),
)
t_consent = Table(
    "seller_bid_consent",
    meta,  # 켜고 끈 기록 — 가장 나중 줄이 지금 상태
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("seller_id", String(12), index=True, nullable=False),
    Column("version", String(20), nullable=False),
    Column("on", Boolean, nullable=False),
    Column("at", DateTime(timezone=True), nullable=False),
)
t_request = Table(
    "seller_quote_request",
    meta,
    Column("request_id", String(12), primary_key=True),
    Column("seller_id", String(12), index=True, nullable=False),
    Column("bid_id", String(80), nullable=False, default=""),  # 운영자만 본다
    Column("buyer", String(60), nullable=False),
    Column("version", Integer, nullable=False, default=1),
    Column("terms", JSON, nullable=False),
    Column("status", String(10), nullable=False, default="open"),  # open | closed
    Column("declined_at", DateTime(timezone=True)),
    Column("decline_note", String(200)),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("changed_at", DateTime(timezone=True), nullable=False),
)
t_quote = Table(
    "seller_quote",
    meta,
    Column("quote_id", String(12), primary_key=True),
    Column("request_id", String(12), index=True, nullable=False),
    Column("seller_id", String(12), index=True, nullable=False),
    Column("no", Integer, nullable=False),
    Column("request_version", Integer, nullable=False),
    Column("request_terms", JSON, nullable=False),  # 어떤 조건에 낸 값인지
    Column("fields", JSON, nullable=False),
    Column("submitted_at", DateTime(timezone=True), nullable=False),
    Column("withdrawn_at", DateTime(timezone=True)),
    Column("by", String(10), nullable=False, default="seller"),  # seller | ai
    Column("offer_id", String(12)),  # AI 가 어느 도매 조건으로 답했는지
    Column("handed_at", DateTime(timezone=True)),  # 운영자가 제안서 후보로 넘긴 때
    Column("kept_out", Boolean, nullable=False, default=False),  # 운영자가 후보에서 뺀 견적 — AI 가 다시 넣지 않는다
    UniqueConstraint("request_id", "no"),
)


def engine(url: str | None = None):
    eng = store.engine(url)
    corp.ensure(eng, meta)
    return eng


def _by(by: str | None) -> str:
    """도매 요청은 운영자나, 정해진 규칙을 거치는 도매 AI만 다룬다. 다른 AI·자동 작업은 거부."""
    return AI_BY if by == AI_BY else store._operator(by)


def _id(prefix: str) -> str:
    return prefix + secrets.token_hex(4).upper()


def _today() -> date:
    return store.now().astimezone(store.KST).date()


def _day(v) -> str:
    if v is None:
        return ""
    return (v if v.tzinfo is None else v.astimezone(store.KST)).strftime("%Y-%m-%d")


# ── 칸 검사 ─────────────────────────────────────────────────────────────
def _only(raw: dict, allowed: set[str]) -> None:
    extra = set(raw) - allowed
    if extra:
        raise store.SellerError("받지 않는 칸이 있어요: " + ", ".join(sorted(extra)))


def _need(v, n: int, label: str) -> str:
    t = _txt(v, n)
    if not t:
        raise store.SellerError(f"{label}을(를) 적어 주세요")
    return t


def _pick(v, choices, label: str, *, blank: bool = False) -> str:
    v = str(v or "").strip()
    if not v and blank:
        return ""
    if v not in choices:
        raise store.SellerError(f"{label}을(를) 골라 주세요")
    return v


def _many(v, choices, label: str) -> list[str]:
    got = {str(x) for x in v or []}
    if got - set(choices):
        raise store.SellerError(f"{label}을(를) 다시 골라 주세요")
    return [x for x in choices if x in got]


def _qty(v, label: str) -> str:
    """수량은 소수 한 자리까지 — 글자로 저장해 오차가 없게 한다."""
    try:
        d = Decimal(str(v or "").replace(",", "").strip())
    except InvalidOperation as e:
        raise store.SellerError(f"{label}을(를) 숫자로 적어 주세요") from e
    if not d.is_finite() or not 0 < d <= 1_000_000:
        raise store.SellerError(f"{label}은(는) 0보다 크고 1,000,000 이하로 적어 주세요")
    if d != round(d, 1):
        raise store.SellerError(f"{label}은(는) 소수 한 자리까지 적어 주세요")
    return format(d.normalize(), "f")


def _date(v, label: str, lo: date, hi: date) -> str:
    try:
        d = date.fromisoformat(str(v or "").strip())
    except ValueError as e:
        raise store.SellerError(f"{label}을(를) 골라 주세요") from e
    if not lo <= d <= hi:
        raise store.SellerError(f"{label}은(는) {lo.isoformat()}부터 {hi.isoformat()} 사이로 골라 주세요")
    return d.isoformat()


def _pack(raw: dict) -> str:
    """박스·팩·세트는 안에 든 양을 알아야 kg 단가와 견줄 수 있다."""
    pack = _txt(raw.get("pack"), 40)
    if raw.get("unit") in ("박스", "팩", "세트") and not pack:
        raise store.SellerError(f"한 {raw['unit']}에 든 양을 적어 주세요 (예: 10kg)")
    return pack


def _tiers(raw) -> list[dict]:
    out: list[dict] = []
    for t in raw or []:
        if not str(t.get("from") or "").strip() and not str(t.get("price") or "").strip():
            continue
        out.append({"from": _qty(t.get("from"), "단가 구간의 수량"),
                    "price": _int(t.get("price"), "단가", 10, 100_000_000)})  # fmt: skip
    if not out:
        raise store.SellerError("최소 주문량과 단가를 적어 주세요")
    if len(out) > MAX_TIERS:
        raise store.SellerError(f"단가 구간은 {MAX_TIERS}개까지 적을 수 있어요")
    for a, b in zip(out, out[1:], strict=False):
        if Decimal(b["from"]) <= Decimal(a["from"]):
            raise store.SellerError("단가 구간은 적은 수량부터 차례로 적어 주세요")
        if b["price"] > a["price"]:
            raise store.SellerError("많이 살 때 단가가 더 높아요. 단가 구간을 확인해 주세요")
    return out


OFFER_KEYS = {"item", "spec", "origin", "storage", "unit", "pack", "tiers", "tax", "areas", "area_note", "days",
              "lead_days", "daily_max", "note", "ship_fee", "auto_ok", "auto_max"}  # fmt: skip


def check_offer(raw: dict) -> dict:
    _only(raw, OFFER_KEYS)
    areas = _many(raw.get("areas"), AREAS, "배송 지역")
    if not areas:
        raise store.SellerError("배송할 수 있는 지역을 골라 주세요")
    auto = bool(raw.get("auto_ok"))
    if auto and not _txt(raw.get("spec"), 100):
        raise store.SellerError("AI가 견적을 보내려면 부위·규격·손질을 적어 주세요")
    if auto and raw.get("tax") == "unknown":
        raise store.SellerError("AI가 견적을 보내려면 과세·면세를 정해 주세요")
    return {
        "item": _need(raw.get("item"), 60, "품목"),
        "spec": _txt(raw.get("spec"), 100),
        "origin": _need(raw.get("origin"), 60, "원산지"),
        "storage": _pick(raw.get("storage"), STORAGE, "보관 방법"),
        "unit": _pick(raw.get("unit"), UNITS, "단위"),
        "pack": _pack(raw),
        "tiers": _tiers(raw.get("tiers")),
        "tax": _pick(raw.get("tax"), TAX, "과세·면세"),
        "areas": ["전국"] if "전국" in areas else areas,
        "area_note": _txt(raw.get("area_note"), 100),
        "days": _many(raw.get("days"), DAYS, "배송 요일"),
        "lead_days": _int(raw.get("lead_days"), "주문 뒤 도착까지 걸리는 날", 0, 60),
        "daily_max": _txt(raw.get("daily_max"), 40),
        "note": _txt(raw.get("note"), 200),
        "ship_fee": _int(raw.get("ship_fee"), "배송비", 0, 100_000_000, allow_none=not auto),
        "auto_ok": auto,
        "auto_max": _qty(raw.get("auto_max"), "AI가 하루에 답해도 되는 양") if auto else "",
    }


REQUEST_KEYS = {"item", "spec", "qty", "unit", "storage", "region", "due", "note", "reply_by"}


def check_request(raw: dict) -> dict:
    _only(raw, REQUEST_KEYS)
    today = _today()
    return {
        "item": _need(raw.get("item"), 80, "품목"),
        "spec": _txt(raw.get("spec"), 100),
        "qty": _qty(raw.get("qty"), "수량"),
        "unit": _pick(raw.get("unit"), UNITS, "단위"),
        "storage": _pick(raw.get("storage"), STORAGE, "보관 방법", blank=True),
        "region": _need(raw.get("region"), 80, "납품 지역"),
        "due": _need(raw.get("due"), 60, "납기"),
        "note": _txt(raw.get("note"), 200),
        "reply_by": _date(raw.get("reply_by"), "답변 기한", today, today + timedelta(days=60)),
    }


QUOTE_KEYS = {"unit_price", "unit", "pack", "min_qty", "ship_fee", "origin", "processing", "storage", "tax",
              "lead_days", "valid_until", "by_weight", "note"}  # fmt: skip


def check_quote(raw: dict) -> dict:
    _only(raw, QUOTE_KEYS)
    today = _today()
    return {
        "unit_price": _int(raw.get("unit_price"), "단가", 10, 100_000_000),
        "unit": _pick(raw.get("unit"), UNITS, "단위"),
        "pack": _pack(raw),
        "min_qty": _qty(raw.get("min_qty"), "최소 주문량"),
        "ship_fee": _int(raw.get("ship_fee"), "배송비", 0, 100_000_000),
        "origin": _need(raw.get("origin"), 60, "원산지"),
        "processing": _need(raw.get("processing"), 100, "규격·손질"),
        "storage": _pick(raw.get("storage"), STORAGE, "보관 방법"),
        "tax": _pick(raw.get("tax"), TAX, "과세·면세"),
        "lead_days": _int(raw.get("lead_days"), "주문 뒤 도착까지 걸리는 날", 0, 60),
        "valid_until": _date(raw.get("valid_until"), "견적 유효기간", today, today + timedelta(days=VALID_MAX_DAYS)),
        "by_weight": bool(raw.get("by_weight")),
        "note": _txt(raw.get("note"), 200),
    }


# ── 규칙 계산 ───────────────────────────────────────────────────────────
_MEAT = re.compile(
    r"소고기|쇠고기|한우|돼지|한돈|삼겹|목살|등심|안심|갈비|차돌|양지|사태|앞다리|뒷다리|우삼겹|항정|닭|오리"
)
_COOKED = re.compile(r"양념|햄|소시지|소세지|베이컨|육포|훈제|떡갈비|돈까스|돈가스|주물럭|제육|너겟|탕|국밥|찜")
_UNSURE = re.compile(r"염지|시즈닝|불고기(?!\s*(?:용|감))|밑간")


def tax_hint(text: str) -> str:
    """고기만 후보를 말한다. 나머지는 모두 확인 필요 — 정하는 것은 셀러다."""
    if not _MEAT.search(text) or _UNSURE.search(text):
        return "확인 필요"
    if _COOKED.search(text):
        return "과세 후보 (양념하거나 가공한 고기)"
    return "면세 후보 (양념하지 않은 고기)"


def _won(d: Decimal) -> int:
    return int(d.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def quote_total(terms: dict, q: dict) -> dict | None:
    """요청 수량으로 계산한 합계. 단위가 다르면 계산하지 않는다."""
    if terms["unit"] != q["unit"]:
        return None
    goods = _won(Decimal(terms["qty"]) * q["unit_price"])
    vat = _won(Decimal(goods) / 10) if q["tax"] == "taxable_excl" else 0
    return {"goods": goods, "vat": vat, "ship": q["ship_fee"], "total": goods + vat + q["ship_fee"],
            "label": "예상 합계 (실제 무게로 정산)" if q["by_weight"] else "합계",
            "below_min": Decimal(terms["qty"]) < Decimal(q["min_qty"])}  # fmt: skip


def quote_state(q, version: int, latest: int, today: date) -> str:
    if q["withdrawn_at"] is not None:
        return "withdrawn"
    if q["no"] != latest:
        return "replaced"
    if q["request_version"] != version:
        return "recheck"
    return "expired" if q["fields"]["valid_until"] < today.isoformat() else "submitted"


# ── 읽기 ────────────────────────────────────────────────────────────────
def _offer_view(r) -> dict:
    age = (store.now().date() - date.fromisoformat(_day(r["confirmed_at"]))).days
    f = r["fields"]
    return {"offer_id": r["offer_id"], **f, "tax_label": TAX[f["tax"]], "tax_hint": tax_hint(f"{f['item']} {f['spec']}"),
            "is_on": r["is_on"], "confirmed": _day(r["confirmed_at"]), "stale": age >= STALE_DAYS}  # fmt: skip


def _quote_view(q, version: int, latest: int, *, operator: bool = False) -> dict:
    state = quote_state(q, version, latest, _today())
    d = {"quote_id": q["quote_id"], "no": q["no"], **q["fields"], "tax_label": TAX[q["fields"]["tax"]],
         "state": state, "state_label": QUOTE_STATE[state], "submitted": _day(q["submitted_at"]),
         "total": quote_total(q["request_terms"], q["fields"]), "by_ai": q["by"] == "ai"}  # fmt: skip
    return d | {"handed": q["handed_at"] is not None, "kept_out": q["kept_out"]} if operator else d


def _quotes(c, request_ids: list[str]) -> dict[str, list]:
    out: dict[str, list] = {}
    q = select(t_quote).where(t_quote.c.request_id.in_(request_ids)).order_by(t_quote.c.no.desc())
    for r in c.execute(q).mappings():
        out.setdefault(r["request_id"], []).append(r)
    return out


def _request_view(r, quotes: list, *, operator: bool = False) -> dict:
    latest = quotes[0]["no"] if quotes else 0
    qs = [_quote_view(q, r["version"], latest, operator=operator) for q in quotes]
    live = qs[0]["state"] if qs else ""
    if r["status"] == "closed":
        state = "closed"
    elif live == "submitted":
        state = "answered"
    elif r["declined_at"] is not None:
        state = "declined"
    else:
        state = "recheck" if live == "recheck" else "waiting"
    label = {"closed": "마감", "answered": "견적 보냄", "declined": "이번에는 어려움", "recheck": "조건이 바뀜, 다시 확인",
             "waiting": "답할 요청"}[state]  # fmt: skip
    d = {"request_id": r["request_id"], "version": r["version"], **r["terms"], "buyer": r["buyer"], "state": state,
         "state_label": label, "sent": _day(r["sent_at"]), "changed": _day(r["changed_at"]),
         "late": state in ("waiting", "recheck") and r["terms"]["reply_by"] < _today().isoformat(),
         "decline_note": r["decline_note"] or "", "quotes": qs}  # fmt: skip
    return d | {"seller_id": r["seller_id"], "bid_id": r["bid_id"]} if operator else d


def _consent_row(c, seller_id: str):
    q = select(t_consent).where(t_consent.c.seller_id == seller_id).order_by(t_consent.c.id.desc()).limit(1)
    return c.execute(q).mappings().first()


def _agreed(row) -> bool:
    return bool(row and row["on"] and row["version"] == CONSENT_VERSION)


def _consent_view(row) -> dict:
    return {"on": _agreed(row), "at": _day(row["at"]) if row else "", "version": CONSENT_VERSION,
            "text": list(CONSENT_TEXT), "changed": bool(row and row["on"] and not _agreed(row))}  # fmt: skip


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


def _prefill(r, offers: list[dict], mine: list, by_req: dict[str, list]) -> dict | None:
    """답변 칸을 채울 값: 이 요청의 지난 견적 → 같은 품목의 지난 견적 → 등록한 도매 조건. 유효기간은 늘 새로 고른다."""
    want = _flat(r["terms"]["item"])
    past = list(by_req.get(r["request_id"], []))
    if not past:
        same = [q for x in mine if _flat(x["terms"]["item"]) == want for q in by_req.get(x["request_id"], [])]
        past = sorted(same, key=lambda q: q["submitted_at"], reverse=True)
    if past:
        f = {k: v for k, v in past[0]["fields"].items() if k != "valid_until"}
        return {"from": f"{_day(past[0]['submitted_at'])}에 보낸 견적", "fields": f}
    unit = r["terms"]["unit"]
    hit = [
        o for o in offers if o["is_on"] and o["unit"] == unit and (_flat(o["item"]) in want or want in _flat(o["item"]))
    ]
    if not hit:
        return None
    o = hit[0]
    qty = Decimal(r["terms"]["qty"])
    fit = [t for t in o["tiers"] if Decimal(t["from"]) <= qty] or o["tiers"][:1]
    return {"from": f"등록한 도매 조건 ‘{o['item']}’",
            "fields": {"unit_price": fit[-1]["price"], "unit": unit, "pack": o["pack"], "min_qty": o["tiers"][0]["from"],
                       "origin": o["origin"], "processing": o["spec"], "storage": o["storage"], "tax": o["tax"],
                       "lead_days": o["lead_days"]}}  # fmt: skip


def _mine(eng, seller_id: str) -> dict:
    with eng.connect() as c:
        offers = [_offer_view(r) for r in c.execute(select(t_offer).where(t_offer.c.seller_id == seller_id).order_by(t_offer.c.created_at)).mappings()]  # fmt: skip
        rows = c.execute(select(t_request).where(t_request.c.seller_id == seller_id).order_by(t_request.c.changed_at.desc())).mappings().all()  # fmt: skip
        quotes = _quotes(c, [r["request_id"] for r in rows])
        consent = _consent_view(_consent_row(c, seller_id))
    reqs = []
    for r in rows:
        v = _request_view(r, quotes.get(r["request_id"], []))
        v["tax_hint"] = tax_hint(f"{v['item']} {v['spec']}")
        v["prefill"] = _prefill(r, offers, rows, quotes) if v["state"] != "closed" else None
        reqs.append(v)
    order = ["recheck", "waiting", "answered", "declined", "closed"]
    reqs.sort(key=lambda v: (order.index(v["state"]), v["reply_by"]))
    return {"offers": offers, "requests": reqs, "consent": consent, "todo": _todo(offers, reqs)}


def _todo(offers: list[dict], reqs: list[dict]) -> dict:
    soon = (_today() + timedelta(days=SOON_DAYS)).isoformat()
    return {
        "answer": sum(1 for r in reqs if r["state"] == "waiting"),
        "recheck": sum(1 for r in reqs if r["state"] == "recheck"),
        "ending": sum(1 for r in reqs if r["state"] == "answered" and r["quotes"][0]["valid_until"] <= soon),
        "stale": sum(1 for o in offers if o["is_on"] and o["stale"]),
    }


# ── 셀러 쪽 (코드로만) ──────────────────────────────────────────────────
def board(eng, token: str, client: str) -> dict:
    s = store.resolve(eng, token, client)
    return _mine(eng, s["seller_id"]) | {
        "choices": {"storage": STORAGE, "units": UNITS, "days": DAYS, "areas": AREAS, "tax": TAX},
        "today": _today().isoformat(),
    }


def todo_of(eng, seller_id: str) -> dict:
    return _mine(eng, seller_id)["todo"]


def _own(c, table, key: str, value: str, seller_id: str, label: str):
    q = select(table).where(and_(table.c[key] == value, table.c.seller_id == seller_id))
    r = c.execute(q).mappings().first()
    if r is None:
        raise store.SellerError(f"없는 {label}이에요")
    return r


def save_offer(eng, token: str, client: str, raw: dict, offer_id: str | None = None) -> None:
    s = store.resolve(eng, token, client)
    sid, f, t = s["seller_id"], check_offer(raw), store.now()
    with eng.begin() as c:
        if offer_id:
            _own(c, t_offer, "offer_id", offer_id, sid, "도매 조건")
            c.execute(t_offer.update().where(t_offer.c.offer_id == offer_id).values(fields=f, confirmed_at=t))
        else:
            q = select(func.count()).select_from(t_offer).where(t_offer.c.seller_id == sid)
            if c.execute(q).scalar_one() >= MAX_OFFERS:
                raise store.SellerError(f"도매 조건은 {MAX_OFFERS}개까지 등록할 수 있어요")
            offer_id = _id("W")
            c.execute(t_offer.insert().values(offer_id=offer_id, seller_id=sid, fields=f, is_on=True, confirmed_at=t, created_at=t))  # fmt: skip
        store._event(c, sid, "wholesale_saved", "seller", {"offer_id": offer_id, "tiers": f["tiers"]})


def touch_offer(eng, token: str, client: str, offer_id: str, action: str) -> None:
    """confirm: 조건 그대로 · on/off: 켜고 끄기 · delete: 지우기."""
    s = store.resolve(eng, token, client)
    with eng.begin() as c:
        _own(c, t_offer, "offer_id", offer_id, s["seller_id"], "도매 조건")
        here = t_offer.c.offer_id == offer_id
        if action == "delete":
            c.execute(t_offer.delete().where(here))
        elif action == "confirm":
            c.execute(t_offer.update().where(here).values(confirmed_at=store.now()))
        elif action in ("on", "off"):
            c.execute(t_offer.update().where(here).values(is_on=action == "on"))
        else:
            raise store.SellerError("할 일을 다시 골라 주세요")
        store._event(c, s["seller_id"], "wholesale_" + action, "seller", {"offer_id": offer_id})


def set_consent(eng, token: str, client: str, on: bool, version: str) -> None:
    """화면에서 읽은 안내문의 날짜(version)가 지금 것과 같을 때만 동의로 받는다. 거두는 것은 언제나 된다."""
    s = store.resolve(eng, token, client)
    if on and version != CONSENT_VERSION:
        raise store.SellerError("안내문이 바뀌었어요. 새로 고친 뒤 다시 읽어 주세요")
    with eng.begin() as c:
        row = _consent_row(c, s["seller_id"])
        if on == _agreed(row) and (on or not (row and row["on"])):
            return
        c.execute(t_consent.insert().values(seller_id=s["seller_id"], version=CONSENT_VERSION, on=on, at=store.now()))
        store._event(c, s["seller_id"], "bid_consent", "seller", {"on": on, "version": CONSENT_VERSION})


def _open_request(c, request_id: str, seller_id: str, version: int):
    r = _own(c, t_request, "request_id", request_id, seller_id, "요청")
    if r["status"] != "open":
        raise store.SellerError("마감한 요청이에요")
    if r["version"] != version:
        raise store.SellerError("그사이 요청 조건이 바뀌었어요. 바뀐 조건을 확인하고 다시 보내 주세요")
    return r


def add_quote(c, r, f: dict, *, by: str = "seller", offer_id: str | None = None) -> str:
    """견적 한 줄 더하기 — 셀러가 보낸 것도 AI 가 보낸 것도 여기로만 들어온다."""
    last = (_quotes(c, [r["request_id"]]).get(r["request_id"]) or [None])[0]
    if last and last["withdrawn_at"] is None and last["request_version"] == r["version"] and last["fields"] == f:
        return last["quote_id"]  # 같은 견적을 두 번 누름
    qid = _id("Q")
    c.execute(
        t_quote.insert().values(
            quote_id=qid,
            request_id=r["request_id"],
            seller_id=r["seller_id"],
            no=last["no"] + 1 if last else 1,
            request_version=r["version"],
            request_terms=r["terms"],
            fields=f,
            submitted_at=store.now(),
            by=by,
            offer_id=offer_id,
        )
    )
    here = t_request.c.request_id == r["request_id"]
    c.execute(t_request.update().where(here).values(declined_at=None, decline_note=None))
    who = AI_BY if by == "ai" else "seller"
    store._event(c, r["seller_id"], "quote_sent", who, {"request_id": r["request_id"], "quote_id": qid})
    return qid


def submit_quote(eng, token: str, client: str, request_id: str, version: int, raw: dict) -> None:
    s = store.resolve(eng, token, client)
    f = check_quote(raw)
    try:
        with eng.begin() as c:
            add_quote(c, _open_request(c, request_id, s["seller_id"], version), f)
    except IntegrityError as e:  # 거의 동시에 두 번 들어온 경우 — 먼저 들어온 것만 남는다
        raise store.SellerError("방금 보낸 견적이 있어요. 새로 고쳐 확인해 주세요") from e


def withdraw_quote(eng, token: str, client: str, quote_id: str) -> None:
    s = store.resolve(eng, token, client)
    with eng.begin() as c:
        q = _own(c, t_quote, "quote_id", quote_id, s["seller_id"], "견적")
        if q["withdrawn_at"] is None:
            c.execute(t_quote.update().where(t_quote.c.quote_id == quote_id).values(withdrawn_at=store.now()))
            store._event(c, s["seller_id"], "quote_withdrawn", "seller", {"quote_id": quote_id})
            if q["by"] == "ai" and q["offer_id"]:  # AI 가 보낸 것을 거두면 그 조건의 자동 견적을 멈춘다
                here = t_offer.c.offer_id == q["offer_id"]
                o = c.execute(select(t_offer.c.fields).where(here)).scalar()
                if o:
                    c.execute(t_offer.update().where(here).values(fields={**o, "auto_ok": False}))


def decline(eng, token: str, client: str, request_id: str, version: int, note: str) -> None:
    s = store.resolve(eng, token, client)
    with eng.begin() as c:
        r = _open_request(c, request_id, s["seller_id"], version)
        if _request_view(r, _quotes(c, [request_id]).get(request_id, []))["state"] == "answered":
            raise store.SellerError("보낸 견적을 먼저 거둬 주세요")
        vals = {"declined_at": store.now(), "decline_note": _txt(note, 200)}
        c.execute(t_request.update().where(t_request.c.request_id == request_id).values(**vals))


# ── 운영자 쪽 ───────────────────────────────────────────────────────────
def _agreed_sellers(eng) -> dict[str, dict]:
    """지금 들어올 수 있고, 도매를 쓰고, 지금 안내문에 동의한 셀러만."""
    from app.services.seller import services

    live = {s["seller_id"]: s for s in store.list_sellers(eng) if s["status"] in store.ENTER_OK}
    use = services.states_of(eng, live.values())  # 도매를 멈췄거나 쓰지 않는 가게에는 새 요청이 가지 않는다 (2026-12-29)
    live = {k: s for k, s in live.items() if use[k][services.WHOLESALE] in services.USABLE}
    state: dict[str, bool] = {}
    with eng.connect() as c:
        for r in c.execute(select(t_consent).order_by(t_consent.c.id)).mappings():
            state[r["seller_id"]] = _agreed(r)
    return {k: s for k, s in live.items() if state.get(k)}


def for_bids(eng, words: list[list[str]], sido: str | None = None) -> list[dict]:
    """동의한 셀러의 켜 둔 도매 조건 가운데 찾는 말이 모두 맞는 곳. 셀러마다 한 줄, 가격으로 줄 세우지 않는다."""
    sellers = _agreed_sellers(eng)
    out: dict[str, dict] = {}
    with eng.connect() as c:
        rows = c.execute(select(t_offer).where(t_offer.c.is_on.is_(True)).order_by(t_offer.c.created_at)).mappings().all()  # fmt: skip
    for r in rows if words else []:
        s = sellers.get(r["seller_id"])
        o = _offer_view(r)
        hay = _flat(f"{o['item']} {o['spec']}")
        if s is None or not all(any(w in hay for w in g) for g in words):
            continue
        ok = None if sido is None else ("전국" in o["areas"] or sido in o["areas"])
        x = out.setdefault(s["seller_id"], {"seller_id": s["seller_id"], "name": s["name"], "trial": s["status"] == "invited", "offers": []})  # fmt: skip
        x["offers"].append({**o, "delivers": ok})
    return sorted(out.values(), key=lambda x: (all(o["delivers"] is False for o in x["offers"]), x["name"]))


def send_requests(eng, seller_ids: list[str], raw: dict, *, bid_id: str, buyer: str, by: str) -> dict:
    """셀러 센터의 '받은 요청'에만 올린다. 문자·메일은 보내지 않는다."""
    by = _by(by)
    terms = check_request(raw)
    ids = list(dict.fromkeys(seller_ids))
    if not 1 <= len(ids) <= MAX_SEND:
        raise store.SellerError(f"요청할 셀러를 1곳에서 {MAX_SEND}곳까지 골라 주세요")
    sellers = _agreed_sellers(eng)
    if any(i not in sellers for i in ids):
        raise store.SellerError("입찰 이용에 동의하지 않은 셀러나 도매 서비스를 쓰지 않는 셀러가 있어요. 새로 고친 뒤 다시 골라 주세요")
    t, sent, already = store.now(), 0, 0
    with eng.begin() as c:
        for sid in ids:
            q = select(t_request).where(t_request.c.seller_id == sid, t_request.c.bid_id == bid_id, t_request.c.status == "open")  # fmt: skip
            same = [r for r in c.execute(q).mappings() if _flat(r["terms"]["item"]) == _flat(terms["item"])]
            if any(r["terms"] == terms for r in same):
                already += 1
                continue
            if same:
                raise store.SellerError(f"{sellers[sid]['name']}에 같은 품목으로 보낸 요청이 있어요. 그 요청의 조건을 고쳐 주세요")  # fmt: skip
            rid = _id("R")
            c.execute(t_request.insert().values(request_id=rid, seller_id=sid, bid_id=bid_id[:80], buyer=buyer[:60], version=1,
                                                terms=terms, status="open", sent_at=t, changed_at=t))  # fmt: skip
            store._event(c, sid, "quote_asked", by, {"request_id": rid})
            sent += 1
    return {"sent": sent, "already": already}


def _request(c, request_id: str):
    r = c.execute(select(t_request).where(t_request.c.request_id == request_id)).mappings().first()
    if r is None:
        raise store.SellerError("없는 요청이에요")
    return r


def revise_request(eng, request_id: str, raw: dict, *, by: str) -> int:
    """조건을 고치면 판 번호가 오르고 받은 견적은 '재확인 필요'가 된다. 답변 기한만 바꾸면 견적은 그대로다."""
    by = store._operator(by)
    terms = check_request(raw)
    with eng.begin() as c:
        r = _request(c, request_id)
        if r["status"] != "open":
            raise store.SellerError("마감한 요청이에요")
        if terms == r["terms"]:
            return r["version"]
        vals: dict = {"terms": terms, "changed_at": store.now()}
        if {k: v for k, v in terms.items() if k != "reply_by"} != {
            k: v for k, v in r["terms"].items() if k != "reply_by"
        }:
            if r["seller_id"] not in _agreed_sellers(eng):
                raise store.SellerError("셀러가 입찰 이용 동의를 거뒀어요(또는 도매 서비스를 쓰지 않아요). 조건을 바꿔 다시 요청할 수 없어요")
            vals |= {"version": r["version"] + 1, "declined_at": None, "decline_note": None}
        c.execute(t_request.update().where(t_request.c.request_id == request_id).values(**vals))
        store._event(c, r["seller_id"], "quote_request_changed", by, {"request_id": request_id})
        return vals.get("version", r["version"])


def close_request(eng, request_id: str, *, by: str) -> None:
    by = store._operator(by)
    with eng.begin() as c:
        r = _request(c, request_id)
        if r["status"] == "open":
            c.execute(t_request.update().where(t_request.c.request_id == request_id).values(status="closed", changed_at=store.now()))  # fmt: skip
            store._event(c, r["seller_id"], "quote_request_closed", by, {"request_id": request_id})


def requests(eng, bid_id: str | None = None) -> list[dict]:
    names = {s["seller_id"]: s["name"] for s in store.list_sellers(eng)}
    q = select(t_request).order_by(t_request.c.sent_at.desc())
    with eng.connect() as c:
        rows = c.execute(q if bid_id is None else q.where(t_request.c.bid_id == bid_id)).mappings().all()
        quotes = _quotes(c, [r["request_id"] for r in rows])
    out = [_request_view(r, quotes.get(r["request_id"], []), operator=True) for r in rows]
    for v in out:
        v["seller_name"] = names.get(v["seller_id"], "")
        if v["state"] == "waiting":
            v["state_label"] = "답 기다림"
        elif v["state"] == "answered":
            v["state_label"] = "견적 받음"
    return out


def bid_of(eng, request_id: str) -> str:
    with eng.connect() as c:
        return _request(c, request_id)["bid_id"]


def hand_over(eng, quote_id: str, *, by: str) -> dict:
    """제안서 후보로 넘길 값. 유효한 견적만 넘긴다. 후보에 적는 일은 부르는 쪽(운영자 화면)이 한다."""
    by = _by(by)
    with eng.begin() as c:
        q = c.execute(select(t_quote).where(t_quote.c.quote_id == quote_id)).mappings().first()
        if q is None:
            raise store.SellerError("없는 견적이에요")
        r = _request(c, q["request_id"])
        v = _quote_view(q, r["version"], _quotes(c, [q["request_id"]])[q["request_id"]][0]["no"])
        if v["state"] != "submitted":
            raise store.SellerError(f"‘{v['state_label']}’ 견적은 후보로 넘길 수 없어요")
        if v["tax"] == "unknown":
            raise store.SellerError("판매자가 과세·면세를 ‘아직 모름’으로 골랐어요. 먼저 확인해 주세요")
        c.execute(t_quote.update().where(t_quote.c.request_id == q["request_id"]).values(handed_at=None))
        c.execute(t_quote.update().where(t_quote.c.quote_id == quote_id).values(handed_at=store.now()))
        store._event(c, q["seller_id"], "quote_handed", by, {"quote_id": quote_id})
        name = c.execute(select(store.t_seller.c.name).where(store.t_seller.c.seller_id == q["seller_id"])).scalar()
    price = v["unit_price"]
    if v["tax"] == "taxable_excl":
        price = _won(Decimal(price) * Decimal("1.1"))
    return {
        "request_id": q["request_id"],
        "quote": v,
        "terms": q["request_terms"],
        "seller_name": name,
        "price_with_vat": price,
    }


def take_back(eng, quote_id: str, *, by: str) -> str | None:
    """넘긴 표시를 지우고 요청 번호를 돌려준다. 넘긴 견적이 아니면 None."""
    store._operator(by)
    with eng.begin() as c:
        here = and_(t_quote.c.quote_id == quote_id, t_quote.c.handed_at.is_not(None))
        rid = c.execute(select(t_quote.c.request_id).where(here)).scalar()
        c.execute(t_quote.update().where(here).values(handed_at=None, kept_out=True))
    return rid


def agreed_count(eng) -> int:
    """동의한 셀러 수 (운영자 화면 안내용)."""
    return len(_agreed_sellers(eng))
