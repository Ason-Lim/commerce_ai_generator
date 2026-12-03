"""2026-12-02 판매처 API 점검 — 네이버 줄은 브랜드커넥트(수집 자료)로, 도매꾹 추가. 키 값은 응답에 없음."""
from __future__ import annotations

from app.admin.ops import markets_check as mc


def test_brandconnect_row_from_collected_data(monkeypatch):
    from app.services.affiliate import brandconnect_finder as bf

    monkeypatch.setattr(bf, "find", lambda q, n, **k: {
        "status": "ok", "snap_date": "2026-11-20", "age_days": 12, "stale": True,
        "items": [{"title": "국산 멸치 1kg", "mall": "바다몰", "price_at_snapshot": 19800, "commission_rate": 7}] * 4})
    r = mc.brandconnect("멸치")
    assert r["label"] == "네이버 브랜드커넥트" and r["count"] == 4 and r["sample"][0]["extra"] == "수수료 7%"
    assert "12일 전" in r["note"] and "오래됨" in r["note"] and "API 아님" in r["kind"]
    monkeypatch.setattr(bf, "find", lambda q, n, **k: {"status": "no_data", "note": "수집 자료가 비어 있어요."})
    assert mc.brandconnect("멸치") | {"ms": 0} == {"code": "naver_brandconnect", "label": "네이버 브랜드커넥트", "enabled": False,
                                                 "kind": "수집 자료 (API 아님)", "ms": 0, "note": "수집 자료가 비어 있어요."}


def test_domeggook_row(monkeypatch):
    from app.admin.b2b import domeggook as dg

    monkeypatch.setattr(dg, "api_key", lambda: "")
    assert mc.domeggook("멸치")["enabled"] is False and "DOMEGGOOK_API_KEY" in mc.domeggook("멸치")["note"]
    monkeypatch.setattr(dg, "api_key", lambda: "secret-key")
    monkeypatch.setattr(dg, "search", lambda q, size=10: [
        {"title": "지리멸치 1.5kg", "price": 12000, "moq": 5, "ship": "선결제", "ship_fee": 3000, "seller": "멸치상회",
         "business_only": True}])
    r = mc.domeggook("멸치")
    assert r["count"] == 1 and r["sample"][0]["extra"] == "최소 5개 · 선결제 · 사업자 전용" and r["sample"][0]["shipping_fee"] == 3000
    assert "secret-key" not in str(r)                                           # 키 값은 응답에 없음
    monkeypatch.setattr(dg, "search", lambda q, size=10: (_ for _ in ()).throw(TimeoutError("slow")))
    assert mc.domeggook("멸치")["error"].startswith("TimeoutError")
