"""2026-12-02 다음 4주 예보 '상품 확인' — 쿠팡은 2개로 자르지 않고 세고, 없음엔 이유(씨앗·원예 뺀 수), 브랜드커넥트 후보 수·수집일."""
from __future__ import annotations


def _pick(title, url="https://link.coupang.com/a/x", link_type="affiliate", category=None):
    return {"section": "picks", "offer": {"product_url": url, "link_type": link_type},
            "product": {"title": title, "category": category}}


def test_counts_food_and_excluded_seeds(monkeypatch):
    from app.admin import routes
    from app.services.affiliate import brandconnect_finder as bf
    from app.services.trend_posts import wiring

    results = {
        "망고참외": {"items": [_pick("진흥망고참외 10립 진흥 26년 참외씨앗", category="원예/가드닝 > 씨앗"),
                            _pick("망고참외 씨앗 30립 생판번호"), _pick("산식남 망고참외 씨앗 30립, 30개, 3g")]},
        "알부민": {"items": [_pick(f"알부민 {i}병") for i in range(10)]},
    }
    monkeypatch.setattr(wiring, "find_products", lambda kw: results.get(kw, {"items": []}))
    monkeypatch.setattr(bf, "find", lambda kw, n, **k: {"status": "ok", "items": [{}] * (4 if kw == "망고참외" else 0),
                                                        "snap_date": "2026-11-20", "age_days": 12, "stale": True})
    out = routes._product_check(["망고참외", "알부민", "와인"])
    assert out["망고참외"]["coupang"] == 0 and out["망고참외"]["excluded_nonfood"] == 3
    assert out["알부민"]["coupang"] == 10 and out["알부민"]["coupang_more"]               # 2개로 자르지 않음
    assert out["망고참외"]["brandconnect"] == {"status": "ok", "count": 4, "snap_date": "2026-11-20", "age_days": 12,
                                              "stale": True, "note": None}
    assert out["와인"]["coupang"] == 0 and out["와인"]["why"]                              # 주류는 찾지 않음


def test_vinegar_and_yeast_are_not_alcohol():
    from app.services.trend_posts import policy

    assert not policy.is_alcohol("와인식초") and not policy.is_alcohol("와인 식초 500ml") and not policy.is_alcohol("맥주효모")
    assert policy.is_alcohol("와인") and policy.is_alcohol("레드와인 세트") and policy.is_alcohol("수제맥주")
