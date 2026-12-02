"""과일·농산물 도매가격(aT 경매정보) · 중도매인 상품 · 통합구매 공고 유형 (2026-11-30)."""
import datetime as dt
import json
import urllib.parse
from pathlib import Path

import pytest

from app.admin.b2b import wholesale as W
from app.admin.b2b.gift_monitor import classify

ROWS = json.loads((Path(__file__).parent / "fixtures_kat_garak_fruit.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _cache(tmp_path, monkeypatch):
    monkeypatch.setenv("WHOLESALE_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("KAT_REALTIME_API_KEY", "test-key")


def fake_get(day_rows: dict):
    calls = []

    def get(url):
        q = dict(urllib.parse.parse_qsl(url.split("?", 1)[1]))
        calls.append(q)
        rows = day_rows.get(q["cond[trd_clcln_ymd::EQ]"], [])
        page, n = int(q["pageNo"]), int(q["numOfRows"])
        part = rows[(page - 1) * n: page * n]
        return {"response": {"header": {"resultCode": "0", "resultMsg": "정상"},
                             "body": {"items": {"item": part}, "totalCount": len(rows)}}}
    get.calls = calls
    return get


def test_latest_skips_empty_days_and_caches():
    get = fake_get({"2026-11-28": ROWS})
    day, rows = W.latest(today=dt.date(2026, 11, 30), get=get)
    assert day == "2026-11-28" and len(rows) == len(ROWS)
    assert get.calls[0]["cond[whsl_mrkt_cd::EQ]"] == "110001" and get.calls[0]["cond[gds_lclsf_cd::EQ]"] == "06"
    n = len(get.calls)
    W.latest(today=dt.date(2026, 11, 30), get=get)          # 지난날 것은 보관본을 쓴다
    assert len(get.calls) == n + 2                          # 11-30·11-29(거래 없음)만 다시 묻는다


def test_summary_per_kg_and_gift_room():
    apple = next(s for s in W.GIFT_ITEMS if s["name"] == "사과")
    s = W.summarize(ROWS, apple)
    assert s["lots"] > 0 and s["per_kg_lo"] <= s["per_kg_mid"] <= s["per_kg_hi"]
    assert "kg" in s["pack"]
    g = W.gift_cost(s, 5.0, 90909)
    assert s["per_kg_hi"] <= s["per_kg_top"]
    assert g["cap"] == int(90909 / 1.155) and g["raw_hi"] == round(s["per_kg_top"] * 5)
    assert g["buy"] == round(g["raw_hi"] * 1.1) and g["margin"] == 0.10
    assert g["room"] == g["cap"] - g["buy"] - 3500 and g["fit"] == (g["room"] >= 0)
    g2 = W.gift_cost(s, 5.0, 90909, margin=0.05)
    assert g2["buy"] == round(g2["raw_hi"] * 1.05) and g2["room"] > g["room"]


def test_shine_muscat_only_variety():
    sm = next(s for s in W.GIFT_ITEMS if s["name"] == "샤인머스캣")
    got = W._rows_for(ROWS, sm)
    assert got and all("샤인" in (r["gds_sclsf_nm"] + r["corp_gds_vrty_nm"]) for r in got)


def test_board_named_item_and_mix():
    get = fake_get({"2026-11-28": ROWS})
    bd = W.board("사과 배 혼합 선물 도매가격", 90909, today=dt.date(2026, 11, 29), get=get)
    names = [r["item"] for r in bd["rows"]]
    assert "사과·배 혼합" in names and bd["cap"] == 78709 and bd["market"] == "서울가락"
    mix = next(r for r in bd["rows"] if r["item"] == "사과·배 혼합")
    assert mix["summary"]["mix"] and mix["gift"]["kg"] == 6.0


def test_products_filter_channel_budget():
    item = [s for s in W.GIFT_ITEMS if s["name"] == "사과"]

    def dome(q, size=12):
        return [{"no": "1", "title": "가락시장 중도매인 부사 사과 5kg 선물세트", "seller": "가락청과상회", "price": 55000, "moq": 1,
                 "url": "https://x/1", "thumb": None, "ship": "무료배송"},
                {"no": "2", "title": "사과즙 30포", "seller": "농원", "price": 20000, "moq": 1, "url": None, "thumb": None, "ship": ""},
                {"no": "3", "title": "명품 사과 선물세트 특대", "seller": "과수원집", "price": 150000, "moq": 1, "url": None, "thumb": None, "ship": ""}]

    class M:
        def search(self, q, limit=8):
            return []

    got = W.products(item, 100000, dome=dome, markets=M())
    assert [g["name"] for g in got] == ["가락시장 중도매인 부사 사과 5kg 선물세트"]      # 즙(가공품)·예산 초과 제외
    assert got[0]["channel"] == "도매시장 유통 표기" and got[0]["cand"].observed_price == 55000
    f = W.fit_product(55000, 90909)
    assert f["unit"] == round(58500 * 1.155) and f["fit"] is True


def test_api_error_message():
    def get(url):
        return {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"returnAuthMsg": "등록되지 않은 서비스키"}}}
    with pytest.raises(W.WholesaleError, match="등록되지 않은"):
        W.fetch_day("2026-11-27", get=get)


def test_bid_type_integrated_purchase():
    """공영홈쇼핑 '기념품 통합구매 대행 용역'은 과일/농산물이 아니다 (본문 상품군 목록의 '신선식품' 때문에 잘못 나눔)."""
    text = "상품군 : ①신선식품 ②가공식품 ③건강식품 ④생활용품 ⑤주방용품 ⑥가전제품 ⑦레포츠용품 ⑧기타 사과 과일"
    assert classify.bid_type("공영홈쇼핑 2027~2028년 기념품 통합구매 대행 용역", text) == classify.MALL_TYPE
    assert classify.bid_type("임직원 기념품 구매", text) == classify.MALL_TYPE
    assert classify.bid_type("인천국제공항보안(주) 27-29년도 복지몰 위탁운영 사업자 선정 공고") == classify.MALL_TYPE
    assert classify.bid_type("추석 사과 선물세트 구매") == "선물세트 (과일/농산물)"
    assert classify.MALL_TYPE in classify.BID_TYPES and "선물세트 (가공식품/조미료)" in classify.BID_TYPES


def test_console_route_words():
    from app.admin.b2b.console import Console

    rx = Console.FRESH_RE_
    for t in ("과일/농산물인데 적정 상품을 분석해 주세요", "사과 도매가격 보여줘", "샤인머스캣 중도매인 상품", "가락시장 시세", "과일 선물세트 추천해줘"):
        assert rx.search(t), t
    for t in ("배송비 가격 알려줘", "상품 추가: 식품 / 곶감 세트 / 공급사 B농원 / 판매가 45,000", "산출 내역서 보여줘", "제안서 작성해줘", "선물포장 업체 리스트"):
        assert not rx.search(t), t


def test_wholesaler_list_add_and_quote(tmp_path, monkeypatch):
    from datetime import date

    from app.admin.b2b import wholesalers as WS

    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    rows = WS.shops()
    assert rows and rows[0]["kind"] == "과일류" and all("봉투" not in r["name"] for r in rows)
    assert WS.meta()["url"].endswith("15156388/fileData.do")
    mine = WS.add({"name": "테스트청과", "phone": "02-000-0000", "license_no": "가락-123", "place": "가락시장 청과동 1층"})
    assert WS.shops()[0]["id"] == mine["id"] and WS.shops(q="테스트")[0]["origin"] == "manual"
    q = WS.quote_request(mine, [{"item": "사과", "kg": 5.0, "target": 31350}, {"item": "샤인머스캣", "kg": 2.0}],
                         bid={"title": "공영홈쇼핑 기념품"}, headcount=800, occasions=["설날", "추석"],
                         deadline="2026-12-07 11:00:00", today=date(2026, 11, 30))
    t = q["text"]
    assert "수신: 테스트청과" in t and "02-000-0000" in t and "사과 — 5kg 선물세트" in t and "설날, 추석" in t
    assert "희망 단가" not in t and q["reply_by"] == "2026-12-04" and "발주가 아닙니다" in t
    assert "[확인 필요: 우리 회사명]" in t and q["todo"]
    t2 = WS.quote_request(mine, [{"item": "사과", "kg": 5.0, "target": 31350}], show_target=True, today=date(2026, 11, 30))["text"]
    assert "희망 단가 31,350원" in t2
    assert WS.remove(mine["id"]) and not WS.remove("garak-001")


def test_farm_rfq_console(tmp_path, monkeypatch):
    from datetime import date

    from app.admin.b2b.console import Console

    monkeypatch.setenv("ADMIN_DATA_DIR", str(tmp_path))
    con = Console()
    w = con.workspace(None)
    from app.admin.b2b import wholesalers as WS

    sid = WS.shops(kind="과일류")[0]["id"]
    out = con.farm_rfq(w.id, [sid, "없는-id"], [{"item": "사과", "kg": 5}], today=date(2026, 11, 30))
    assert out[0]["type"] == "text" and "1통" in out[0]["md"]
    assert out[1]["type"] == "farm_rfq" and out[1]["shop"]["id"] == sid and "사과" in out[1]["text"]
    assert con.farm_rfq(w.id, [], [{"item": "사과"}])[0]["type"] == "notice"


def test_sourcing_drops_non_gift_and_uses_groups(monkeypatch):
    from collections import Counter
    from datetime import date

    monkeypatch.setattr("app.admin.b2b.gift_keywords.adoption", lambda: Counter())     # 다른 테스트의 작업 기록과 무관하게

    from app.admin.b2b import sourcing_chat as S
    from app.admin.b2b.models import BidRequirement, CategoryNeed, Candidate

    req = BidRequirement(budget_per_person=100000, categories=[CategoryNeed(name=g, count=5) for g in ("신선식품", "가전제품", "기타")])
    qs = S.group_queries(req)
    assert "사과 선물세트" in qs and "무선청소기" in qs and len(qs) == 3
    assert S.group_queries(BidRequirement(categories=[CategoryNeed(name="식품", count=2)])) == []
    seen = []

    def mk(name, price):
        return Candidate(candidate_id=name, supplier="쿠팡", name=name, observed_price=price, observed_date=date.today(),
                         price_kind="public_retail", source="market_search")

    def market(q, r):
        seen.append(q)
        return [mk("박문각 2026 운전면허 필기문제집", 10800), mk("캠핑용 장작 국내산 참나무장작", 18900), mk("청송 사과 선물세트 5kg", 55000)]

    pool, notes = S.gather([], None, stored=[], req=req, market_search=market, wholesale_search=lambda q, t: [])
    assert seen == qs and [c.name for c in pool] == ["청송 사과 선물세트 5kg"] and any("문제집" in n for n in notes)
