"""2026-11-29 나라장터 첨부 읽기 · 공고 사실 · 산출 내역서 (한전KDN 천일염 3종 세트 공고 피드백)."""
import io
import zipfile

import pytest

from app.admin.b2b import bid_docs, cost_sheet
from app.admin.b2b.bids import BidNotice

RFP = """제 안 요 청 서
3. 대상 품목 및 예산
품 목
추정 단가(VAT 별도)
추정 수량
추정 가격(VAT 별도)
천일염 3종 세트
24,000
600
14,400,000
4. 계약기간 및 발주방식
  가. 계약기간 : 계약체결일로부터 1년간
  나. 발주방식 : 연간 수요 발생 시 발주서로 분할 발주(예시. 50개, 100개)하며 실제 주문량은 조정 가능
5. 납품범위
  공급가격에는 제품, 자체 케이스, 외부 선물포장, 쇼핑백, 한전KDN CI 스티커 제작 및 부착, 운송 및 납품에 필요한 제비용을 포함한다.
  가. 계약 방법 : 제한경쟁입찰
  나. 낙찰자 결정방법 : 2단계 경쟁 낙찰제(규격·가격 동시입찰)
3) 제안서 평가 결과 적격으로 판정된 입찰참가자의 가격입찰서에 한하여 개찰하며, 예정가격 이하로 입찰한 자 중 최저가격 입찰자를 낙찰자로 결정한다.
    4) 소기업 또는 소상공인으로서, 관련 규정에 따라 발급된 유효한 확인서를 보유한 자
    5) 공동수급(컨소시엄) 및 하도급 방식의 입찰 불허
4. 평가 항목 및 심사 기준
구 분
평가 항목
평가 기준
평 가
적격
원산지
국내산 천일염을 원료로 사용한 제품 여부
적격□부적격□
제품구성
서로 구분되는 소금제품 3종 이상 구성 여부
적격□부적격□
결 과
적격□부적격□
"""


def _bid(**kw):
    return BidNotice(bid_id="G2B-T-1", title="[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(천일염 3종 세트)", budget=15840000,
                     summary="[물품] · 실공고 · 제한경쟁 · 규격가격동시입찰\n\n【첨부: 제안요청서.hwp】\n" + RFP, **kw)


def test_item_and_search_words():
    assert bid_docs.item_from_title("[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(천일염 3종 세트)") == "천일염 3종 세트"
    assert bid_docs.item_from_title("기념품 구매(제한경쟁)(수건 세트)") == "수건 세트"
    assert bid_docs.search_words("…(천일염 3종 세트)") == ["천일염 3종 세트", "천일염 선물세트"]
    from app.admin.b2b.models import BidRequirement
    from app.admin.b2b.sourcing import title_query

    assert title_query(BidRequirement(title="[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(천일염 3종 세트)")) == "천일염 3종 세트"


def test_facts_contract_money_vat_evaluation():
    f = bid_docs.facts(_bid())
    v = lambda k: f[k]["value"]  # noqa: E731
    assert v("title_kind") == "경쟁입찰" and v("contract_method") == "제한경쟁"
    assert v("unit_price") == 24000 and v("unit_vat") == "별도" and v("quantity") == 600
    assert v("est_price") == 14400000 and v("est_vat") == "별도"
    assert v("budget_vat") == "포함" and v("unit_price_vat_in") == 26400
    assert "쇼핑백" in v("inclusions") and "한전KDN CI 스티커 제작 및 부착" in v("inclusions")
    assert v("award_rule").startswith("적격자 중") and v("contract_type") == "단가계약"
    assert [r["item"] for r in v("evaluation")] == ["원산지", "제품구성"]
    assert "적격/부적격" in v("evaluation_method")
    assert any("소기업" in q for q in v("qualifications"))
    assert f["unit_price"]["source"] == "제안요청서.hwp"


def test_reparse_applies_quantity_unit_price_vat():
    from app.admin.b2b import bids

    b = _bid(attachments=[{"name": "제안요청서.hwp"}])
    b.summary = b.summary.replace("결 과", "평가위원 2명 이상으로\n결 과")      # '2명' 이 인원으로 잡히던 문제
    r = bids.reparse(b).requirement
    assert r.headcount == 600 and r.budget_per_person == 24000 and r.vat_included is False
    assert r.total_budget == 14400000 and r.categories[0].name == "식품"


def test_bid_type_uses_title_first():
    from app.admin.b2b.gift_monitor import classify

    assert classify.bid_type("단가계약(천일염 3종 세트)", "사과 배 과일 계약일반조건") == "선물세트 (가공식품/조미료)"


def test_doc_text_zip_and_hwp_errors():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("안내.txt", "공급가격에는 제품을 포함한다")
        z.writestr("img.png", b"x")
    parts = bid_docs.doc_text("기타.zip", buf.getvalue())
    assert parts and parts[0][0].endswith("안내.txt")
    from app.admin.b2b import hwp5

    with pytest.raises(hwp5.HwpError):
        hwp5.to_text(b"not ole")


def test_read_documents_with_fake_http(monkeypatch):
    from app.admin.b2b import bids

    b = _bid()
    b.summary = "[물품] · 제한경쟁"
    b.documents = [{"name": "제안요청서.txt", "url": "https://g2b/x"}, {"name": "없는파일.hwp", "url": "https://g2b/y"}]
    bids.save(b)

    class R:
        def __init__(self, ok):
            self.ok = ok

        def raise_for_status(self):
            if not self.ok:
                raise RuntimeError("403 Forbidden")

        def iter_content(self, n):
            yield RFP.encode()

    class H:
        def get(self, url, **k):
            return R(url.endswith("x"))

    got = bid_docs.read_documents("G2B-T-1", http=H())
    assert got[0]["ok"] and not got[1]["ok"] and "직접 올려" in got[1]["error"]
    n = bids.get("G2B-T-1")
    assert n.requirement.budget_per_person == 24000
    assert bid_docs.read_documents("G2B-T-1", http=H())[0].get("skipped")


def test_cost_sheet_compute_and_margin():
    f = bid_docs.facts(_bid())
    sh = cost_sheet.template(f, {"name": "A", "amount": 15000, "basis": "견적"})
    keys = [ln["key"] for ln in sh["lines"]]
    assert keys[:1] == ["product"] and {"case", "wrap", "bag", "sticker", "ship"} <= set(keys)
    r = cost_sheet.compute(sh)
    assert r["status"] == "산출 불가" and "max_product" not in r
    amounts = {"product": 15000, "case": 0, "wrap": 1200, "bag": 900, "sticker": 150, "ship": 1500, "reserve": 200}
    for ln in sh["lines"]:
        ln["amount"] = amounts[ln["key"]]
    r = cost_sheet.compute(sh)
    # 회사 기준 (11-29): 관리비 = 구매비용 × 10%, 이윤 = (구매비용 + 관리비) × 5%
    assert r["direct"] == 18950 and r["admin"] == 1895 and r["profit"] == 1042 and r["unit_ex_vat"] == 21887
    assert r["bid_unit"] == 21887 and r["keep_unit"] == 21887 - 18950 and r["room_to_ceiling"] == 24000 - 21887
    assert r["scenarios"][0]["keep"] == (21887 - 18950) * 600 and r["sheet"]["lines"][1]["basis"] == "입력"
    assert r["fit"] == {"ok": True, "ours": 21887, "ceiling": 24000, "vat": "별도", "room": 2113}
    assert r["sheet"]["rates_basis"] == "회사 기준"
    vin = dict(sh, ceiling_unit=24000, ceiling_vat="포함")                 # VAT 포함 공고: 우리 단가에 VAT 를 붙여 견준다
    fv = cost_sheet.compute(vin)["fit"]
    assert fv["ours"] == round(21887 * 1.1) and fv["ceiling"] == 24000 and fv["ok"] is False and fv["room"] == -76
    old = cost_sheet.merge({"admin_rate": 0.05, "profit_rate": 0.10, "rates_basis": "가정", "lines": []}, cost_sheet.template(f))
    assert (old["admin_rate"], old["profit_rate"], old["rates_basis"]) == (0.10, 0.05, "회사 기준")
    sh["bid_unit"] = 23000
    sh["real_overhead"] = 500
    r = cost_sheet.compute(sh)
    assert r["keep_unit"] == 23000 - 18950 - 500
    assert "산출 단가 (VAT 별도)" in cost_sheet.to_csv(r)
    sh["lines"][0]["amount"] = None
    r = cost_sheet.compute(sh)
    assert r["max_product"] == int(24000 / 1.10 / 1.05) - (18950 - 15000)


def test_wholesale_keyword_strips_market_words():
    from app.admin.b2b.console import Console

    assert Console.wholesale_keyword("도매꾹과 쿠팡에서 상품을 제안해 주세요.") == ""
    assert Console.wholesale_keyword("도매꾹에서 쇼핑백 인쇄 찾아줘") == "쇼핑백 인쇄"


# ── 22:2x 피드백: 천일염 공고에 사과·한우가 후보로 · 추출한 조건 표 정리 ──
def test_item_keywords_and_match():
    assert bid_docs.item_keywords("천일염 3종 세트")[:2] == ["천일염", "소금"]
    assert bid_docs.item_keywords("차량용 무선청소기") == ["무선청소기"]
    assert bid_docs.item_match("신안 토판염 선물세트 3종", "천일염 3종 세트") is True
    assert bid_docs.item_match("이룸팜스 사과배 혼합 선물세트 1호", "천일염 3종 세트") is False
    assert bid_docs.item_match("아무 상품", None) is None


def test_evaluate_excludes_other_items():
    from app.admin.b2b import evidence
    from app.admin.b2b.models import BidRequirement, Candidate, CategoryNeed

    req = BidRequirement(title="t", headcount=600, budget_per_person=24000, item="천일염 3종 세트",
                         categories=[CategoryNeed(name="식품", count=1)])
    salt = Candidate(candidate_id="a", supplier="s", name="신안 천일염 3종 선물세트", category="식품", observed_price=20000)
    apple = Candidate(candidate_id="b", supplier="s", name="사과배 혼합 선물세트", category="식품", observed_price=20000)
    ev = {e.candidate.candidate_id: e for e in evidence.evaluate_all(req, [salt, apple])}
    assert ev["b"].decision == "EXCLUDED" and any(c.key == "item" and c.status == "FAIL" for c in ev["b"].checks)
    assert ev["a"].decision != "EXCLUDED" and any(c.key == "item" and c.status == "PASS" for c in ev["a"].checks)


def test_discover_uses_item_queries_only(monkeypatch):
    from types import SimpleNamespace
    import datetime as dt

    from app.admin.b2b import sourcing
    from app.admin.b2b.models import BidRequirement, CategoryNeed

    asked = []

    class M:
        def search(self, q, limit=4):
            asked.append(q)
            return [SimpleNamespace(total_price=19000, price=19000, mall="naver", mall_label="네이버", mall_product_id=q,
                                    title=f"{q} 신안", url="https://x", observed_at=dt.datetime(2026, 11, 29), is_sample=False)]

    monkeypatch.setattr(sourcing, "upsert_candidate", lambda c: None)
    monkeypatch.setattr("app.admin.b2b.domeggook.search", lambda q, size=8: (_ for _ in ()).throw(RuntimeError("no key")))
    req = BidRequirement(title="(천일염 3종 세트)", item="천일염 3종 세트", categories=[CategoryNeed(name="식품")])
    found = sourcing.discover(req, ["식품"], markets=M())
    assert asked == ["천일염 3종 세트", "천일염 선물세트"] and all("천일염" in c.name for c in found)


def test_req_rows_clean_and_parser_agency():
    from app.admin.b2b import bids, request_parser
    from app.admin.b2b.console import Console

    assert request_parser.parse("포장 시안은 발주기관의 사전 확인을 받는다").agency is None
    b = _bid(attachments=[{"name": "제안요청서.hwp"}])
    b.summary = b.summary.replace("결 과", "사내 평가위원 2명 이상으로 위원회\n결 과")
    req = bids.reparse(b).requirement
    req.item = "천일염 3종 세트"
    rows = Console._req_rows(req)
    fields = [r["field"] for r in rows]
    assert len(fields) == len(set(fields))                                     # 항목마다 한 줄
    by = {r["field"]: r for r in rows}
    assert by["headcount"]["display"] == "600개" and by["headcount"]["label"] == "추정 수량"
    assert by["budget_per_person"]["label"] == "단가 (1개)" and by["vat_included"]["value"] == "False"
    assert by["item"]["value"] == "천일염 3종 세트" and "agency" not in by
    assert "False" not in by["vat_included"]["quote"]


def test_parser_skips_staff_counts_and_contract_end():
    from datetime import date

    from app.admin.b2b import request_parser
    from app.admin.b2b.models import BidRequirement

    r = request_parser.parse("상담원 2명 이상 배치. 임직원 300명 대상, 계약기간 2027.02.01~2029.01.31까지")
    assert r.headcount == 300 and r.deadline is None
    assert request_parser.parse("평가위원 2명 이상으로 위원회를 구성").headcount is None
    assert request_parser.parse("제안서 제출 마감 2026.12.07 11:00").deadline == date(2026, 12, 7)
    base = BidRequirement(deadline=date(2026, 12, 7))
    assert request_parser.parse("2029.01.31까지 마감", base).deadline == date(2026, 12, 7)
    assert "상품 가치 하한(온라인가)" not in BidRequirement().missing()


def test_cost_scenarios_use_same_vat_basis():
    """GPT 검토: 설명은 공급가액(VAT 제외) 72,727원 기준인데 차액은 80,000원 − 공개가로 계산하던 불일치."""
    from app.admin.b2b import costing
    from app.admin.b2b.models import BidRequirement, Candidate

    c = Candidate(candidate_id="x", supplier="s", name="세트", observed_price=55000, price_kind="public_retail")
    inc = costing.analyze(BidRequirement(budget_per_person=80000, vat_included=True), {}, [c])
    s = inc.scenarios[0]
    assert inc.net_budget == 72727 and s["budget_compared"] == 72727 and s["supply_ex_vat"] == 50000
    assert s["gap_before_other_costs"] == 22727 and "÷1.1" in s["basis"]
    ex = costing.analyze(BidRequirement(budget_per_person=24000, vat_included=False, notes=["계약구분: 단가계약"]), {}, [c])
    assert ex.per == "1개" and ex.scenarios[0]["budget_compared"] == 24000 and ex.scenarios[0]["supply_ex_vat"] == 50000
    unk = costing.analyze(BidRequirement(budget_per_person=80000), {}, [c])
    assert unk.scenarios[0]["gap_before_other_costs"] == 25000 and "미확인" in unk.scenarios[0]["basis"]


# ── 2번: 산출내역서 XLSX (GPT 검토: 공영홈쇼핑 산출내역서 '안 읽음') ──
def _xlsx(rows, title="산출내역"):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SHEET = [["2027 기념품 통합구매 대행 산출내역서"], [None], ["구분", "산출근거", "금액", "비고"],
         ["물품 구입비", "1,000개 × 50,000", 50000000, None], ["운송비", "택배 1,000건 × 4,000", 4000000, None],
         ["소계", None, 54000000, None], ["일반관리비", "소계 × 6%", 3240000, "6%"], ["이윤", "(소계+관리비) × 10%", 5724000, None],
         ["공급가액", None, 62964000, None], ["부가가치세", None, 6296400, None], ["총액", None, 69260400, None]]


def test_sheet_text_and_price_breakdown():
    from app.admin.b2b.gift_monitor.collectors import extract_text

    text = extract_text("산출내역서.xlsx", _xlsx(SHEET))
    assert text.startswith("[시트: 산출내역]") and "물품 구입비 | 1,000개 × 50,000 | 50000000" in text
    b = BidNotice(bid_id="G2B-T-2", title="기념품 통합구매 대행 용역", summary="공고\n\n【첨부: 산출내역서.xlsx】\n" + text,
                  documents=[{"name": "산출내역서.xlsx", "url": "u"}, {"name": "품목별 단가내역서.pdf", "url": "u2"}],
                  attachments=[{"name": "산출내역서.xlsx"}])
    f = bid_docs.facts(b)
    rows = {r["label"]: r for r in f["price_breakdown"]["value"]}
    assert rows["운송비"]["amount"] == 4000000 and rows["일반관리비"]["rate"] == 0.06
    assert f["agency_admin_rate"]["value"] == 0.06 and abs(f["agency_profit_rate"]["value"] - 0.1) < 0.001
    assert f["price_docs_unread"]["value"] == ["품목별 단가내역서.pdf"]
    sh = cost_sheet.template(f)
    assert sh["admin_rate"] == 0.10 and sh["rates_basis"] == "회사 기준" and sh["agency_breakdown"]   # 발주처 비율은 참고로만
    assert cost_sheet.compute(sh)["status"] in ("산출 불가", "추정")          # 발주처 비율은 참고값 — '확정' 아님


def test_xlsx_inside_zip_and_document_ext():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("산출내역서.xlsx", _xlsx(SHEET))
    parts = bid_docs.doc_text("기타.zip", buf.getvalue())
    assert parts and "운송비" in parts[0][1]
    assert ".xlsx" in bid_docs.DOC_EXT and ".xls" in bid_docs.DOC_EXT


def test_real_gongyoung_price_table():
    """실제 공영홈쇼핑 산출내역서(xlsx → 글자): 기념일별 지급인원·예정단가 표, VAT 포함, 포함 비용 안내."""
    from pathlib import Path

    from app.admin.b2b import bids

    text = (Path(__file__).parent / "fixtures_gs_sanchul.txt").read_text(encoding="utf-8")
    b = BidNotice(bid_id="G2B-T-3", title="공영홈쇼핑 2027~2028년 기념품 통합구매 대행 용역",
                  summary="공고\n\n【첨부: ★산출내역서(공영홈쇼핑).xlsx】\n" + text, attachments=[{"name": "★산출내역서(공영홈쇼핑).xlsx"}])
    f = bid_docs.facts(b)
    pt = f["price_table"]["value"]
    assert [r["label"] for r in pt["rows"]][:2] == ["설날", "창립기념일"] and pt["rows"][0]["unit"] == 100000
    assert pt["rows"][-1] == {"label": "기타이벤트", "qty": 500, "unit": 200000, "amount": 100000000}
    assert pt["total"]["amount"] == 500000000 and pt["vat"] == "포함"
    assert f["inclusions"]["value"] == ["인터넷 폐쇄몰 구축비", "개별배송료"] and "price_breakdown" not in f
    r = bids.reparse(b).requirement
    assert r.budget_per_person == 100000 and r.vat_included is True and r.headcount == 800 and r.total_budget == 500000000
    sh = cost_sheet.template(f)
    assert sh["ceiling_unit"] == 100000 and sh["ceiling_vat"] == "포함" and sh["quantity"] == 800
    assert {"mall", "ship"} <= {ln["key"] for ln in sh["lines"]}
    assert cost_sheet.compute(sh)["ceiling_ex_vat"] == round(100000 / 1.1)


def test_proposal_has_no_admin_profit_rates():
    from app.admin.b2b import proposal_ai

    assert proposal_ai.MARGIN.search("일반관리비 10% 와 이윤 5%를 반영") and proposal_ai.MARGIN.search("이익률 12")
    assert not proposal_ai.MARGIN.search("단가 구성: 상품 매입·포장·택배")
    import inspect

    from app.admin.b2b import proposal

    src = inspect.getsource(proposal.build) if hasattr(proposal, "build") else inspect.getsource(proposal)
    assert '"이윤", "포함"' not in src and 'id="appendix_cost"' not in src


def test_feasibility_list(monkeypatch, tmp_path):
    """제안 타당성 분석 목록 — 저장된 산출 내역서로 적합/초과, 금액 없으면 매입가 상한, 예정 단가 없으면 판단 불가."""
    from datetime import date

    from app.admin.b2b import bids, proposal_review
    from app.admin.b2b.console import Console

    monkeypatch.setattr(proposal_review, "ws_dir", lambda: tmp_path)
    a = _bid()
    a.bid_id, a.deadline, a.attachments = "G2B-F-1", "2099-12-04 11:00:00", [{"name": "제안요청서.hwp"}]
    bids.save(bids.reparse(a))
    b2 = BidNotice(bid_id="G2B-F-2", title="기념품 구매", deadline="2099-12-05 10:00:00", summary="본문")
    bids.save(b2)
    sheet = cost_sheet.template(bid_docs.facts(a))
    for ln in sheet["lines"]:
        ln["amount"] = {"product": 15000}.get(ln["key"], 500)
    import json

    (tmp_path / "w1.json").write_text(json.dumps({"bid_id": "G2B-F-1", "cost_sheet": sheet}), encoding="utf-8")
    con = Console()
    out = con.run(None, "제안 타당성 분석해줘", today=date(2026, 11, 29))
    rows = {r["bid_id"]: r for r in next(b for b in out["blocks"] if b["type"] == "feasibility")["rows"]}
    r1 = rows["G2B-F-1"]
    direct = 15000 + 500 * (len(sheet["lines"]) - 1)
    ours = direct + round(direct * 0.10)
    ours += round(ours * 0.05)
    assert r1["ours"] == ours and r1["verdict"] == ("적합" if ours <= 24000 else "초과") and r1["ceiling_vat"] == "별도"
    assert rows["G2B-F-2"]["verdict"] == "판단 불가"


# ── 3번: 공고 조건 세 칸 (GPT 검토) ──
def test_conditions_block_splits_confirmed_check_general():
    from app.admin.b2b import bids
    from app.admin.b2b.console import Console

    b = _bid(attachments=[{"name": "제안요청서.hwp"}], documents=[{"name": "제안요청서.hwp", "url": "u"},
                                                              {"name": "품목별 단가내역서.pdf", "url": "u2"}])
    b.summary += "\n\n【첨부: 입찰공고문.pdf】\n※ [총액투찰] 단가 × 수량의 합산금액 (부가세 포함) 으로 투찰하여 주시기 바랍니다."
    b = bids.reparse(b)
    req = b.requirement
    req.item = "천일염 3종 세트"
    blk = Console()._conditions_block(b, req)
    labels = {r["label"]: r for r in blk["confirmed"]}
    assert labels["계약 방법"]["value"] == "제한경쟁" and labels["계약 방법"]["source"] == "제안요청서.hwp"
    assert "부가세 포함" in labels["투찰 방식"]["value"]
    joined = " ".join(blk["check"])
    assert "제한경쟁" in joined and "VAT 포함 총액" in joined and "15,840,000" in joined
    assert "단가내역서" in joined                                           # 못 읽은 산출내역 문서
    assert "아직 찾지 못함 (첨부 1개 안 읽음)" in joined                       # 공고에 없음 ≠ 못 찾음
    g = blk["general"]
    assert not any("1인 1선택" in x or "보냉" in x for x in g["requirements"])      # 단가계약·가공식품에 맞지 않는 안내는 뺌
    assert not any("방치" in x for x in g["risks"])
    miss = Console._missing_labels(req, b)
    assert any("배송 기한 (아직 찾지 못함" in m for m in miss)
    b.attachments.append({"name": "품목별 단가내역서.pdf"})
    assert any("(공고에 없음)" in m for m in Console._missing_labels(req, b))


# ── 23:42 요청: 부자재 업체 목록 · 상담원 인건비 · 물류비 ──
def test_pack_vendor_directory():
    from app.admin.b2b import pack_vendors

    rows = pack_vendors.vendors()
    assert len(rows) >= 15 and all(r["homepage"].startswith("http") and r["source"].startswith("http") for r in rows)
    assert pack_vendors.kinds_in("선물포장, 스티커 제작 업체 리스트") == ["wrap", "sticker"]
    wrap = pack_vendors.vendors(["wrap"])
    assert wrap and all("wrap" in r["kinds"] for r in wrap)
    nla = next(r for r in rows if r["id"] == "nla")
    assert nla["phone"] == "0507-1347-1836" and nla["email"] == "official@nla.kr"
    assert pack_vendors.to_csv(wrap).startswith("﻿업체,")


def test_console_vendor_list_route():
    from app.admin.b2b.console import Console

    out = Console().run(None, "선물포장, 스티커 제작 업체 리스트 뽑아줘")
    blk = next(b for b in out["blocks"] if b["type"] == "vendors")
    assert blk["kinds"] == ["wrap", "sticker"] and blk["rows"] and "kinds=wrap,sticker" in blk["csv"]


def test_staff_and_delivery_company_rule():
    """상담원 n명 × 일수 × 100,000원 ÷ 수량 · 사무실 한 곳 1회 100,000원 ÷ 수량 · 사람마다 택배 3,500원 (VAT 별도)."""
    f = bid_docs.facts(_bid())
    sh = cost_sheet.template(f)
    assert sh["delivery"]["mode"] == "office" and sh["staff"]["daily"] == 100000          # 한전: 발주처 지정 장소
    assert sh["delivery"]["split"] and sh["delivery"]["trips"] is None and sh["delivery"]["min_order"] == 50   # 분할 발주 — 횟수 미정
    for ln in sh["lines"]:
        ln["amount"] = None if ln["key"] == "ship" else {"product": 15000}.get(ln["key"], 0)
    sh["staff"] = {"count": 2, "days": 20, "daily": 100000}
    sh["delivery"] = {"mode": "office", "trips": 6}
    r = cost_sheet.compute(sh)
    lines = {ln["key"]: ln for ln in r["sheet"]["lines"]}
    assert lines["staff"]["amount"] == round(2 * 20 * 100000 / 600) == 6667 and lines["staff"]["basis"] == "회사 기준"
    assert lines["ship"]["amount"] == round(100000 * 6 / 600) == 1000
    direct = 15000 + 6667 + 1000
    assert r["direct"] == direct and r["admin"] == round(direct * 0.10)
    sh["delivery"] = {"mode": "each"}
    assert {ln["key"]: ln for ln in cost_sheet.compute(sh)["sheet"]["lines"]}["ship"]["amount"] == 3500
    sh["lines"] = [dict(ln, amount=2000, basis="견적") if ln["key"] == "ship" else ln for ln in sh["lines"]]
    assert {ln["key"]: ln for ln in cost_sheet.compute(sh)["sheet"]["lines"]}["ship"]["amount"] == 2000   # 견적은 덮지 않음
    each = BidNotice(bid_id="x", title="t", summary="공고\n\n【첨부: 제안요청서.hwp】\n공급가격에는 제품, 개별배송료를 포함한다.")
    assert cost_sheet.template(bid_docs.facts(each))["delivery"]["mode"] == "each"


def test_staff_delivery_text_commands():
    from app.admin.b2b.console import Console

    sh = {}
    done = Console.staff_delivery_from_text("상담원 3명 30일 투입, 일당 12만원, 사무실 한 곳 4회 배송", sh)
    assert sh["staff"] == {"count": 3, "days": 30, "daily": 120000} and sh["delivery"]["mode"] == "office" and sh["delivery"]["trips"] == 4
    assert done and "상담원 3명" in done[0]
    sh2 = {}
    Console.staff_delivery_from_text("사람마다 택배로, 택배비 4000원", sh2)
    assert sh2["delivery"] == {"mode": "each", "parcel": 4000}


def test_split_order_logistics_is_bid_risk():
    """11-30 사용자: 분할 발주는 배송 횟수를 정하지 않는다 — 물류비 미확인 + 입찰 리스크 (1회 ~ 최소 발주 단위 횟수 범위)."""
    from app.admin.b2b.console import Console

    f = bid_docs.facts(_bid())
    sh = cost_sheet.template(f)
    for ln in sh["lines"]:
        ln["amount"] = None if ln["key"] == "ship" else {"product": 15000}.get(ln["key"], 0)
    r = cost_sheet.compute(sh)
    ship = {ln["key"]: ln for ln in r["sheet"]["lines"]}["ship"]
    assert ship["amount"] is None and ship["basis"] == "미확인" and "입찰 리스크" in ship["note"]
    assert r["status"] == "산출 불가" and "입찰 리스크" in r["risks"][0]
    lo, hi = r["ship_range"]["lo"], r["ship_range"]["hi"]
    assert (lo["trips"], lo["ship"]) == (1, 167) and (hi["trips"], hi["ship"]) == (12, 2000)
    d = 15000 + 2000
    u = d + round(d * 0.1) + round((d + round(d * 0.1)) * 0.05)
    assert hi["unit"] == u and hi["ok"] is (u <= 24000)
    old = cost_sheet.merge({"delivery": {"mode": "office", "trips": 1, "why": "발주처 지정 장소(사무실 한 곳)로 납품하는 것으로 봤어요"},
                            "lines": []}, sh)
    assert old["delivery"]["split"] and old["delivery"]["trips"] is None
    b = _bid(attachments=[{"name": "제안요청서.hwp"}])
    blk = Console()._conditions_block(b, None)
    assert any("입찰 리스크" in x and "167원(1회)" in x and "2,000원(12회" in x for x in blk["check"])


def test_pack_vendor_page_add_remove(admin_client, monkeypatch, tmp_path):
    """11-30: 'B2B 입찰 › 부자재·포장 업체' 화면 — 목록·추가·빼기(직접 더한 것만)·CSV. 문의는 '기업 구매 문의'로."""
    from app.admin.b2b import pack_vendors

    monkeypatch.setattr(pack_vendors, "_extra_path", lambda: tmp_path / "extra.json")
    c = admin_client
    c.cookies.set("admin_token", "test-token")
    page = c.get("/admin/b2b/pack-vendors")
    assert page.status_code == 200 and "부자재·포장 업체" in page.text and "기업 구매 문의" in page.text
    base = c.get("/admin/b2b/api/pack-vendors").json()
    assert len(base["rows"]) >= 15 and base["kinds"]["sticker"] == "스티커·라벨"
    assert c.post("/admin/b2b/api/pack-vendors", json={"name": "", "kinds": ["wrap"]}).status_code == 400
    r = c.post("/admin/b2b/api/pack-vendors", json={"name": "테스트 포장", "kinds": ["wrap", "nope"], "homepage": "test-pack.co.kr",
                                                     "phone": "02-000-0000", "memo": "견적 11/30"})
    v = r.json()
    assert r.status_code == 200 and v["kinds"] == ["wrap"] and v["homepage"] == "https://test-pack.co.kr" and v["added"]
    assert c.post("/admin/b2b/api/pack-vendors", json={"name": "테스트 포장", "kinds": ["wrap"]}).status_code == 400   # 중복
    rows = c.get("/admin/b2b/api/pack-vendors?kinds=wrap").json()["rows"]
    assert any(x["name"] == "테스트 포장" for x in rows)
    csv = c.get("/admin/b2b/api/pack-vendors.csv?kinds=wrap").content.decode("utf-8")
    assert "테스트 포장" in csv and "직접 추가" in csv
    assert c.delete("/admin/b2b/api/pack-vendors/nla").status_code == 404          # 기본 목록은 화면에서 못 뺌
    assert c.delete(f"/admin/b2b/api/pack-vendors/{v['id']}").status_code == 200
    assert not any(x["name"] == "테스트 포장" for x in c.get("/admin/b2b/api/pack-vendors").json()["rows"])
    inq = c.get("/admin/b2b/inquiries").text
    assert "기업 구매 문의" in inq and "고객 CS 아님" in inq


def test_rfp_body_price_table_thousand_won():
    """2026-11-30 제안요청서 본문 표 (칸이 한 줄씩, 단위 천원): '100/인' → 100,000원 · 인원 800 · 소요예산을 단가로 읽지 않음."""
    from pathlib import Path

    from app.admin.b2b import bids

    text = (Path(__file__).parent / "fixtures_gs_rfp_table.txt").read_text(encoding="utf-8")
    b = BidNotice(bid_id="G2B-T-4", title="공영홈쇼핑 2027~2028년 기념품 통합구매 대행 용역",
                  summary="공고\n\n【첨부: ★제안요청서.hwp】\n" + text, attachments=[{"name": "★제안요청서.hwp"}])
    f = bid_docs.facts(b)
    pt = f["price_table"]["value"]
    assert pt["rows"][0] == {"label": "설날", "qty": 800, "unit": 100000, "amount": 80000000}
    assert pt["rows"][-1]["unit"] == 200000 and pt["total"]["amount"] == 500000000 and pt["vat"] == "포함"
    assert "unit_price" not in f
    r = bids.reparse(b).requirement
    assert r.budget_per_person == 100000 and r.headcount == 800 and r.vat_included is True


def test_product_groups_become_categories_and_coverage():
    """2026-11-30 통합구매 제안요청서 '상품군 : ①신선식품 … ⑧기타 / 상품군별 최소 5개 … 40개 이상' → 상품군 8개 × 5개.
    카테고리 충족도가 비어 있던 문제 — 후보를 상품 이름으로 상품군에 넣는다."""
    from datetime import date
    from pathlib import Path

    from app.admin.b2b import bids, evidence, sourcing
    from app.admin.b2b.models import BidRequirement, Candidate

    text = (Path(__file__).parent / "fixtures_gs_rfp_table.txt").read_text(encoding="utf-8")
    b = BidNotice(bid_id="G2B-T-5", title="공영홈쇼핑 2027~2028년 기념품 통합구매 대행 용역",
                  summary="공고\n\n【첨부: ★제안요청서.hwp】\n" + text, attachments=[{"name": "★제안요청서.hwp"}])
    f = bid_docs.facts(b)
    assert f["product_groups"]["value"]["groups"][:2] == ["신선식품", "가공식품"] and f["product_groups"]["value"]["min_each"] == 5
    r = bids.reparse(b).requirement
    assert [c.name for c in r.categories] == ["신선식품", "가공식품", "건강식품", "생활용품", "주방용품", "가전제품", "레포츠용품", "기타"]
    assert all(c.count == 5 for c in r.categories)
    assert evidence.group_of("청송 사과 선물세트 5kg") == "신선식품" and evidence.group_of("6년근 홍삼정 선물세트") == "건강식품"
    assert evidence.group_of("Apple 에어팟 프로 3 블루투스 이어폰") == "가전제품"
    req = BidRequirement(categories=r.categories, budget_per_person=100000, vat_included=True)
    cands = [Candidate(candidate_id="a", supplier="s", name="청송 사과 선물세트 5kg", observed_price=50000, observed_date=date.today()),
             Candidate(candidate_id="b", supplier="s", name="무선 청소기", observed_price=90000, observed_date=date.today())]
    evs = evidence.evaluate_all(req, cands)
    assert all(next(c for c in e.checks if c.key == "category").status == "PASS" for e in evs)
    cov = {x["category"]: x for x in sourcing.coverage(req, evs)}
    assert cov["신선식품"]["gap"] == 4 and cov["가전제품"]["gap"] == 4 and cov["레포츠용품"]["gap"] == 5


def test_bid_base_rereads_stale_requirement(monkeypatch):
    """저장된 조건이 옛 규칙 값(1인 80,000원 · 2명 · 계약 종료일)이면 분석할 때 지금 규칙으로 다시 읽어 고친다."""
    from pathlib import Path

    from app.admin.b2b import bids
    from app.admin.b2b.console import Console
    from app.admin.b2b.models import BidRequirement

    text = (Path(__file__).parent / "fixtures_gs_rfp_table.txt").read_text(encoding="utf-8")
    b = BidNotice(bid_id="G2B-T-6", title="공영홈쇼핑 기념품 통합구매 대행 용역", deadline="2026-12-07 11:00:00",
                  summary="공고\n\n【첨부: ★제안요청서.hwp】\n" + text, attachments=[{"name": "★제안요청서.hwp"}],
                  requirement=BidRequirement(headcount=2, budget_per_person=80000))
    saved = []
    monkeypatch.setattr(bids, "save", saved.append)
    r = Console._bid_base(b)
    assert r.budget_per_person == 100000 and r.headcount == 800 and str(r.deadline) == "2026-12-07" and saved
