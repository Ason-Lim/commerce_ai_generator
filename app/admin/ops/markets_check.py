"""판매처 API 상태 점검 — integrated_system /api/debug/markets 를 관리자 기능으로 옮겼다.

판매처마다 같은 검색어로 검색해 건수 · 예시 · 오류를 보여 준다.
키는 서버 .env 에서만 읽고 응답에 넣지 않는다.  오류 본문은 300자까지만 보여 준다.

2026-12-02 사용자: 네이버(쇼핑 검색 API) 줄은 네이버 브랜드커넥트로 바꾸고, 도매꾹을 더한다.
  - 네이버 브랜드커넥트: 공개 API 가 없어 **수집해 둔 자료**에서 찾는다 (외부 호출 없음) — 수집일·며칠 전인지 함께.
  - 도매꾹: B2B 와 같은 OpenAPI(getItemList, 도매가 — 견적 아님). 키는 .env DOMEGGOOK_API_KEY.
"""
from __future__ import annotations

import time

from app.admin.shared.config import get_settings
from app.admin.shared.markets.registry import MarketRegistry

REPLACED = {"naver"}          # 판매처 목록의 네이버 쇼핑 검색 → 아래 브랜드커넥트 줄로 대신
LABELS = {"coupang": "쿠팡 파트너스", "sample": "샘플"}


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _err(row: dict, e: Exception, started: float) -> dict:
    body = getattr(getattr(e, "response", None), "text", "") or ""
    row.update(error=f"{type(e).__name__}: {str(e)[:200]}", body=body[:300], ms=_ms(started))
    return row


def brandconnect(query: str, limit: int = 10) -> dict:
    from app.services.affiliate import brandconnect_finder as bf

    row = {"code": "naver_brandconnect", "label": "네이버 브랜드커넥트", "enabled": True, "kind": "수집 자료 (API 아님)"}
    started = time.monotonic()
    try:
        d = bf.find(query, limit, exclude_health=False, category="전체")
    except Exception as e:  # noqa: BLE001
        return _err(row, e, started)
    row["ms"] = _ms(started)
    if d.get("status") == "no_data":
        row.update(enabled=False, note=d.get("note") or "브랜드커넥트 수집 자료가 없어요.")
        return row
    items = d.get("items") or []
    when = (f"수집일 {d.get('snap_date')} ({d.get('age_days')}일 전{' — 오래됨, 다시 수집 필요' if d.get('stale') else ''})"
            if d.get("snap_date") else "수집일 모름")
    row.update(count=len(items), note=when,
               sample=[{"title": (it.get("title") or "")[:60], "price": it.get("price_at_snapshot"), "shipping_fee": None,
                        "mall": it.get("mall"),
                        "extra": f"수수료 {it.get('commission_rate')}%" if it.get("commission_rate") is not None else None}
                       for it in items[:3]])
    return row


def domeggook(query: str, limit: int = 10) -> dict:
    from app.admin.b2b import domeggook as dg

    row = {"code": "domeggook", "label": "도매꾹", "enabled": bool(dg.api_key()), "kind": "도매가 (견적 아님)"}
    if not row["enabled"]:
        row["note"] = "키 미설정 (.env DOMEGGOOK_API_KEY)"
        return row
    started = time.monotonic()
    try:
        got = dg.search(query, size=limit)
    except Exception as e:  # noqa: BLE001
        return _err(row, e, started)
    row.update(count=len(got), ms=_ms(started),
               sample=[{"title": o["title"][:60], "price": o["price"], "shipping_fee": o.get("ship_fee"), "mall": o.get("seller"),
                        "extra": " · ".join(x for x in (f"최소 {o['moq']:,}개" if (o.get("moq") or 0) > 1 else None,
                                                        o.get("ship"), "사업자 전용" if o.get("business_only") else None) if x)}
                       for o in got[:3]])
    return row


EXTRA_CHECKS = (brandconnect, domeggook)


def check(query: str, *, registry: MarketRegistry | None = None, limit: int = 10, extras=None) -> dict:
    reg = registry or MarketRegistry(get_settings())
    out = []
    for a in reg.adapters:
        if a.code in REPLACED:
            continue
        row = {"code": a.code, "label": LABELS.get(a.code, a.code), "enabled": bool(a.enabled)}
        if not a.enabled:
            row["note"] = "키 미설정 또는 꺼짐"
            out.append(row)
            continue
        started = time.monotonic()
        try:
            got = a.search(query, limit=limit)
            row.update(count=len(got), ms=_ms(started),
                       sample=[{"title": o.title[:60], "price": o.price, "shipping_fee": o.shipping_fee,
                                "mall": getattr(o, "mall_label", None) or o.mall} for o in got[:3]])
        except Exception as e:  # noqa: BLE001 — one market's error is the result for that row
            _err(row, e, started)
        out.append(row)
    for fn in (EXTRA_CHECKS if extras is None else extras):
        out.append(fn(query, limit))
    return {"query": query, "markets": out}
