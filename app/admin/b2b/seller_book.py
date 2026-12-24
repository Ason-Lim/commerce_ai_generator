"""후보함 · 업체 연결표 · 공고 조건 (2026-12-24) — 판매자 찾기 화면의 기록. 운영자 화면 전용.

업체는 여러 명부에 따로 적혀 있다: 공급사 근거(공공 명부) · 공급 거래처 · 도매꾹 판매자 · 부자재·포장 업체 · 과일 점포.
입점 셀러 명부는 넣지 않는다: 입점하려고 낸 자료를 우리 입찰에 쓰려면 셀러의 동의를 따로 받아야 한다.
원래 명부는 고치지 않고, '같은 업체'라는 기록만 여기에 쌓는다.

지키는 것
- 이름이나 전화번호만 같다고 묶지 않는다. 사업자등록번호·인허가번호가 같거나, 운영자가 무엇으로 확인했는지 적어야 이어진다.
- 해제해도 지우지 않고 이력을 남긴다.
- 담당자 연락처와 사업자등록번호는 운영자가 직접 확인해 적은 값만, 암호화해서 둔다. 목록에는 있는지만 보인다.
- 발송 기능은 없다. 요청서는 초안 글만 만든다.
"""

from __future__ import annotations

import re
import secrets

from sqlalchemy import JSON, Column, DateTime, Integer, MetaData, String, Table, Text, UniqueConstraint, select

from app.admin.b2b import seller_index
from app.services.corpmall import store as cstore

meta = MetaData()
t_short = Table(
    "b2b_shortlist",
    meta,
    Column("id", String(12), primary_key=True),
    Column("bid_id", String(80), nullable=False, default=""),  # '' = 공고 없이 담은 것
    Column("ref", String(200), nullable=False),  # 'public:…' · 'trade:S…'
    Column("name", String(120), nullable=False),
    Column("item", String(80)),
    Column("snapshot", JSON),  # 담을 때 보인 값 (명부가 바뀌어도 왜 담았는지 남게)
    Column("status", String(10), nullable=False, default="new"),
    Column("contact_enc", Text),
    Column("memo", String(300)),
    Column("supplier_id", String(12)),  # 공급 거래처로 옮긴 뒤
    Column("created_at", DateTime(timezone=True)),
    Column("updated_at", DateTime(timezone=True)),
    UniqueConstraint("bid_id", "ref"),
)
t_link = Table(
    "b2b_company_link",
    meta,
    Column("id", String(12), primary_key=True),
    Column("a", String(200), nullable=False),
    Column("b", String(200), nullable=False),
    Column("a_name", String(120)),
    Column("b_name", String(120)),
    Column("basis", String(200), nullable=False),
    Column("status", String(10), nullable=False),  # confirmed | released
    Column("updated_at", DateTime(timezone=True)),
    UniqueConstraint("a", "b"),
)
t_link_event = Table(
    "b2b_company_link_event",
    meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("link_id", String(12), index=True, nullable=False),
    Column("action", String(10), nullable=False),
    Column("note", String(200)),
    Column("at", DateTime(timezone=True)),
)
t_terms = Table(
    "b2b_sourcing_terms",
    meta,
    Column("bid_id", String(80), primary_key=True),
    Column("payload", JSON, nullable=False),
    Column("updated_at", DateTime(timezone=True)),
)

BOOKS = {"public": "공급사 근거", "trade": "공급 거래처", "dome": "도매꾹 판매자",
         "pack": "부자재·포장 업체", "garak": "과일 점포"}  # fmt: skip
HREF = {"trade": "/admin/b2b/suppliers", "dome": "/admin/b2b/suppliers#dg",
        "pack": "/admin/b2b/pack-vendors", "public": "/admin/b2b/evidence"}  # fmt: skip
STATUS = {
    "new": "담음",
    "asked": "요청함",
    "replied": "답 받음",
    "hold": "보류",
    "dropped": "제외",
    "moved": "거래처로 옮김",
}
STORAGE = ("냉장", "냉동", "실온")
TERM_FIELDS = {"item": 80, "quantity": 40, "budget": 60, "region": 80, "due": 60, "storage": 10, "note": 200}
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class BookError(ValueError):
    """운영자에게 그대로 보여 줄 수 있는 오류."""


def engine():
    from app.admin.b2b import evidence

    eng = evidence.engine()
    cstore.ensure(eng, meta)
    return eng


def _clean(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def _when(v) -> str:
    return v.strftime("%Y-%m-%d %H:%M") if v else ""


# ── 명부 읽기 ─────────────────────────────────────────
def _entry(book: str, key: str, name: str, **kw) -> dict:
    return {"book": book, "key": key, "ref": f"{book}:{key}", "name": name, "biz_no": seller_index.digits(kw.get("biz_no")),
            "license_no": str(kw.get("license_no") or "").strip(), "phone": kw.get("phone") or "",
            "address": kw.get("address") or "", "text": " ".join(str(x) for x in kw.get("text") or () if x)}  # fmt: skip


def _trade() -> list[dict]:
    from app.services.corpmall import suppliers as sup

    with cstore.engine().connect() as c:
        rows = c.execute(select(sup.t_supplier)).mappings().all()
    return [_entry("trade", r["supplier_id"], r["name"], biz_no=r["biz_no"], text=[r["memo"]]) for r in rows]


def _dome() -> list[dict]:
    from app.admin.b2b import domeggook_sellers as dg

    return [_entry("dome", r["key"], r.get("label") or r["value"], text=[r.get("memo")]) for r in dg.list_all()]


def _pack() -> list[dict]:
    from app.admin.b2b import pack_vendors as pv

    return [
        _entry("pack", v["id"], v["name"], biz_no=v.get("biz_no"), phone=v.get("phone"), address=v.get("address"),
               text=[v.get("services"), v.get("memo"), v.get("company"), *v["kind_labels"]])
        for v in pv.vendors()
    ]  # fmt: skip


def _garak() -> list[dict]:
    from app.admin.b2b import wholesalers as ws

    return [
        _entry("garak", r["id"], r["name"], phone=r.get("phone"), address=", ".join(r.get("places") or []),
               license_no=r.get("license_no"), text=[r.get("kind"), r.get("items"), r.get("memo")])
        for r in ws.shops()
    ]  # fmt: skip


READERS = {"trade": _trade, "dome": _dome, "pack": _pack, "garak": _garak}


def known() -> tuple[list[dict], list[str]]:
    """공공 명부를 뺀 네 명부의 업체 + 읽지 못한 명부 이름(화면에 알린다)."""
    out, failed = [], []
    for book, fn in READERS.items():
        try:
            out += fn()
        except Exception:  # noqa: BLE001 — 한 명부가 깨져도 나머지는 보여 준다
            failed.append(BOOKS[book])
    return out, failed


def lookup(ref: str, rows: list[dict] | None = None) -> dict | None:
    book, _, key = (ref or "").partition(":")
    if book == "public":
        r = seller_index.get(key)
        return _from_index(r) if r else None
    return next((x for x in (known()[0] if rows is None else rows) if x["ref"] == ref), None)


def _from_index(r: dict) -> dict:
    return _entry("public", r["ref"], r["name"], license_no=r["license_no"] or r["management_no"], phone=r["phone"],
                  address=r["address"], text=[r["kind"]])  # fmt: skip


def view(e: dict) -> dict:
    """화면에 내보내는 값. 사업자등록번호는 있는지만."""
    return {k: e[k] for k in ("book", "ref", "name", "phone", "address")} | {
        "book_label": BOOKS[e["book"]], "href": HREF.get(e["book"]), "has_biz_no": bool(e["biz_no"]),
        "note": e["text"][:120],
    }  # fmt: skip


_FRUIT = re.compile(
    r"과일|사과|(?<![가-힣])배(?![가-힣])|감귤|귤|한라봉|레드향|천혜향|샤인|포도|딸기|단감|키위|참외|수박|복숭아|자두|망고"
)


def search_known(item: str) -> dict:
    """이미 아는 업체 가운데 이름·메모·취급 품목에 찾는 말이 있는 곳. 과일이면 과일 점포도 (취급 품목은 확인 필요)."""
    words = seller_index.query_words(item)
    rows, failed = known()
    out = []
    for e in rows if words else []:
        hay = seller_index.flat(f"{e['name']} {e['text']}")
        if all(any(w in hay for w in g) for g in words):
            out.append({**view(e), "reason": "이름이나 메모에 찾는 말이 있음"})
        elif e["book"] == "garak" and _FRUIT.search(item):
            out.append({**view(e), "reason": "과일·청과 점포. 이 품목을 다루는지는 확인 필요"})
    order = list(BOOKS)
    out.sort(key=lambda x: (order.index(x["book"]), not x["phone"], x["name"]))
    return {"items": out[:20], "total": len(out), "unavailable": failed}


# ── 업체 연결표 ────────────────────────────────────────────
def _basis(a: dict, b: dict) -> tuple[str, str] | None:
    """(번호|약함, 근거 문구). 번호가 같을 때만 그대로 이을 수 있다."""
    if a["biz_no"] and a["biz_no"] == b["biz_no"]:
        return "number", "사업자등록번호가 같음"
    if a["license_no"] and a["license_no"] == b["license_no"]:
        return "number", "인허가번호가 같음"
    pa, pb = seller_index.digits(a["phone"]), seller_index.digits(b["phone"])
    same_phone = len(pa) >= 8 and pa == pb
    same_name = bool(seller_index.norm_name(a["name"])) and seller_index.norm_name(a["name"]) == seller_index.norm_name(
        b["name"]
    )
    if same_phone and same_name:
        return "weak", "이름과 전화번호가 같음"
    if same_phone:
        return "weak", "전화번호가 같음"
    return ("weak", "이름만 같음") if same_name else None


def _pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def _links(c, status: str | None = None) -> list[dict]:
    q = select(t_link).order_by(t_link.c.updated_at.desc())
    return [dict(r) for r in c.execute(q.where(t_link.c.status == status) if status else q).mappings()]


def group(ref: str, links: list[dict]) -> set[str]:
    """확인된 연결을 따라가 같은 업체로 묶인 모든 자리."""
    near: dict[str, set[str]] = {}
    for x in links:
        if x["status"] == "confirmed":
            near.setdefault(x["a"], set()).add(x["b"])
            near.setdefault(x["b"], set()).add(x["a"])
    seen, todo = {ref}, [ref]
    while todo:
        for n in near.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def _own_biz(c, ref: str) -> str:
    """후보함에 운영자가 적어 둔 사업자등록번호 (공공 명부에는 이 번호가 없다)."""
    for enc in c.execute(select(t_short.c.contact_enc).where(t_short.c.ref == ref)).scalars():
        if enc and (biz := (cstore._dec(enc) or {}).get("biz_no")):
            return biz
    return ""


def _me(c, ref: str, rows: list[dict]) -> dict:
    e = lookup(ref, rows)
    if e is None:
        raise BookError("명부에서 이 업체를 찾지 못했어요. 명부가 바뀌었을 수 있어요")
    return e if e["biz_no"] else {**e, "biz_no": _own_biz(c, ref)}


def suggest(ref: str) -> dict:
    """같은 업체일 수 있는 다른 명부의 자리 + 이미 이어진 자리."""
    rows, failed = known()
    with engine().connect() as c:
        me = _me(c, ref, rows)
        links = _links(c)
    pool = rows + _public_same(me)
    mine = group(ref, links)
    past = {(x["a"], x["b"]) for x in links if x["status"] == "released"}
    out = []
    for e in {x["ref"]: x for x in pool}.values():
        if e["ref"] in mine:
            continue
        got = _basis(me, e)
        if got:
            out.append({**view(e), "strength": got[0], "basis": got[1], "released": _pair(ref, e["ref"]) in past})
    out.sort(key=lambda x: (x["strength"] != "number", "전화" not in x["basis"], x["name"]))
    by_ref = {x["ref"]: x for x in pool}
    linked = [view(e) for r in sorted(mine - {ref}) if (e := by_ref.get(r) or lookup(r, rows))]
    return {"me": view(me), "linked": linked, "suggestions": out[:20], "unavailable": failed}


def _public_same(me: dict) -> list[dict]:
    try:
        found = seller_index.same(
            seller_index.norm_name(me["name"]), seller_index.digits(me["phone"]), me["license_no"]
        )
    except seller_index.IndexMissing:
        return []
    return [_from_index(r) for r in found]


def link(a: str, b: str, note: str = "") -> dict:
    """같은 업체로 잇기. 번호가 같지 않으면 무엇으로 확인했는지(note)가 있어야 한다."""
    if a == b:
        raise BookError("같은 자리예요")
    note = _clean(note, 150)
    rows = known()[0]
    t = cstore.now()
    with engine().begin() as c:
        ea, eb = _me(c, a, rows), _me(c, b, rows)
        got = _basis(ea, eb)
        if (got is None or got[0] != "number") and len(note) < 4:
            why = got[1] if got else "같은 번호·이름이 없음"
            raise BookError(f"{why}. 무엇으로 같은 업체인지 확인했는지 적어 주세요 (예: 사업자등록증 확인)")
        basis = " · ".join(x for x in (got[1] if got else "", note) if x)[:200]
        (pa, na), (pb, nb) = sorted(((a, ea["name"]), (b, eb["name"])))
        lid = c.execute(select(t_link.c.id).where(t_link.c.a == pa, t_link.c.b == pb)).scalar()
        vals = {"basis": basis, "status": "confirmed", "updated_at": t, "a_name": na[:120], "b_name": nb[:120]}
        if lid:
            c.execute(t_link.update().where(t_link.c.id == lid).values(**vals))
        else:
            lid = "L" + secrets.token_hex(4).upper()
            c.execute(t_link.insert().values(id=lid, a=pa, b=pb, **vals))
        c.execute(t_link_event.insert().values(link_id=lid, action="confirmed", note=basis, at=t))
    return {"id": lid, "basis": basis}


def release(link_id: str, note: str = "") -> None:
    t = cstore.now()
    with engine().begin() as c:
        n = c.execute(
            t_link.update()
            .where(t_link.c.id == link_id, t_link.c.status == "confirmed")
            .values(status="released", updated_at=t)
        ).rowcount
        if not n:
            raise BookError("이어진 기록을 찾지 못했어요")
        c.execute(t_link_event.insert().values(link_id=link_id, action="released", note=_clean(note, 200), at=t))


def links() -> list[dict]:
    with engine().connect() as c:
        rows = _links(c)
        ev: dict[str, list[dict]] = {}
        for e in c.execute(select(t_link_event).order_by(t_link_event.c.id)).mappings():
            ev.setdefault(e["link_id"], []).append(
                {"action": "이음" if e["action"] == "confirmed" else "해제", "note": e["note"], "at": _when(e["at"])}
            )

    def side(ref: str, name: str) -> dict:
        return {"ref": ref, "name": name, "book_label": BOOKS.get(ref.partition(":")[0], "")}

    return [
        {"id": x["id"], "a": side(x["a"], x["a_name"]), "b": side(x["b"], x["b_name"]), "basis": x["basis"],
         "status": x["status"], "at": _when(x["updated_at"]), "history": ev.get(x["id"], [])}
        for x in rows
    ]  # fmt: skip


# ── 후보함 ─────────────────────────────────────────────────
def _short(r, *, full: bool = False) -> dict:
    d = {k: r[k] for k in ("id", "bid_id", "ref", "name", "item", "status", "memo", "supplier_id")}
    snap = r["snapshot"] or {}
    d.update(
        status_label=STATUS.get(r["status"], r["status"]), book_label=BOOKS.get(r["ref"].partition(":")[0], ""),
        phone=snap.get("phone") or "", address=snap.get("address") or "", reason=snap.get("reason") or "",
        products=snap.get("products") or [], has_contact=r["contact_enc"] is not None, added=_when(r["created_at"]),
    )  # fmt: skip
    if full:
        d["contact"] = cstore._dec(r["contact_enc"]) or {}
    return d


def _get(c, sid: str):
    r = c.execute(select(t_short).where(t_short.c.id == sid)).mappings().first()
    if r is None:
        raise BookError("후보함에 없는 업체예요")
    return r


def shortlist(bid_id: str | None = None) -> list[dict]:
    q = select(t_short).order_by(t_short.c.created_at.desc())
    if bid_id is not None:
        q = q.where(t_short.c.bid_id == bid_id)
    with engine().connect() as c:
        return [_short(r) for r in c.execute(q).mappings()]


def add(ref: str, bid_id: str = "", item: str = "", reason: str = "", products: list[str] | None = None) -> dict:
    """후보함에 담기. 업체 정보는 화면이 보낸 값이 아니라 명부에서 다시 읽는다. 이미 담겨 있으면 그대로 둔다."""
    e = lookup(ref)
    if e is None:
        raise BookError("명부에서 이 업체를 찾지 못했어요")
    t = cstore.now()
    snap = {"phone": e["phone"], "address": e["address"], "reason": _clean(reason, 120),
            "products": [_clean(p, 80) for p in (products or [])[:3]]}  # fmt: skip
    with engine().begin() as c:
        old = c.execute(select(t_short).where(t_short.c.bid_id == bid_id, t_short.c.ref == ref)).mappings().first()
        if old:
            return {**_short(old), "already": True}
        sid = "C" + secrets.token_hex(4).upper()
        c.execute(
            t_short.insert().values(id=sid, bid_id=bid_id[:80], ref=ref, name=e["name"][:120], item=_clean(item, 80),
                                    snapshot=snap, status="new", created_at=t, updated_at=t)
        )  # fmt: skip
        return _short(_get(c, sid))


def detail(sid: str) -> dict:
    with engine().connect() as c:
        return _short(_get(c, sid), full=True)


def edit(sid: str, *, status: str | None = None, memo: str | None = None, contact: dict | None = None) -> dict:
    vals: dict = {"updated_at": cstore.now()}
    if status is not None:
        if status not in STATUS or status == "moved":  # '거래처로 옮김'은 to_supplier 만 붙인다
            raise BookError("상태를 다시 골라 주세요")
        vals["status"] = status
    if memo is not None:
        vals["memo"] = _clean(memo, 300)
    if contact is not None:
        ct = {
            "name": _clean(contact.get("name"), 30),
            "phone": re.sub(r"[^\d-]", "", str(contact.get("phone") or ""))[:20],
            "email": _clean(contact.get("email"), 120),
            "biz_no": seller_index.digits(contact.get("biz_no")),
        }
        if ct["email"] and not EMAIL_RE.fullmatch(ct["email"]):
            raise BookError("메일 주소를 확인해 주세요")
        if ct["biz_no"] and len(ct["biz_no"]) != 10:
            raise BookError("사업자등록번호는 숫자 10자리예요")
        vals["contact_enc"] = cstore._enc(ct) if any(ct.values()) else None
    with engine().begin() as c:
        if _get(c, sid)["status"] == "moved" and status is not None:
            raise BookError("이미 공급 거래처로 옮긴 업체예요. 공급 거래처 화면에서 관리해 주세요")
        c.execute(t_short.update().where(t_short.c.id == sid).values(**vals))
        return _short(_get(c, sid), full=True)


def remove(sid: str) -> None:
    with engine().begin() as c:
        _get(c, sid)
        c.execute(t_short.delete().where(t_short.c.id == sid))


def to_supplier(sid: str) -> dict:
    """거래하기로 한 곳을 공급 거래처로. 같은 사업자등록번호의 거래처가 있으면 새로 만들지 않고 잇는다."""
    from app.services.corpmall import suppliers as sup

    row = detail(sid)
    if row["supplier_id"]:
        raise BookError("이미 공급 거래처로 옮겼어요")
    ct = row["contact"]
    eng = cstore.engine()
    book, _, key = row["ref"].partition(":")
    sup_id = key if book == "trade" else None
    if not sup_id:  # 이미 같은 업체로 이어 둔 거래처
        with engine().connect() as c:
            same = group(row["ref"], _links(c, "confirmed"))
        sup_id = next((r.partition(":")[2] for r in sorted(same) if r.startswith("trade:")), None)
    if not sup_id and ct.get("biz_no"):
        with eng.connect() as c:
            sup_id = c.execute(
                select(sup.t_supplier.c.supplier_id).where(sup.t_supplier.c.biz_no == ct["biz_no"])
            ).scalar()
    made = sup_id is None
    if made:
        with eng.connect() as c:
            if c.execute(select(sup.t_supplier.c.supplier_id).where(sup.t_supplier.c.name == row["name"][:40])).first():
                raise BookError("이름이 같은 거래처가 이미 있어요. ‘같은 업체 확인’에서 같은 곳인지 먼저 이어 주세요")
        made_row = sup.save(
            eng,
            {
                "name": row["name"][:40],
                "biz_no": ct.get("biz_no"),
                "contact": {k: ct.get(k) or "" for k in ("name", "email", "phone")},
                "order_method": "email" if ct.get("email") else "excel",
                "memo": f"판매자 찾기 후보함에서 옮김 ({row['item'] or '품목 미정'})",
            },
        )
        sup_id = made_row["supplier_id"]
    with engine().begin() as c:
        c.execute(
            t_short.update()
            .where(t_short.c.id == sid)
            .values(status="moved", supplier_id=sup_id, updated_at=cstore.now())
        )
    if book != "trade":
        link(row["ref"], f"trade:{sup_id}", "후보함에서 공급 거래처로 옮김")
    return {"supplier_id": sup_id, "created": made}


# ── 공고 조건 ──────────────────────────────────────────────
def _read_terms(bid_id: str) -> tuple[dict, dict]:
    """(공고, 공고에서 읽은 조건). 값마다 출처를 붙이고 모르는 칸은 넣지 않는다."""
    from app.admin.b2b import bid_docs
    from app.admin.b2b import bids as bidstore

    bid = bidstore.get(bid_id)
    if bid is None:
        raise BookError("공고를 찾지 못했어요")
    f = bid_docs.facts(bid)
    req = bid.requirement
    out: dict[str, dict] = {}

    def put(key: str, value, source: str) -> None:
        if value not in (None, "") and key not in out:
            out[key] = {"value": _clean(value, TERM_FIELDS[key]), "source": source}

    def fact(key: str):
        x = f.get(key) or {}
        return x.get("value"), x.get("source") or ""

    v, src = fact("item")
    put("item", v or (req.item if req else None), src or "공고명")
    v, src = fact("quantity")
    if v:
        put("quantity", f"{v:,}개", src)
    elif req and req.headcount:
        put("quantity", f"예정 인원 {req.headcount:,}명 (수량 미정)", "공고 본문")
    v, src = fact("unit_price")
    vat = fact("unit_vat")[0]
    if v:
        put("budget", f"단가 {v:,}원" + (f" (부가세 {vat})" if vat else ""), src)
    elif req and req.budget_per_person:
        put("budget", f"1인 {req.budget_per_person:,}원", "공고 본문")
    elif bid.budget:
        put("budget", f"총 {bid.budget:,}원", "나라장터 공고 정보")
    v, src = fact("delivery_place")
    if v:
        put("region", v, src)
    elif fact("delivery_each")[0]:
        put("region", "전국 개별 배송", fact("delivery_each")[1])
    if req and req.delivery_business_days:
        put("due", f"주문 뒤 {req.delivery_business_days}영업일 이내", "공고 본문")
    head = {k: getattr(bid, k) for k in ("bid_id", "title", "agency", "deadline")} | {"status": bid.status()}
    return head, out


def bid_terms(bid_id: str) -> dict:
    """공고에서 읽은 조건 위에 운영자가 고친 값을 얹는다."""
    bid, out = _read_terms(bid_id)
    with engine().connect() as c:
        saved = c.execute(select(t_terms.c.payload).where(t_terms.c.bid_id == bid_id)).scalar() or {}
    out.update({k: {"value": v, "source": "운영자 입력"} for k, v in saved.items() if k in TERM_FIELDS})
    return {"bid": bid, "terms": out}


def save_terms(bid_id: str, values: dict) -> dict:
    """운영자가 고친 칸만 저장한다. 그대로 둔 칸은 나중에 첨부를 더 읽으면 새 값으로 바뀐다."""
    _, read = _read_terms(bid_id)
    vals = {k: _clean(values.get(k), n) for k, n in TERM_FIELDS.items() if k in values}
    if vals.get("storage") and vals["storage"] not in STORAGE:
        raise BookError("보관 방법을 다시 골라 주세요")
    vals = {k: v for k, v in vals.items() if v != (read.get(k) or {}).get("value", "")}
    t = cstore.now()
    with engine().begin() as c:
        if c.execute(select(t_terms.c.bid_id).where(t_terms.c.bid_id == bid_id)).first():
            c.execute(t_terms.update().where(t_terms.c.bid_id == bid_id).values(payload=vals, updated_at=t))
        else:
            c.execute(t_terms.insert().values(bid_id=bid_id, payload=vals, updated_at=t))
    return bid_terms(bid_id)


def request_draft(sid: str, terms: dict | None = None) -> dict:
    """후보 한 곳에 보낼 견적 요청서 초안. 보내지 않는다."""
    from app.admin.b2b import proposal, rfq

    row = detail(sid)
    bid = None
    got = {k: _clean(v, TERM_FIELDS[k]) for k, v in (terms or {}).items() if k in TERM_FIELDS}
    if row["bid_id"]:
        d = bid_terms(row["bid_id"])
        bid = d["bid"]
        got = {k: x["value"] for k, x in d["terms"].items()} | got
    if not got.get("item"):
        got["item"] = row["item"] or ""
    return rfq.seller_request(row, got, bid=bid, company=rfq.company(proposal.load_profile()))


__all__ = ["BOOKS", "STATUS", "STORAGE", "BookError", "add", "bid_terms", "detail", "edit", "group", "known", "link",
           "links", "release", "remove", "request_draft", "save_terms", "search_known", "shortlist", "suggest",
           "to_supplier"]  # fmt: skip
