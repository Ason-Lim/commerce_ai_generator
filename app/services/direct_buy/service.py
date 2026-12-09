"""해외 직구 검색 — 부를 때마다 Shopify 에 새로 묻고 저장하지 않는다 (2026-11-26).

2026-11-27: 홈 칸은 화면에서 뺌(사용자 결정) — 대화 검색어가 품목표(items.py)에 맞을 때 결과 아래 칸이 search_item 을 부른다.
가격은 판매처 통화 그대로 + 관세청 과세환율로 바꾼 원화·달러(면세 한도 비교) — 출처·기준일 함께."""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

from app.services.direct_buy import catalog, items, rules, savings
from app.services.public_price import fx

NOTICE = ("해외 판매처(Shopify 상점) 상품이에요. 카탈로그에 한국 배송 가능으로 표시된 상점만 보여 드리지만, 실제 배송 가능 여부·"
          "배송비·세금·총액은 판매처 결제 화면에서 확인해 주세요. trendguide는 판매 당사자가 아니며 주문·결제·배송·환불은 판매처가 맡아요.")


# 통화별 소수 자리 (Shopify 금액은 최소 단위 정수) — ISO 4217 에서 소수 없는 통화
ZERO_DECIMAL = frozenset({"KRW", "JPY", "VND", "CLP", "ISK", "UGX", "PYG", "XAF", "XOF"})


def _fx() -> dict | None:
    """{rate, source, date, kind, stale, table} — table 은 관세청 표가 있을 때만(다른 통화 환산용)."""
    try:
        usd = fx.usd_krw()
    except Exception:  # noqa: BLE001 — 환율이 없어도 화면은 판매처 통화로
        usd = None
    if not usd:
        return None
    table = None
    if usd.get("kind") == "customs":
        try:
            t = fx.customs_table()
            table = (t or {}).get("rates")
        except Exception:  # noqa: BLE001
            table = None
    return {**usd, "table": table}


def _krw(price: int | None, cur: str | None, rate: dict | None) -> float | None:
    if price is None or not cur:
        return None
    cur = cur.upper()
    amount = price if cur in ZERO_DECIMAL else price / 100
    if cur == "KRW":
        return float(amount)
    # 2026-11-30: 달러는 화면에 보여 주는 환율(rate)만 쓴다 — 표의 USD 값이 먼저 쓰이면 표시 환율과 계산이 어긋났다
    if cur == "USD":
        per = (rate or {}).get("rate")
    else:
        per = ((rate or {}).get("table") or {}).get(cur)
    return amount * per if per else None


def _card(o: catalog.Offer, item_status: str, rate: dict | None) -> dict:
    d = asdict(o)
    krw = _krw(o.price, o.currency, rate)
    usd_rate = (rate or {}).get("rate")
    usd = (krw / usd_rate) if (krw is not None and usd_rate and (o.currency or "").upper() != "USD") else None
    d["duty"] = rules.duty(o.price, o.currency, usd)
    d["krw_estimate"] = round(krw, -2) if (krw is not None and (o.currency or "").upper() != "KRW") else None
    d["quarantine"] = item_status != "ok"
    return d


def _public_fx(rate: dict | None, products: list[dict] | None = None) -> dict | None:
    """화면에 보일 환율 — 2026-12-09 GPT 검토: EUR·GBP 상품도 원화로 바꿨는데 1달러 환율만 적혀 있었다 →
    보여 준 상품의 다른 통화도 같은 표(관세청 과세환율)의 값을 함께 (others)."""
    if not rate:
        return None
    out = {k: v for k, v in rate.items() if k != "table"}
    table = rate.get("table") or {}
    curs = sorted({(p.get("currency") or "").upper() for p in products or []} - {"", "USD", "KRW"})
    out["others"] = [{"currency": c, "rate": table[c]} for c in curs if table.get(c)]
    return out


def _section(item: dict, *, limit: int, http, rate: dict | None = None) -> dict:
    sec = {k: item.get(k) for k in ("key", "label", "status", "note")}
    sec["products"], sec["error"] = [], None
    if item["status"] == "blocked" or not item.get("query") or (item["status"] == "quarantine" and not rules.show_quarantine()):
        return sec
    res = catalog.search(item["query"], limit=limit + 4, http=http)
    if not res.ok:
        sec["error"] = res.error
        return sec
    sec["products"] = [_card(o, item["status"], rate) for o in res.offers if rules.keep(o.title, item_status=item["status"])][:limit]
    return sec


def home(*, limit: int = 6, http=None) -> dict:
    http = http or catalog.requests
    rate = _fx()
    with ThreadPoolExecutor(max_workers=3) as ex:
        sections = list(ex.map(lambda it: _section(it, limit=limit, http=http, rate=rate), rules.HOME_ITEMS))
    return {"enabled": catalog.enabled(), "notice": NOTICE, "checked_at": int(time.time()), "sections": sections, "fx": _public_fx(rate),
            "checklist": rules.checklist(), "source": "Shopify Global Catalog"}


def search(q: str, *, limit: int = 12, http=None) -> dict:
    http = http or catalog.requests
    res = catalog.search(q, limit=limit + 4, http=http)
    blocked = bool(rules.QUARANTINE.search(q or ""))
    rate = _fx() if res.ok else None
    products = [_card(o, "quarantine" if blocked else "ok", rate) for o in res.offers
                if rules.keep(o.title, item_status="quarantine" if blocked else "ok")][:limit] if res.ok else []
    if blocked and not rules.show_quarantine():
        products = []
    return {"enabled": catalog.enabled(), "query": q, "ok": res.ok, "error": res.error, "notice": NOTICE,
            "checked_at": int(time.time()), "products": products, "fx": _public_fx(rate, products),
            "quarantine_note": ("축산물·생과일 같은 검역 품목은 직구로 들여오기 어려워 상품을 보여 드리지 않아요."
                                if blocked and not rules.show_quarantine() else None),
            "checklist": rules.checklist("quarantine" if blocked else "ok")}


def search_item(key: str, *, limit: int = 6, http=None, ref: dict | None = None, term: str | None = None,
                brand: str | None = None) -> dict:
    """대화 결과 아래 칸 (2026-11-27) — 품목표의 영어 검색어로 찾는다. blocked 는 부르지 않고 안내만.
    ref: 이번 대화 쿠팡 후보의 100g(ml)당 중간값(savings.parse_ref) — 있으면 '직구 추정 약 n% 저렴'을 붙인다(15% 이상일 때만)."""
    it = items.by_key(key)
    if it is None:
        return {"enabled": catalog.enabled(), "ok": False, "error": "모르는 품목", "products": []}
    base = {"enabled": catalog.enabled(), "key": it.key, "label": it.label, "status": it.status, "note": it.note or None,
            "term": (term or None),
            "notice": NOTICE, "source": "Shopify Global Catalog", "checklist": rules.checklist(it.status, it.note or None)}
    if it.status == "blocked" or not it.query:
        return {**base, "ok": True, "error": None, "products": [], "fx": None, "checked_at": int(time.time())}
    http = http or catalog.requests
    q = items.query_for(it, term)              # 2026-11-27 '버터 쿠키' → 'butter cookies'
    featured = it.featured if q == it.query else ()   # 꾸밈말('스페인 올리브유'→'spanish …')이 붙으면 브랜드 칸은 생략
    # 2026-12-09 사용자: '퓨도토 올리브유'가 Shopify 에 있으면 제시 — 브랜드 영어 이름으로 찾고 그 브랜드 상품만 (다른 브랜드로 바꾸지 않음)
    from app.services.commerce import brands as brands_mod

    bd = brands_mod.find(brand) if brand else None
    if bd and bd.get("en"):
        q, featured = f"{bd['en']} {it.query}", ()
        base["brand"] = bd["name"]
    elif brand:
        return {**base, "ok": True, "error": None, "products": [], "fx": None, "checked_at": int(time.time()),
                "brand": brand}
    with ThreadPoolExecutor(max_workers=1 + len(featured)) as pool:   # 브랜드 검색은 같이 (저장 없음 — 응답 뒤 버림)
        main = pool.submit(catalog.search, q, limit=limit + 4, http=http)
        picks = [(label, must, pool.submit(catalog.search, fq, limit=6, http=http)) for fq, must, label in featured]
        res = main.result()
        brand_res = [(label, must, f.result()) for label, must, f in picks]
    rate = _fx() if (res.ok or any(r.ok for *_x, r in brand_res)) else None
    products = []
    for label, must, r in brand_res:            # 2026-12-04: 품질 확인 브랜드 먼저, 브랜드마다 2개까지
        if not r.ok:
            continue
        hits = [o for o in r.offers if re.search(must, o.title or "", re.I)
                and rules.keep(o.title, item_status="ok", allow=it.allow) and items.relevant(it, o.title)][:2]
        products += [dict(_card(o, it.status, rate), featured=label) for o in hits]
    seen = {p["url"] for p in products}
    general = [_card(o, it.status, rate) for o in res.offers if o.url not in seen
               and rules.keep(o.title, item_status="ok", allow=it.allow) and items.relevant(it, o.title)] if res.ok else []
    if bd:
        general = [p for p in general if brands_mod.in_title(bd, p.get("title"))]
    products = (products + general)[:max(limit, len(products)) + 3] if products else general[:limit]
    usd_rate = (rate or {}).get("rate")
    for p in products:
        krw = _krw(p.get("price"), p.get("currency"), rate)
        size = p.get("option") if savings.amount(p.get("option")) else p.get("title")   # 가격은 옵션 값 — 옵션 양을 먼저
        est = savings.estimate_enabled()          # 실측 운임 전에는 꺼 둠 (GPT 검토 11-27)
        p["saving"] = savings.estimate(size or "", krw, ref, usd_rate, label=it.label) if est else None
        p["landed"] = savings.quote(size or "", krw, usd_rate, label=it.label) if est else None
        p["sale"] = savings.sale_info(size or "", krw)          # 판매가만 — 배송비·관부가세 미포함
    best = max((p["saving"] for p in products if p.get("saving")), key=lambda s: s["pct"], default=None)
    compare = None
    if ref and savings.estimate_enabled():
        compare = {"ref": ref, "best": best,
                   "basis": savings.BASIS.format(n=ref["n"], unit="100g" if ref["unit"] == "g" else "100ml")}
    ok = res.ok or bool(products)
    return {**base, "ok": ok, "error": None if ok else res.error, "products": products, "fx": _public_fx(rate, products), "compare": compare,
            "checked_at": int(time.time())}


def recheck(variant_id: str, price: int | None = None, currency: str | None = None, *, http=None) -> dict:
    """판매처로 가기 전 재확인 (2026-11-27) — 지금 가격·재고를 다시 묻고 화면 값과 견준다. 저장 없음.
    같은 옵션 ID 가 결과에 없으면 다른 옵션으로 대신하지 않고 unknown (GPT 검토 11-27)."""
    res = catalog.lookup(variant_id, http=http or catalog.requests)
    base = {"checked_at": int(time.time()), "variant_id": variant_id}
    if not res.ok:
        return {**base, "ok": False, "state": "unknown", "error": res.error,
                "text": "지금 다시 확인하지 못했어요. 판매처 화면에서 가격·재고를 꼭 확인해 주세요."}
    o = next((x for x in res.offers if x.variant_id == variant_id), None)
    if o is None:
        return {**base, "ok": True, "state": "unknown",
                "text": "방금 다시 물었지만 같은 옵션을 찾지 못했어요. 판매처 화면에서 옵션·가격·재고를 꼭 확인해 주세요."}
    if o.available is False:
        return {**base, "ok": True, "state": "sold_out", "text": "방금 다시 확인해 보니 한국 배송으로 살 수 없거나 품절이에요."}
    same_cur = (currency or "").upper() == (o.currency or "").upper()
    state = "same" if (price is not None and same_cur and o.price == price) else ("changed" if price is not None and same_cur else "unknown")
    text = {"same": "방금 다시 확인했어요 — 가격이 그대로예요.",
            "changed": "방금 다시 확인해 보니 가격이 바뀌었어요. 아래 새 가격을 보세요.",
            "unknown": "방금 다시 확인했어요. 판매처 화면의 최종 금액을 확인해 주세요."}[state]
    return {**base, "ok": True, "state": state, "text": text, "price": o.price, "currency": o.currency,
            "url": o.url, "checkout_url": o.checkout_url}
