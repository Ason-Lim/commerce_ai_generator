"""1인(1개) 비용·이익 구조 — '미확인은 0원이 아니다'.

2026-11-29 회사 기준 (사용자 결정, 산출 내역서 cost_sheet 와 같은 계산):
  구매비용 = 매입 + 포장 + 물류창고 + 택배 + 교환·반품 예비 + 운영·CS + 폐쇄몰 구축비 배분 + 기타
  일반관리비 = 구매비용 × 10% · 이윤 = (구매비용 + 관리비) × 5% · 우리 단가 = 구매비용 + 관리비 + 이윤
  우리 단가 ≤ 공고 1인(1개) 예산이면 '적합' — VAT 포함 예산이면 우리 단가에 VAT 10%를 붙여 견준다.
  남는 돈 = 투찰 단가(우리 단가와 예산 공급가액 중 작은 값) − 구매비용 (관리비·이윤 몫).
  관리비·이윤 비율은 콘솔 내부 분석용이며 제안서에는 넣지 않는다.

* 구매비용 항목이 모두 채워져야 계산한다. 하나라도 비면 '산출 불가'.
* 항목마다 근거를 남긴다: 견적·계약(확인됨) / 가정 / 입력값. 전부 견적·계약일 때만 '확정', 아니면 '추정'.
* '적합하려면 매입가 상한' = 예산 공급가액 ÷ 1.1 ÷ 1.05 − 다른 구매비용 — 소싱 기준.
* 공개 판매가를 매입가로 '가정'한 시나리오는 별도로, 가정임을 명시해서만 보여준다.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.admin.b2b.models import BidRequirement, Candidate

COMPONENTS = [
    ("supply", "상품 매입가 (공급사 인도 기준)"),
    ("packaging", "추가 포장"),
    ("warehouse", "물류창고 (입고·보관·피킹·출고 작업)"),
    ("shipping", "택배 (도서산간 포함)"),
    ("return_reserve", "교환·반품 예비비"),
    ("ops_cs", "운영·CS·하자 대응"),
    ("mall_build", "폐쇄몰 구축비 배분"),
    ("other", "기타 확인 비용"),
]
ADMIN_RATE, PROFIT_RATE = 0.10, 0.05        # 회사 기준 (2026-11-29)
CONFIRMED = {"견적", "계약"}


class CostLine(BaseModel):
    key: str
    label: str
    amount: int | None = None
    basis: str = "미확인"


class CostAnalysis(BaseModel):
    budget_per_person: int | None
    vat_included: bool | None
    net_budget: int | None = None          # VAT 를 뺀 1인 공급가액 (비용·이익은 이 기준)
    lines: list[CostLine]
    known_total: int
    unknown: list[str]
    residual: int | None                   # 1인 이익(이윤) — 모든 항목이 채워졌을 때만
    margin_rate: float | None = None       # 이익 ÷ 공급가액
    total_profit: int | None = None        # 1인 이익 × 인원
    status: str = "산출 불가"              # 확정 | 추정 | 산출 불가
    assumed: list[str] = Field(default_factory=list)
    target_margin_rate: float | None = None
    max_supply_for_target: int | None = None
    scenarios: list[dict] = Field(default_factory=list)
    direct: int | None = None              # 구매비용 합계
    admin: int | None = None               # 일반관리비 (구매비용 × 비율)
    profit: int | None = None              # 이윤 ((구매비용 + 관리비) × 비율)
    unit_price: int | None = None          # 우리 단가 (VAT 별도)
    admin_rate: float = ADMIN_RATE
    profit_rate: float = PROFIT_RATE
    fit: dict | None = None                # {'ok', 'ours', 'ceiling', 'vat', 'room'}
    per: str = "1인"                       # 단가계약이면 '1개' (2026-11-29)
    notes: list[str] = Field(default_factory=list)


def _norm(v) -> tuple[int | None, str]:
    if v is None:
        return None, "미확인"
    if isinstance(v, dict):
        amt = v.get("amount")
        return (int(amt) if amt is not None else None), (v.get("basis") or ("입력값" if amt is not None else "미확인"))
    return int(v), "입력값"


def analyze(req: BidRequirement, inputs: dict | None = None, proxy_candidates: list[Candidate] | None = None,
            mall_build_total: int | None = None, *, admin_rate: float | None = None,
            target_margin_rate: float | None = None) -> CostAnalysis:
    """inputs: {항목: 원 | {"amount": 원, "basis": "견적"|"계약"|"가정"}} — 금액은 VAT 별도(공급가액).
    admin_rate: 일반관리비 비율 (구매비용 기준, 기본 10%). target_margin_rate: 이윤율 ((구매비용 + 관리비) 기준, 기본 5%).
    inputs['admin_overhead'] 에 금액을 주면 비율 대신 그 금액을 관리비로 쓴다."""
    inputs = dict(inputs or {})
    ar = ADMIN_RATE if admin_rate is None else admin_rate
    pr = PROFIT_RATE if target_margin_rate is None else target_margin_rate
    b = req.budget_per_person
    net = (round(b / 1.1) if req.vat_included else b) if b else None
    if mall_build_total is not None and req.headcount:
        inputs["mall_build"] = {"amount": round(mall_build_total / req.headcount),
                                "basis": f"고정비 {mall_build_total:,}원 ÷ {req.headcount:,}명"}
    lines = []
    for key, label in COMPONENTS:
        amt, basis = _norm(inputs.get(key))
        lines.append(CostLine(key=key, label=label, amount=amt, basis=basis))
    known = sum(l.amount for l in lines if l.amount is not None)
    unknown = [l.label for l in lines if l.amount is None]
    assumed = [l.label for l in lines if l.amount is not None and l.basis == "가정"]
    direct = known if not unknown else None
    admin_amt, admin_basis = _norm(inputs.get("admin_overhead"))
    if direct is not None:
        admin = admin_amt if admin_amt is not None else round(direct * ar)
        profit = round((direct + admin) * pr)
        unit = direct + admin + profit
    else:
        admin = profit = unit = None
    lines.append(CostLine(key="admin_overhead", label=f"일반관리비 (구매비용 × {ar:.0%})" if admin_amt is None else "일반관리비",
                          amount=admin, basis="회사 기준" if admin_amt is None else admin_basis))
    lines.append(CostLine(key="profit", label=f"이윤 ((구매비용 + 관리비) × {pr:.0%})", amount=profit, basis="회사 기준"))

    fit = residual = margin = total = None
    if unit is not None and net:
        ours, ceiling = (round(unit * 1.1), b) if req.vat_included else (unit, b)
        fit = {"ok": ours <= ceiling, "ours": ours, "ceiling": ceiling, "room": ceiling - ours,
               "vat": "포함" if req.vat_included else "별도" if req.vat_included is False else "미확인"}
        bid = min(unit, net)
        residual = bid - direct                              # 관리비·이윤 몫 (투찰 단가 − 구매비용)
        margin = round(residual / bid, 4) if bid else None
        total = residual * req.headcount if req.headcount else None
    status = "산출 불가" if residual is None else (
        "확정" if all(l.basis in CONFIRMED or l.basis.startswith("고정비") for l in lines if l.key in dict(COMPONENTS))
        else "추정")

    max_supply = None
    if net:
        others = [l for l in lines if l.key in dict(COMPONENTS) and l.key != "supply"]
        if all(l.amount is not None for l in others):          # 적합하려면 매입가는 얼마 이하
            max_supply = int(net / (1 + ar) / (1 + pr)) - sum(l.amount for l in others)

    # 2026-11-29 (GPT 검토): 설명은 '공급가액(VAT 제외) 기준'인데 차액은 VAT 포함 예산 − 공개 판매가로 계산하던 불일치.
    # 이제 둘 다 VAT 별도 공급가액으로 맞춘다 — 공개 판매가는 소비자 표시가(VAT 포함)라 ÷1.1 로 환산해 비교한다.
    # VAT 기준을 모르면(공고에 없음) 예산·판매가를 그대로 견주고 그렇다고 적는다. 면세 품목은 환산 없이 보도록 안내한다.
    scenarios = []
    for c in proxy_candidates or []:
        if c.observed_price is None or not b:
            continue
        if req.vat_included is None:
            supply_ex, budget_cmp, basis = c.observed_price, b, "VAT 기준 미확인 — 예산·판매가 그대로 비교"
        else:
            supply_ex, budget_cmp = round(c.observed_price / 1.1), net
            basis = "공개 판매가(VAT 포함 표시) ÷1.1 · 예산 공급가액 기준"
        gap = budget_cmp - supply_ex
        scenarios.append({
            "candidate": c.name, "assumed_supply": c.observed_price, "supply_ex_vat": supply_ex,
            "budget_compared": budget_cmp, "basis": basis,
            "gap_before_other_costs": gap,
            "verdict": ("추가 비용 전에도 예산 초과 — B2B 견적 없이는 실행 가능성 입증 불가" if gap < 0
                        else "차액은 확정 수익이 아님 — 포장·창고·택배·운영비 확인 전"),
        })
    unit_contract = any("단가계약" in n for n in req.notes)
    per, who = ("1개", "개") if unit_contract else ("1인", "명")

    notes = []
    if req.vat_included and b:
        notes.append(f"{per} 예산 {b:,}원은 VAT 포함 — 비용·이익·상품 차액은 모두 공급가액 {net:,}원 기준으로 계산합니다 (항목 금액도 VAT 별도로 넣어 주세요).")
    elif req.vat_included is False and b:
        notes.append(f"{per} 예산 {b:,}원은 VAT 별도(공급가액) — 비용·이익·상품 차액은 이 금액 기준입니다.")
    elif req.vat_included is None and b:
        notes.append(f"VAT 기준이 공고에서 확인되지 않아 {per} 예산 전체를 공급가액으로 보고 계산했습니다 — VAT 포함이면 이익이 약 9% 줄어듭니다.")
    if scenarios and req.vat_included is not None:
        notes.append("공개 판매가는 소비자 표시가(VAT 포함)로 보고 ÷1.1 해서 견줬어요 — 면세 품목(천일염 등 미가공 농수산물일 수 있음)은 "
                     "판매처·공급사에 과세 여부를 확인해 주세요.")
    if assumed:
        notes.append("가정값 포함: " + ", ".join(assumed) + " — 협력사 견적·계약으로 바꾸기 전까지 이익은 추정입니다.")
    notes.append(f"회사 기준(내부 분석용 · 제안서에 넣지 않음): 관리비 = 구매비용 × {ar:.0%}, 이윤 = (구매비용 + 관리비) × {pr:.0%}, "
                 "우리 단가 = 구매비용 + 관리비 + 이윤 ≤ 예산이면 적합" + (" — VAT 포함 예산이라 우리 단가에 VAT 10%를 붙여 견줘요." if req.vat_included else "."))
    if req.min_online_price and b:
        notes.append(f"온라인가 {req.min_online_price:,}원 이상은 '상품 가치' 조건이며 매입가 의무가 아니므로 "
                     f"{b - req.min_online_price:,}원을 이익으로 확정하지 않습니다.")
    if req.headcount and req.categories and unit_contract:
        notes.append(f"{req.headcount:,}개는 추정 수량입니다 — 분할 발주라 전량 발주가 보장되지 않아요.")
    elif req.headcount and req.categories:
        n = sum(x.count for x in req.categories)
        notes.append(f"{req.headcount:,}명은 전체 {n}종 선택에 대한 예정 인원입니다. 상품별 주문량은 미확인으로 두며 "
                     f"{req.headcount:,}÷{n} 균등 수량을 적용하지 않습니다.")
    if req.vat_included is not None:
        notes.append("VAT " + ("포함" if req.vat_included else "별도") + " 기준 — 견적별 VAT 기준을 반드시 명시받고 세무 처리는 별도 확인합니다.")
    return CostAnalysis(budget_per_person=b, vat_included=req.vat_included, net_budget=net, lines=lines, known_total=known,
                        unknown=unknown, residual=residual, margin_rate=margin, total_profit=total, status=status,
                        assumed=assumed, target_margin_rate=target_margin_rate, max_supply_for_target=max_supply,
                        scenarios=scenarios, notes=notes, per=per, direct=direct, admin=admin, profit=profit,
                        unit_price=unit, admin_rate=ar, profit_rate=pr, fit=fit)
