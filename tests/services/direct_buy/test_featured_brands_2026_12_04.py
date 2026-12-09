"""올리브유 직구 칸 — 품질을 확인한 브랜드(오로 바일렌·오로 델 데시에르토·주세페 주스티)를 먼저 (2026-12-04 사용자)."""

from app.services.direct_buy import catalog, items, service


def _o(title, url):
    return catalog.Offer(title=title, url=url, checkout_url=None, image=None, price=1500, currency="USD", seller="s",
                         seller_domain="s.example", refund_policy=None, available=True)


GENERIC = [_o("Arbequina Extra Virgin Olive Oil from California", "https://a.example/1"),
           _o("Heritage Extra Virgin Olive Oil", "https://a.example/2")]
BRAND = {"Oro Bailen": [_o("Oro Bailen Picual 500ml", "https://b.example/1"), _o("Oro Bailen Hojiblanca", "https://b.example/2"),
                        _o("Oro Bailen Frantoio", "https://b.example/3"), _o("Some other oil", "https://b.example/4")],
         "Oro del Desierto": [_o("Oro del Desierto Coupage", "https://c.example/1")],
         "Giusti olive oil": [_o("Giusti Balsamic Vinegar 3 Gold Medals", "https://d.example/1"),
                              _o("Olio Extravergine di Oliva 250ml - Giuseppe Giusti", "https://d.example/2")]}


def _fake(monkeypatch, calls):
    def search(q, **_k):
        calls.append(q)
        return catalog.Result(True, offers=BRAND.get(q, GENERIC))
    monkeypatch.setattr(catalog, "search", search)
    monkeypatch.setattr(service, "_fx", lambda: None)


def test_olive_oil_item_has_three_featured_brands():
    assert [f[2] for f in items.by_key("olive_oil").featured] == ["오로 바일렌", "오로 델 데시에르토", "주세페 주스티"]


def test_featured_first_two_per_brand_only_matching_titles(monkeypatch):
    calls = []
    _fake(monkeypatch, calls)
    res = service.search_item("olive_oil")
    assert res["ok"] and set(calls) == {"extra virgin olive oil", "Oro Bailen", "Oro del Desierto", "Giusti olive oil"}
    tags = [p.get("featured") for p in res["products"]]
    assert tags[:5] == ["오로 바일렌", "오로 바일렌", "오로 델 데시에르토", "주세페 주스티", None]
    titles = [p["title"] for p in res["products"]]
    assert "Some other oil" not in titles and "Giusti Balsamic Vinegar 3 Gold Medals" not in titles   # 브랜드 칸은 그 브랜드 올리브유만
    assert titles[-2:] == [g.title for g in GENERIC]


def test_plain_term_from_chat_keeps_brands(monkeypatch):
    calls = []                                   # 대화 화면은 검색어('올리브유')를 함께 넘긴다 — 그래도 브랜드 먼저
    _fake(monkeypatch, calls)
    res = service.search_item("olive_oil", term="올리브유")
    assert len(calls) == 4 and res["products"][0].get("featured") == "오로 바일렌"


def test_modifier_term_skips_brand_searches(monkeypatch):
    calls = []                                   # '스페인 올리브유' → 'spanish extra virgin olive oil' 한 번만
    _fake(monkeypatch, calls)
    res = service.search_item("olive_oil", term="스페인 올리브유")
    assert calls == ["spanish extra virgin olive oil"] and not any(p.get("featured") for p in res["products"])
