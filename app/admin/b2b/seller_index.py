"""판매자 찾기용 표 (2026-12-24) — 제품명·지역으로 공공 명부의 판매자 후보를 바로 찾는다. 운영자 화면 전용.

왜 따로 만드나: 공급사 근거 DB 는 한 번 훑는 데 10~17초가 걸리고 '무엇을 만드는지'가 없다. 그래서
  sellers  = 공급사 근거 DB 의 영업 중(또는 상태 미확인) 업체
  products = 품목제조보고의 제품 이름과 제조사 이름
두 표만 담은 작은 SQLite 를 미리 만든다 (scripts/build_b2b_seller_index.py). 원래 명부는 읽기만 한다.

지키는 것
- 제품과 업체는 **회사 이름**으로만 이어진다(번호로는 이을 수 없음). 그래서 모두 '후보'이고, 같은 이름이 여럿이면 그렇게 적는다.
- 맞지 않는 곳(폐업·다른 지역·다른 업종)만 빼고, 모르는 조건은 빼지 않고 '확인 필요'로 남긴다.
- 순서는 추천 순위가 아니다: 제품 이름이 맞은 곳 → 업체 이름에 품목이 있는 곳 → 업종만 맞는 곳.
"""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "data/b2b_evidence/seller_index.sqlite3"
SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sellers(ref TEXT PRIMARY KEY, name TEXT, norm TEXT, kind TEXT, subtype TEXT, address TEXT, sido TEXT,
  phone TEXT, phone_digits TEXT, license_no TEXT, management_no TEXT, status TEXT, as_of TEXT, source TEXT);
CREATE INDEX sellers_norm ON sellers(norm);
CREATE INDEX sellers_phone ON sellers(phone_digits);
CREATE TABLE products(report TEXT PRIMARY KEY, name TEXT, flat TEXT, maker TEXT, norm TEXT, kind TEXT);
"""

SIDO = {
    "서울": ("서울특별시", "서울시"), "부산": ("부산광역시", "부산시"), "대구": ("대구광역시", "대구시"),
    "인천": ("인천광역시", "인천시"), "광주": ("광주광역시",), "대전": ("대전광역시", "대전시"),
    "울산": ("울산광역시", "울산시"), "세종": ("세종특별자치시", "세종시"), "경기": ("경기도",),
    "강원": ("강원특별자치도", "강원도"), "충북": ("충청북도",), "충남": ("충청남도",),
    "전북": ("전북특별자치도", "전라북도"), "전남": ("전라남도",), "경북": ("경상북도",), "경남": ("경상남도",),
    "제주": ("제주특별자치도", "제주도"),
}  # fmt: skip
_ALIAS = {a: short for short, names in SIDO.items() for a in (short, *names)}

# 품목 낱말 → 제품 이름에 쓰이는 같은 말 (입찰 쪽 bid_docs.ITEM_SYNONYMS 에 없는 것만)
_BEEF = ["소고기", "쇠고기", "한우", "우육"]
_PORK = ["돼지고기", "돼지", "돈육", "한돈"]
SYNONYMS = {"소고기": _BEEF, "쇠고기": _BEEF, "돼지고기": _PORK, "계란": ["계란", "달걀", "구운란", "훈제란"],
            "구운란": ["구운란", "구운계란", "구운달걀"], "달걀": ["계란", "달걀", "구운란", "훈제란"], "요거트": ["요거트", "요구르트"], "요구르트": ["요거트", "요구르트"],
            "쥬스": ["주스", "쥬스"], "주스": ["주스", "쥬스"]}  # fmt: skip

# 제품 이름으로 못 찾는 것(생고기 등)은 업종으로 — 위에서부터 먼저 맞는 것 하나
KIND_HINTS = (
    ("식육가공업", r"햄|소시지|소세지|베이컨|육포|떡갈비|돈까스|양념육"),
    ("유가공업", r"우유|치즈|요거트|요구르트|(?<!땅콩)버터(?!떡)"),
    ("알가공업", r"계란|달걀|구운란|훈제란|알가공"),
    (
        "식육포장처리업",
        r"한우|한돈|소고기|쇠고기|돼지|돈육|우육|정육|육류|삼겹|목살|등심|안심|채끝|차돌|양지|사태|우둔|갈비|(?<!물)고기",
    ),
)

TIER = {"product": 0, "name": 1, "kind": 2}
MAX_PRODUCT_ROWS = 20000


class IndexMissing(RuntimeError):
    """찾기용 표가 아직 없다."""


def path() -> Path:
    return Path(os.getenv("B2B_SELLER_INDEX") or DEFAULT)


def norm_name(name: str | None) -> str:
    """'(주) 한빛 푸드' = '한빛푸드 주식회사' = '㈜한빛푸드'. 농업회사법인 같은 다른 법인 형태는 지우지 않는다."""
    s = re.sub(r"㈜|\(\s*[주유]\s*\)|주식\s*회사|유한\s*책임\s*회사|유한\s*회사", "", name or "")
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s).lower()


def flat(text: str | None) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def digits(v: str | None) -> str:
    return re.sub(r"\D", "", str(v or ""))


def sido_of(address: str | None) -> str | None:
    head = (address or "").split()
    return _ALIAS.get(head[0]) if head else None


def region_terms(text: str | None) -> tuple[str | None, list[str]]:
    """'경기 광주시' → ('경기', ['광주시']) · '전국'·빈 칸 → (None, [])."""
    sido, rest = None, []
    for tok in re.split(r"[\s,·/]+", text or ""):
        if not tok or tok in ("전국", "국내", "전체"):
            continue
        if sido is None and not rest and tok in _ALIAS:
            sido = _ALIAS[tok]
        else:
            rest.append(tok)
    return sido, rest


def query_words(item: str | None) -> list[list[str]]:
    """'천일염 3종 세트' → [['천일염', '소금', …]] — 낱말마다 같은 말 묶음. 낱말끼리는 모두 맞아야 한다."""
    from app.admin.b2b.bid_docs import _ITEM_STOP, ITEM_SYNONYMS

    out = []
    for tok in re.split(r"[\s·,/+&()]+", item or ""):
        tok = re.sub(r"(?:선물)?세트$", "", re.sub(r"\d+\s*(?:종|호|입|구|개)\s*", "", tok)).strip()
        if not tok or _ITEM_STOP.match(tok) or (len(tok) < 2 and tok not in ("김", "꿀", "쌀", "떡", "잼", "차")):
            continue
        words = [flat(w) for w in (SYNONYMS.get(tok) or ITEM_SYNONYMS.get(tok) or [tok])]
        if words not in out:
            out.append(words)
    return out


# ── 만들기 ────────────────────────────────────────────────


def seller_row(p: dict) -> tuple | None:
    """공급사 근거 한 줄(b2b_evidence.supplier_candidates) → 찾기용 표 한 줄."""
    name = " ".join(str(p.get("name") or "").split())
    if not name or not p.get("record_key"):
        return None
    phone = str(p.get("phone") or "").strip()
    return (
        f"{p.get('source')}|{p['record_key']}", name, norm_name(name), p.get("business_type"), p.get("business_subtype"),
        p.get("address") or "", sido_of(p.get("address")), phone, digits(phone), p.get("license_no") or "",
        p.get("management_no") or "", p.get("operation_status") or "unknown",
        p.get("dataset_effective_date") or p.get("received_or_reference_date") or "", p.get("source") or "",
    )  # fmt: skip


def product_row(r: dict) -> tuple | None:
    """품목제조보고 한 줄 — 우리 파일(report·name·maker)과 누리집 원본(PRDLST_…) 이름을 모두 읽는다."""

    def v(*keys: str) -> str:
        return next((" ".join(str(r[k]).split()) for k in keys if r.get(k)), "")

    report, name, maker = v("report", "PRDLST_REPORT_NO"), v("name", "PRDLST_NM"), v("maker", "BSSH_NM")
    if not (report and name and maker):
        return None
    return report, name, flat(name), maker, norm_name(maker), v("kind", "PRDLST_DCNM")


def build(sellers: Iterable[dict], products: Iterable[dict], out: Path | None = None, *, built_at: str = "") -> dict:
    """새 파일에 다 만든 뒤 한 번에 바꿔 끼운다. 업체가 하나도 없으면 지금 표를 그대로 둔다."""
    out = out or path()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    c = sqlite3.connect(tmp)
    try:
        c.executescript(SCHEMA)
        c.executemany(
            f"INSERT OR REPLACE INTO sellers VALUES({','.join('?' * 14)})", (r for r in map(seller_row, sellers) if r)
        )
        c.executemany(
            "INSERT OR REPLACE INTO products VALUES(?,?,?,?,?,?)", (r for r in map(product_row, products) if r)
        )
        n_s = c.execute("SELECT COUNT(*) FROM sellers").fetchone()[0]
        n_p = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if not n_s:
            raise ValueError("업체가 하나도 없어요. 공급사 근거 DB 를 확인해 주세요")
        makers, linked = c.execute(
            "SELECT COUNT(*), SUM(norm IN (SELECT norm FROM sellers)) FROM (SELECT DISTINCT norm FROM products)"
        ).fetchone()
        info = {"built_at": built_at, "sellers": n_s, "products": n_p, "makers": makers, "makers_linked": linked or 0}
        c.executemany("INSERT INTO meta VALUES(?,?)", [(k, str(v)) for k, v in info.items()])
        c.commit()
    except BaseException:
        c.close()
        tmp.unlink(missing_ok=True)
        raise
    c.close()
    tmp.replace(out)
    return info


# ── 찾기 ──────────────────────────────────────────────────


def connect() -> sqlite3.Connection:
    p = path()
    if not p.is_file():
        raise IndexMissing("찾기용 표가 아직 없어요. scripts/build_b2b_seller_index.py 를 먼저 돌려 주세요")
    c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def info() -> dict:
    c = connect()
    try:
        d = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM meta")}
        kinds = [
            {"kind": r["kind"], "n": r["n"]}
            for r in c.execute("SELECT kind, COUNT(*) n FROM sellers GROUP BY kind ORDER BY n DESC")
        ]
    finally:
        c.close()
    return {**{k: int(v) if v.isdigit() else v for k, v in d.items()}, "kinds": kinds}


def get(ref: str) -> dict | None:
    c = connect()
    try:
        r = c.execute("SELECT * FROM sellers WHERE ref=?", (ref,)).fetchone()
    finally:
        c.close()
    return dict(r) if r else None


def same(norm: str = "", phone: str = "", license_no: str = "", limit: int = 20) -> list[dict]:
    """이름·전화번호·인허가번호 가운데 하나라도 같은 업체 — 연결표의 '같은 업체일 수 있음' 재료."""
    conds = [("norm=?", norm), ("phone_digits=?", phone if len(phone) >= 8 else "")]
    conds.append(("(license_no=? OR management_no=?)", license_no))
    use = [(q, v) for q, v in conds if v]
    if not use:
        return []
    args = [a for q, v in use for a in [v] * q.count("?")]
    c = connect()
    try:
        rows = c.execute(
            f"SELECT * FROM sellers WHERE {' OR '.join(q for q, _ in use)} ORDER BY name, ref LIMIT ?", (*args, limit)
        )
        return [dict(r) for r in rows]
    finally:
        c.close()


def _product_hits(c: sqlite3.Connection, words: list[list[str]]) -> dict[str, dict]:
    """제조사(이름)별로 맞은 제품들."""
    cond = " AND ".join("(" + " OR ".join("instr(flat,?)>0" for _ in g) + ")" for g in words)
    args = [w for g in words for w in g]
    out: dict[str, dict] = {}
    for r in c.execute(
        f"SELECT name, maker, norm FROM products WHERE {cond} ORDER BY report DESC LIMIT ?", (*args, MAX_PRODUCT_ROWS)
    ):
        h = out.setdefault(r["norm"], {"maker": r["maker"], "names": [], "n": 0})
        h["n"] += 1
        if len(h["names"]) < 3 and r["name"] not in h["names"]:
            h["names"].append(r["name"])
    return out


def kind_hint(item: str | None) -> str | None:
    return next((k for k, rx in KIND_HINTS if re.search(rx, item or "")), None)


def _public(r: dict, tier: str, reason: str, *, products: dict | None, same_name: int) -> dict:
    checks = ["취급 품목과 규격", "공급 수량", "단가와 견적 유효기간", "납기와 배송 지역"]
    if same_name > 1:
        checks.insert(0, f"이름이 같은 업체가 {same_name}곳이라 주소로 구분")
    if r["status"] != "active":
        checks.insert(0, "지금 영업 중인지")
    if not r["phone"]:
        checks.append("전화번호(명부에 없음)")
    return {
        "book": "public", "key": r["ref"], "ref": f"public:{r['ref']}", "name": r["name"], "kind": r["kind"],
        "subtype": r["subtype"], "address": r["address"], "sido": r["sido"], "phone": r["phone"],
        "status": r["status"], "as_of": r["as_of"], "match": tier, "reason": reason,
        "products": (products or {}).get("names") or [], "product_count": (products or {}).get("n") or 0,
        "same_name": same_name, "checks": checks,
    }  # fmt: skip


def search(
    item: str = "",
    region: str = "",
    kind: str = "",
    *,
    include_unknown: bool = False,
    near: str = "",
    offset: int = 0,
    limit: int = 30,
) -> dict:
    """제품명·지역 → 판매자 후보. region 은 거르고, near(납품 지역)는 거르지 않고 가까운 시도를 앞에 둔다."""
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("쪽 번호가 맞지 않아요")
    words = query_words(item)
    sido, rest = region_terms(region)
    where, args = [], []
    if not include_unknown:
        where.append("status='active'")
    if sido:
        where.append("sido=?")
        args.append(sido)
    for t in rest:
        where.append("instr(address,?)>0")
        args.append(t)
    if kind:
        where.append("kind=?")
        args.append(kind)
    base = " AND ".join(where) or "1"
    if not words and not where[(0 if include_unknown else 1) :]:
        return {"total": 0, "offset": 0, "items": [], "need": "제품명이나 지역을 넣어 주세요", "unlisted": [],
                "widened": None, "counts": {}}  # fmt: skip

    found: dict[str, tuple[str, dict, str, dict | None]] = {}
    widened, unlisted, hits = None, [], {}
    c = connect()
    try:
        if words:
            hits = _product_hits(c, words)
            if not hits and len(words) > 1:  # '무항생제 한우 등심' 전부 맞는 제품이 없으면 마지막 낱말로 넓힌다
                words = words[-1:]
                hits = _product_hits(c, words)
                widened = words[0][0]
            norms = list(hits)
            listed = set()
            for i in range(0, len(norms), 400):
                part = norms[i : i + 400]
                marks = ",".join("?" * len(part))
                listed |= {r[0] for r in c.execute(f"SELECT DISTINCT norm FROM sellers WHERE norm IN ({marks})", part)}
                for r in c.execute(f"SELECT * FROM sellers WHERE norm IN ({marks}) AND {base}", (*part, *args)):
                    h = hits[r["norm"]]
                    found[r["ref"]] = ("product", dict(r), "품목제조보고에 이 제품이 있는 회사와 이름이 같음", h)
            unlisted = [hits[n]["maker"] for n in norms if n not in listed][:10]
            cond = " AND ".join("(" + " OR ".join("instr(norm,?)>0" for _ in g) + ")" for g in words)
            for r in c.execute(
                f"SELECT * FROM sellers WHERE {cond} AND {base}", (*[w for g in words for w in g], *args)
            ):
                found.setdefault(r["ref"], ("name", dict(r), "업체 이름에 찾는 말이 있음", None))
            hint = kind_hint(item)
            if hint and kind in ("", hint):
                for r in c.execute(f"SELECT * FROM sellers WHERE kind=? AND {base}", (hint, *args)):
                    found.setdefault(r["ref"], ("kind", dict(r), f"업종({hint})만 맞음. 취급 품목은 모름", None))
        else:
            for r in c.execute(f"SELECT * FROM sellers WHERE {base}", args):
                found[r["ref"]] = ("kind", dict(r), "지역·업종만 맞음. 취급 품목은 모름", None)
        near_sido = region_terms(near)[0]
        rows = sorted(
            found.values(),
            key=lambda x: (TIER[x[0]], x[1]["status"] != "active", bool(near_sido) and x[1]["sido"] != near_sido,
                           -((x[3] or {}).get("n") or 0), not x[1]["phone"], x[1]["name"], x[1]["ref"]),
        )  # fmt: skip
        page = rows[offset : offset + limit]
        counts = {t: sum(x[0] == t for x in rows) for t in TIER}
        items = []
        for tier, r, reason, h in page:
            n = c.execute(
                "SELECT COUNT(DISTINCT address) FROM sellers WHERE norm=? AND status='active'", (r["norm"],)
            ).fetchone()[0]
            items.append(_public(r, tier, reason, products=h, same_name=n))
    finally:
        c.close()
    return {"total": len(rows), "offset": offset, "items": items, "unlisted": unlisted, "widened": widened,
            "counts": counts, "need": None}  # fmt: skip
