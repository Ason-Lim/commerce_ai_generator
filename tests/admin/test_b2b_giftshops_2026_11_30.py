"""기업 기념품·판촉물·굿즈 몰 (2026-11-30) — 몰별 읽기 · 후보 저장 · 견적 요청서."""
from datetime import date
from pathlib import Path

from app.admin.b2b import giftshops as G

FX = Path(__file__).parent / "fixtures_giftshop"


def test_parse_three_shops():
    syn = G.parse_synergy((FX / "synergy_search.html").read_text(encoding="utf-8"))
    assert syn and all(o["price"] > 0 and o["url"].startswith("https://www.synergygift.co.kr/src/goods_detail.php?gdno=") for o in syn)
    assert any("텀블러" in o["name"] for o in syn)
    olga = G.parse_olga((FX / "olga_search.html").read_bytes().decode("cp949", "replace"))
    assert olga and all(o["price"] for o in olga) and olga[0]["url"].startswith("https://olga.kr/shop/prd_view.php?prdcode=")
    sc = G.parse_sincerely((FX / "sincerely_cat.html").read_text(encoding="utf-8"))
    tum = next(o for o in sc if o["name"] == "픽미 핸들 텀블러")
    assert tum["price"] == 13100 and tum["moq"] == 50 and tum["lead_days"] == 10 and tum["url"].endswith("/page/goods/pickme-handle-tumbler")


def test_search_stores_candidates_in_budget(monkeypatch):
    stored = []
    monkeypatch.setattr("app.admin.b2b.evidence.upsert_candidate", stored.append)
    html = {"synergy": (FX / "synergy_search.html").read_text(encoding="utf-8"),
            "olga": (FX / "olga_search.html").read_bytes().decode("cp949", "replace")}

    def get(url):
        return html["synergy"] if "synergygift" in url else html["olga"]

    got, notes = G.search("텀블러", 10000, 100000, get=get, today=date(2026, 11, 30))
    assert got and not notes and stored
    assert all(5000 <= c.observed_price <= 120000 for c in got)
    c = got[0]
    assert c.source == "giftshop" and c.price_kind == "public_retail" and "견적 아님" in c.notes[0]


def test_registry_and_quote_text():
    assert G.BY_ID["neogift"]["collect"] is None and "robots" in G.BY_ID["neogift"]["why_not"]
    assert G.shop_of("시너지기프트")["phone"] == "02-713-8555"
    assert "1644-4624" in G.contact_lines("위펀")[0] and "consulting/goods-act" in G.contact_lines("위펀")[0]
    t = G.quote_text("신시어리", [{"name": "픽미 핸들 텀블러", "price": 13100, "moq": 50, "url": "https://app.sincerely.one/page/goods/x"}],
                     bid_title="공영홈쇼핑 기념품", headcount=800, occasions=["설날", "추석"], today=date(2026, 11, 30))
    assert "수신: 신시어리웨일즈 주식회사" in t and "ask@sincerely.one" in t and "픽미 핸들 텀블러 — 귀사 판매가 13,100원 · 최소 50개" in t
    assert "수량 구간별 단가" in t and "로고" in t and "개별 택배" in t and "발주가 아닙니다" in t


def test_gather_includes_stored_giftshop_by_group():
    from app.admin.b2b import sourcing_chat as S
    from app.admin.b2b.models import BidRequirement, Candidate, CategoryNeed

    req = BidRequirement(budget_per_person=100000, categories=[CategoryNeed(name=g, count=5) for g in ("주방용품", "가전제품", "기타")])
    tum = Candidate(candidate_id="gift-x", supplier="신시어리", name="픽미 핸들 텀블러", observed_price=13100,
                    observed_date=date.today(), source="giftshop", price_kind="public_retail")
    pool, _ = S.gather([], None, stored=[tum], req=req, search=False)
    assert [c.candidate_id for c in pool] == ["gift-x"]


def test_parse_added_shops_1130():
    """2026-11-30 사용자 추가 6곳 — 카페24(타월스토리·타월종가) · 기프투데이 · 오즈의제작소 · 플로피 · 마플(수집 안 함)."""
    a = G.parse_cafe24((FX / "cafe24_towelstory.html").read_text(encoding="utf-8"), "towelstory", "https://towelstory.com")
    assert a and a[0]["price"] == 5900 and "호텔수건" in a[0]["name"] and a[0]["url"].startswith("https://towelstory.com/product/")
    b = G.parse_cafe24((FX / "cafe24_toweljongga.html").read_text(encoding="utf-8"), "toweljongga", "https://toweljongga.com")
    assert b and b[0]["name"] == "복주머니 자수 수건 답례품 명절 선물세트" and b[0]["price"] == 5000
    c = G.parse_giftoday((FX / "giftoday_p.html").read_text(encoding="utf-8"))
    assert c[0]["moq"] == 14 and c[0]["lead_days"] == 7 and c[0]["tiers"][:2] == [14, 28] and c[0]["price"] == 23895
    cand = G.to_candidate(c[0], date(2026, 11, 30))
    assert any("수량별 단가" in n for n in cand.notes) and cand.min_order_qty == 14 and cand.supplier == "기프투데이"
    d = G.parse_ozjejakso((FX / "oz_category.html").read_text(encoding="utf-8"))
    assert d[0] == {**d[0], "name": "락앤락 메트로 투웨이 텀블러", "price": 27500, "moq": 50}
    assert any("최저가" in n for n in G.to_candidate(d[0]).notes)
    e = G.parse_flopy((FX / "flopy_home.html").read_text(encoding="utf-8"))
    assert any(x["name"].startswith("타월북 기프트세트") and x["price"] == 23600 for x in e) and "&#x3D;" not in (e[0]["image"] or "")
    assert G.BY_ID["marpple"]["collect"] is None and G.BY_ID["toweljongga"]["delay"] == 10


def test_towel_shops_only_for_towel_queries():
    urls = []

    def get(url):
        urls.append(url)
        return ""

    G.search("텀블러", get=get, store=False)
    assert not any("towel" in u for u in urls)
    urls.clear()
    G.search("자수 수건 답례품", get=get, store=False)
    assert any("towelstory.com/product/search.html" in u for u in urls) and any("toweljongga.com" in u for u in urls)
