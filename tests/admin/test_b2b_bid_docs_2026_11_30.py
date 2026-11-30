"""2026-11-30 GPT 검토(공영홈쇼핑 통합구매 사업타당성 화면) — 배송 방식·상담원·포함 비용·평가 배점·상품 매입 한도 역산."""
from pathlib import Path

from app.admin.b2b import bid_docs, cost_sheet
from app.admin.b2b.bids import BidNotice

RFP = (Path(__file__).parent / "fixtures_gs_rfp_full.txt").read_text(encoding="utf-8")


def _facts():
    n = BidNotice(bid_id="G2B-T-7", title="공영홈쇼핑 2027~2028년 기념품 통합구매 대행 용역",
                  summary="공고\n\n【첨부: ★제안요청서.hwp】\n" + RFP, attachments=[{"name": "★제안요청서.hwp"}])
    return bid_docs.facts(n)


def test_rfp_delivery_staff_inclusions_evaluation():
    f = _facts()
    assert "개별 배송료" in f["inclusions"]["value"] and "CS 대응 비용" in f["inclusions"]["value"]
    assert f["staff_required"]["value"] == 2 and f["delivery_each"]["value"]
    ev = f["evaluation"]["value"]
    assert {r["score"] for r in ev} >= {25, 20, 15} and sum(r["score"] for r in ev) == 100
    assert "90점" in f["evaluation_method"]["value"]


def test_cost_sheet_each_delivery_staff_and_temp_cap():
    f = _facts()
    sh = cost_sheet.template(f)
    assert sh["delivery"]["mode"] == "each" and sh["staff"]["count"] == 2 and sh["staff"]["days"] is None
    keys = [ln["key"] for ln in sh["lines"]]
    assert {"mall", "maint", "msg", "cs", "ship"} <= set(keys)
    r = cost_sheet.compute(sh)
    ship = next(ln for ln in r["sheet"]["lines"] if ln["key"] == "ship")
    assert ship["amount"] == 3500 and "택배" in ship["note"]
    staff = next(ln for ln in r["sheet"]["lines"] if ln["key"] == "staff")
    assert staff["amount"] is None and staff["basis"] == "미확인"            # 상담원 2명 — 투입 일수 미확인 (0 아님)
    tmp = r["max_product_tmp"]
    assert tmp["amount"] == int(round(100000 / 1.1) / 1.1 / 1.05) - 3500 == 75209 and "상담원 인건비 (1개당 배분)" in tmp["unreflected"]


def test_merge_replaces_old_office_guess_and_zero_staff():
    f = _facts()
    fresh = cost_sheet.template(f)
    saved = {**fresh, "delivery": {"mode": "office", "trips": 1, "office_fee": 100000, "parcel": 3500,
                                   "why": "발주처 지정 장소(사무실 한 곳)로 납품하는 것으로 봤어요"},
             "staff": {"count": 0, "days": None, "daily": 100000}}
    m = cost_sheet.merge(saved, fresh)
    assert m["delivery"]["mode"] == "each" and m["staff"]["count"] == 2
    kept = cost_sheet.merge({**saved, "delivery": {"mode": "office", "trips": 3, "why": "직접"}}, fresh)
    assert kept["delivery"]["mode"] == "office"                                 # 사람이 고친 값은 그대로
    r = cost_sheet.compute({**fresh, "delivery": {**fresh["delivery"], "mode": "office", "trips": 1}})
    assert "사무실 한 곳으로 계산" in r["sheet"]["delivery"]["why"]           # 배송 방식을 바꾸면 설명도 같이
