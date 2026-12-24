"""공급사별 견적 요청서(RFQ) 초안 — 발송하지 않는다 (내부 검토본)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from app.admin.b2b.models import BidRequirement, Evaluation

COMMON = [
    "상품비·선물포장·개별배송·도서산간 추가비를 구분하고 포함 항목·VAT 기준을 명시해 주세요.",
    "주문 전달 후 {d}영업일 이내 국내 개별 주소 배송 완료 가능 여부와 제외 지역, 마감 시각, 배송 지연 처리 조건을 알려 주세요.",
    "하자 접수 후 {x}영업일 이내 교환 배송 완료와 반송·재배송 비용 부담 조건을 확인해 주세요.",
    "견적 적용 시작일·종료일, 가격 변경 조건, 재확인 필요 시점, 계절/품절 대체 상품 조건을 명시해 주세요.",
    "상품명·모델·구성·용량이 일치하는 온라인 판매 경로와 가격 확인 자료를 제공해 주세요. 온라인 최저가는 당사가 별도로 검증합니다.",
    "계약 전 샘플 검수와 상세정보 사용 허용 범위, 주문 자료 전달 방식과 송장 회신 방식을 알려 주세요.",
]


def drafts(req: BidRequirement, evals: list[Evaluation], include_excluded: bool = False) -> list[dict]:
    by_sup: dict[str, list[Evaluation]] = defaultdict(list)
    for e in evals:
        if e.decision == "EXCLUDED" and not include_excluded:
            continue
        by_sup[e.candidate.supplier].append(e)
    out = []
    scale = f"전체 예정 인원 {req.headcount:,}명은 과거 사업의 참고 규모이며 당사 확보 주문이 아닙니다. " if req.headcount else ""
    for sup, es in by_sup.items():
        items = [{"name": e.candidate.name, "option": e.candidate.option,
                  "questions": sorted({c.question for c in e.unknown if c.question})} for e in es]
        common = [q.format(d=req.delivery_business_days or "지정", x=req.exchange_business_days or "지정") for q in COMMON]
        body = (f"{sup} 담당자님께,\n\n"
                f"아래 후보 상품에 대해 조건별 공급 가능 여부와 견적을 확인하고자 합니다. "
                f"{scale}상품별 선택 수량은 미정이므로 최소주문량과 수량별 단가 구간, 예상 확보 가능 물량, "
                f"선택 비중 변동 시 대응 조건을 요청드립니다.\n")
        out.append({"supplier": sup, "items": items, "common": common, "body": body,
                    "status": "초안 — 발송 전 검토 필요 (자동 발송 없음)"})
    return out


# ── 판매자 찾기 후보 한 곳에 보낼 견적 요청서 (2026-12-24) ──────────────────
def company(profile: dict) -> dict:
    """회사 프로필에서 요청서에 쓸 값만. '[…]' 로 비워 둔 칸은 없는 것으로 본다."""
    def val(k):
        v = profile.get(k)
        return v if isinstance(v, str) and v and not v.startswith("[") else None

    return {"name": val("company_name"), "contact_name": val("contact_name"), "phone": val("contact_phone"),
            "email": val("contact_email")}


def _reply_by(deadline: str | None, today: date) -> date:
    """공고 마감 3일 전까지. 그날이 지났거나 마감을 모르면 짧게 잡는다."""
    try:
        d = date.fromisoformat(str(deadline or "")[:10]) - timedelta(days=3)
    except ValueError:
        return today + timedelta(days=5)
    return d if d > today else today + timedelta(days=2)


def seller_request(seller: dict, terms: dict, *, bid: dict | None = None, company: dict | None = None,
                   today: date | None = None) -> dict:
    """견적 요청서 글. 우리가 '사는 쪽'임을 밝히고, 우리 예산은 넣지 않는다(내부 판단용). 발송하지 않는다."""
    today = today or date.today()
    company = company or {}
    me = company.get("name") or "[확인 필요: 우리 회사명]"
    who = company.get("contact_name") or "[확인 필요: 담당자]"
    tel = company.get("phone") or "[확인 필요: 연락처]"
    mail = company.get("email") or "[확인 필요: 이메일]"
    item = terms.get("item") or "[확인 필요: 품목]"
    storage = terms.get("storage")
    ct = seller.get("contact") or {}
    to = f"{seller['name']} {ct['name']} 담당자님" if ct.get("name") else f"{seller['name']} 담당자님"
    reply_by = _reply_by((bid or {}).get("deadline"), today)
    asks = [
        "이 품목을 직접 공급하실 수 있는지, 가능한 규격과 원산지",
        "수량별 단가와 최소 주문 수량 (부가세 과세·면세 여부, 포함 항목)",
        "하루 또는 한 번에 공급할 수 있는 수량",
        "납품 지역까지 배송 방법과 배송비, 주문 뒤 도착까지 걸리는 날",
        "보관 온도와 소비기한" + (f" ({storage} 기준)" if storage else " (냉장·냉동·실온 가운데 무엇인지)"),
        "하자가 있을 때 교환·환불 조건",
        "결제 조건과 세금계산서 또는 계산서 발행 방법",
        "사업자등록증과 영업 신고·허가 서류, 견적 유효기간",
    ]
    text = "\n".join([
        "견 적 요 청 서",
        "",
        f"수신: {to}",
        f"발신: {me} · {who} · {tel} · {mail}",
        f"일자: {today.isoformat()}",
        f"건명: {item} 견적 요청",
        "",
        "1. 요청 내용",
        "   - 이번 건은 당사가 귀사의 상품을 직접 구매하려는 요청입니다.",
        *([f"   - 준비 중인 사업: {bid['title']}"] if bid and bid.get("title") else []),
        f"   - 품목: {item}",
        f"   - 수량: {terms.get('quantity') or '미정. 수량별 단가로 알려 주세요'}",
        f"   - 납품 지역: {terms.get('region') or '미정'}",
        f"   - 납기: {terms.get('due') or '미정. 가능한 날짜를 알려 주세요'}",
        *([f"   - 보관: {storage}"] if storage else []),
        *([f"   - 참고: {terms['note']}"] if terms.get("note") else []),
        "",
        "2. 알려 주실 내용",
        *[f"   {i}) {q}" for i, q in enumerate(asks, 1)],
        "",
        f"3. 회신 기한: {reply_by.isoformat()} 까지",
        "",
        "본 요청서는 견적 확인용이며 발주가 아닙니다. 수량과 단가는 계약할 때 따로 확정합니다.",
        "감사합니다.",
    ])
    return {"title": f"{seller['name']} 견적 요청서", "text": text, "reply_by": reply_by.isoformat(),
            "status": "초안. 보내기 전에 확인해 주세요 (자동 발송 없음)",
            "todo": [t.strip("[]").removeprefix("확인 필요: ") for t in (me, who, tel, mail, item) if t.startswith("[")]}
