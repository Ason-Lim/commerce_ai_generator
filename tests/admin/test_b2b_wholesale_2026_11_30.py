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
    assert g["room"] == g["cap"] - g["raw_hi"] - 3500 and g["fit"] == (g["room"] >= 0)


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
