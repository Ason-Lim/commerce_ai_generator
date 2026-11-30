"""integrated_system tests/test_b2b.py — 관리자 백엔드(/admin/b2b)로 옮긴 뒤에도 같은 동작인지 (경로만 바뀜)."""
from datetime import date

from fastapi.testclient import TestClient

from app.admin.b2b import costing, evidence, proposal
from app.admin.b2b.models import BidRequirement, Candidate, CategoryNeed
from app.admin.b2b.request_parser import parse

TODAY = date(2026, 10, 16)
IBK = ("IBK서비스-2026008 예정 인원 2,090명, 1인당 44,000원(VAT 포함), 총예산 91,960,000원. "
       "식품 2종·건강기능식품 2종·생활용품 2종 구성, 온라인 기준 최저가 40,000원 이상. "
       "계약일로부터 5일 이내 폐쇄몰 구축·등재, 직원 선택일부터 5영업일 이내 국내 지정 주소 배송, "
       "반품 접수일부터 7영업일 이내 교환 배송.")


def test_parser_extracts_with_quotes():
    r = parse(IBK)
    assert (r.headcount, r.budget_per_person, r.min_online_price) == (2090, 44000, 40000)
    assert (r.delivery_business_days, r.exchange_business_days, r.setup_days) == (5, 7, 5)
    assert [c.name for c in r.categories] == ["식품", "건강기능식품", "생활용품"]
    assert all(p.quote for p in r.provenance)


def _full(**kw):
    base = dict(candidate_id="t", supplier="s", name="참기름 선물세트", option="300ml 2병", category="식품",
                online_min_price_verified=45000, observed_date=TODAY, unit_price_quote=36000,
                quote_valid_until=date(2026, 12, 31), packaging_cost=1000, shipping_cost=3000,
                delivery_days=3, exchange_days=5, stock_status="confirmed_available", quantity_available=5000)
    base.update(kw)
    return Candidate(**base)


def test_unknown_is_never_eligible():
    req = parse(IBK)
    assert evidence.evaluate(_full(), req, TODAY).decision == "ELIGIBLE"
    assert evidence.evaluate(_full(shipping_cost=None), req, TODAY).decision == "HOLD"
    assert evidence.evaluate(_full(delivery_days=9), req, TODAY).decision == "EXCLUDED"
    assert evidence.evaluate(_full(category="생활용품", name="x"), parse("식품 2종"), TODAY).decision == "EXCLUDED"


def test_real_bundle_items_all_hold_or_excluded():
    evs = evidence.evaluate_all(parse(IBK), evidence.bundle_to_candidates(
        __import__("json").loads((evidence.DATA / "evidence_bundle_v2.json").read_text())), TODAY)
    assert evs and all(e.decision != "ELIGIBLE" for e in evs)


def test_cost_unknown_is_not_zero():
    req = BidRequirement(budget_per_person=44000, headcount=2090)
    a = costing.analyze(req, {"supply": 36000})
    assert a.residual is None and len(a.unknown) == 7 and a.status == "산출 불가" and a.admin is None
    b = costing.analyze(req, dict(supply=36000, packaging=1500, warehouse=0, shipping=3500, return_reserve=0, ops_cs=800,
                                  other=0), mall_build_total=3_000_000)
    direct = 36000 + 1500 + 3500 + 800 + round(3_000_000 / 2090)
    assert b.direct == direct and b.admin == round(direct * 0.10)
    unit = direct + b.admin + round((direct + b.admin) * 0.05)
    assert b.unit_price == unit and b.fit["ok"] is (unit <= 44000) and b.residual == min(unit, 44000) - direct


def test_company_rule_vat_included_budget():
    """2026-11-29 회사 기준: 관리비 = 구매비용 × 10%, 이윤 = (구매비용 + 관리비) × 5%. VAT 포함 예산이면 VAT 붙여 견줌."""
    req = BidRequirement(budget_per_person=55000, vat_included=True, headcount=1000)
    c = costing.analyze(req, {"supply": {"amount": 32000, "basis": "견적"}, "packaging": {"amount": 1000, "basis": "견적"},
                              "warehouse": {"amount": 700, "basis": "가정"}, "shipping": {"amount": 3500, "basis": "가정"},
                              "return_reserve": 300, "ops_cs": 800, "other": 0}, mall_build_total=2_000_000)
    assert c.net_budget == 50000 and c.direct == 32000 + 1000 + 700 + 3500 + 300 + 800 + 2000 == 40300
    assert c.admin == 4030 and c.profit == round((40300 + 4030) * 0.05) == 2216 and c.unit_price == 46546
    assert c.fit == {"ok": True, "ours": round(46546 * 1.1), "ceiling": 55000, "room": 55000 - round(46546 * 1.1), "vat": "포함"}
    assert c.residual == 46546 - 40300 and c.total_profit == (46546 - 40300) * 1000 and c.status == "추정"
    assert c.assumed == ["물류창고 (입고·보관·피킹·출고 작업)", "택배 (도서산간 포함)"]
    assert c.max_supply_for_target == int(50000 / 1.1 / 1.05) - (40300 - 32000)       # 적합하려면 매입가 상한
    assert [l.key for l in c.lines][-2:] == ["admin_overhead", "profit"] and c.lines[-1].basis == "회사 기준"
    sure = costing.analyze(req, {k: {"amount": 0, "basis": "계약"} for k, _ in costing.COMPONENTS})
    assert sure.status == "확정"


def test_console_cost_command_rates():
    from app.admin.b2b.console import Console, Workspace

    w = Workspace(id="t")
    w.req = BidRequirement(budget_per_person=55000, vat_included=True, headcount=1000)
    w.evals = []
    Console()._cost(w, "매입가 32000(견적) 포장 1000 창고 700(가정) 택배 3500(가정) 반품 300 운영 800 기타 0 구축비 200만원", None)
    assert w.cost.unit_price == 46546 and w.cost.fit["ok"] and w.cost.status == "추정"
    Console()._cost(w, "관리비 8% 이윤 3%", None)                      # 이 작업에서만 비율 바꾸기
    assert w.cost.admin == round(40300 * 0.08) and w.cost.profit == round((40300 + w.cost.admin) * 0.03)


def test_external_proposal_has_no_internal_appendix():
    req = parse(IBK)
    evs = [evidence.evaluate(_full(), req, TODAY)]
    cost = costing.analyze(req, {"supply": 36000})
    ext = proposal.build(req, evs, profile={}, cost=cost, mode="external", today=TODAY)
    html = proposal.to_html(ext)
    assert not any(s.internal_only for s in ext.sections)
    assert "36,000" not in html            # 원가 비노출
    assert "[확인 필요: 제안사명]" in html  # 미확인은 지어내지 않음
    internal = proposal.build(req, evs, profile={}, cost=cost, mode="internal", today=TODAY)
    assert any(s.internal_only for s in internal.sections)


def test_docx_export(tmp_path):
    req = parse(IBK)
    p = proposal.build(req, [], profile={}, mode="external", today=TODAY)
    out = proposal.to_docx(p, tmp_path / "p.docx")
    assert out.stat().st_size > 5000


def test_console_requires_token_and_runs(admin_client):
    c = admin_client
    assert c.post("/admin/b2b/api/run", json={"prompt": "공고 목록"}).status_code == 401
    h = {"X-Access-Token": "test-token"}
    r = c.post("/admin/b2b/api/run", json={"prompt": "IBK서비스-2026008 분석해줘", "today": "2026-10-16"}, headers=h).json()
    assert r["action"] == "analyze" and any(b["type"] == "candidates" for b in r["blocks"])
    # 2026-11-23 (지인 의견): 공고 카드에 상태·예산·마감, 후보 판정 표 위에도 그 공고의 마감·예산
    card = next(b for b in r["blocks"] if b["type"] == "bid_card")
    assert card["status"] and "deadline" in card and "budget" in card
    head = next(b for b in r["blocks"] if b["type"] == "candidates")["bid"]
    assert head["bid_id"] == "IBK서비스-2026008" and head["status"] == card["status"] and head["deadline"] == card["deadline"]
    r2 = c.post("/admin/b2b/api/run", json={"workspace_id": r["workspace_id"], "prompt": "제안서 작성해줘"}, headers=h).json()
    docs = next(b for b in r2["blocks"] if b["type"] == "docs")["items"]
    assert c.get(docs[0]["href"], headers=h).status_code == 200
    assert c.get("/admin/b2b/files/..%2Fcore.sqlite3", headers=h).status_code == 404


def test_polish_rejects_new_numbers(monkeypatch):
    class Fake:
        enabled = True

        def chat_json(self, *a, **k):
            return {"lines": ["2,090명 대상, 업계 1위 10년 실적"]}
    monkeypatch.setattr(proposal, "LLMClient", lambda: Fake())
    assert proposal._polish(["2,090명 대상"]) == ["2,090명 대상"]


def test_category_need_model():
    assert CategoryNeed(name="식품", count=2).count == 2


def test_candidate_records_evidence_coverage():
    req = parse(IBK)
    ev = evidence.evaluate(_full(), req, TODAY)
    assert ev.candidate.evidence_coverage is not None
    assert ev.candidate.rankability in ("DETERMINATE", "INDETERMINATE", "UNKNOWN")
    hold = evidence.evaluate(_full(shipping_cost=None), req, TODAY)
    assert hold.candidate.missing_terms


def test_proposal_files_use_pretendard(tmp_path):
    """2026-11-12: 제안서 글꼴 Pretendard (SIL OFL — 상업 사용 가능)."""
    import re
    import zipfile

    from app.admin.b2b import proposal_templates

    req = parse(IBK)
    p = proposal.build(req, [evidence.evaluate(_full(), req, TODAY)], profile={}, mode="external", today=TODAY)
    h = zipfile.ZipFile(proposal.to_hwpx(p, tmp_path / "p.hwpx")).read("Contents/header.xml").decode()
    assert set(re.findall(r'face="([^"]+)"', h)) == {"Pretendard"}
    d = zipfile.ZipFile(proposal.to_docx(p, tmp_path / "p.docx")).read("word/styles.xml").decode()
    assert "Pretendard" in d and "Malgun" not in d
    assert proposal_templates.Template.model_fields["font_office"].default == "Pretendard"
