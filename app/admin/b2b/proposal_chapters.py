"""trendguide 제안서 템플릿에서 가져온 장 (2026-11-28 사용자 자료 — trendguide 01~06 유형별 템플릿).

기본 제안서(proposal.build)에 없는 장을 양식(proposal_forms)이 요청할 때만 만든다.
정직성 규칙은 proposal.py 와 같다 — 공고·회사 정보로 채우고, 모르는 값은 '[확인 필요: …]'.
절차·원칙 문장은 제안사가 지킬 약속이며 사실(실적·인증·수치)을 지어내지 않는다.

도형은 proposal_deck.layout_of 규칙을 따른다:
  '일정' 표 → 타임라인, '단계' 표 → 원형 3단계/카드 흐름/굽이치는 타임라인, '항목' 2열 표 → 항목:값,
  '머리말: 설명' 목록 2·5·6개 → 번호 카드, 4개 → 2×2 아이콘 카드, 3개 → 원형 아이콘,
  BRANCH_HEAD 표 → 분기도(새 도형, trendguide 자료의 '위 상자 → 두 갈래').
"""

from __future__ import annotations

from app.admin.b2b.models import BidRequirement, Evaluation
from app.admin.b2b.proposal import Element, Mode, Section, _todo, won

BRANCH_HEAD = ["상황", "경우", "조치"]     # 분기도 — 첫 줄 '상황'이 위 상자, 줄마다 갈래 하나 (2~3개)
REF = "@"                                   # 표 칸의 '@장id' 는 양식 정리(arrange) 뒤 그 장의 제목으로 바뀐다

# 장 id → (기본 제목, 슬라이드 아이콘 낱말) — 아이콘 낱말은 학습한 그림(클립아트) 태그에 있는 말로
CHAPTERS: dict[str, tuple[str, list[str]]] = {
    "org": ("수행조직과 승인 체계", ["사람", "비즈니스", "건물", "팀"]),
    "evidence": ("실적과 제출 증빙", ["문서", "체크리스트", "서류", "클립보드"]),
    "settlement": ("정산과 사업 종료", ["결제", "돈", "계산대", "카드"]),
    "docmap": ("제출 문서 연결표", ["문서", "서류", "클립보드", "체크리스트"]),
    "eval_evidence": ("평가항목별 제안과 증빙", ["차트", "분석", "데이터", "체크"]),
    "review_flow": ("요구사항 검토와 상품 확정", ["체크리스트", "검색", "분석", "체크"]),
    "change": ("사양·납기 변경 승인", ["문서", "체크", "연필", "클립보드"]),
    "timeline": ("수행 일정", ["일정", "체크리스트", "시계"]),
    "budget_rule": ("예산 조건과 비교 원칙", ["돈", "동전", "저울", "균형"]),
    "price_evidence": ("비교가격 증빙 양식", ["가격", "문서", "카드", "결제"]),
    "alternatives": ("구성 대안과 선택 기준", ["아이디어", "상자", "선물", "전구"]),
    "extra_cost": ("추가 비용과 정산 조건", ["계산대", "돈", "결제", "동전"]),
    "journey": ("직원의 선물 이용 과정", ["모바일", "휴대폰", "앱", "쇼핑"]),
    "touchpoints": ("직원과 운영자의 업무 연결", ["연결", "사람", "상담원", "고객"]),
    "choice_report": ("선택 완료 현황 보고", ["차트", "데이터", "분석", "모니터"]),
    "stockout": ("선택 쏠림과 품절 대응", ["재고", "선반", "상자", "경보"]),
    "privacy": ("개인정보와 이용 기록 관리", ["보안", "자물쇠", "방패", "비밀번호"]),
    "logistics_terms": ("도착 기한과 물류 조건", ["물류", "트럭", "운송", "배송"]),
    "backward": ("도착일 역산 공정표", ["일정", "트럭", "시계", "배송"]),
    "ship_steps": ("출고 전후의 확인 단계", ["바코드", "상자", "체크리스트", "출고"]),
    "late_risk": ("기한 내 도착 위험 대응", ["경보", "트럭", "신속", "안전"]),
    "exception_report": ("배송 예외 보고서 견본", ["문서", "택배", "클립보드", "배송"]),
    "quality_items": ("상품별 품질 확인 항목", ["체크리스트", "식료품", "검색", "안전"]),
    "quality_steps": ("품질 확인의 네 단계", ["체크", "검색", "안전", "체크리스트"]),
    "sample_log": ("샘플 확인 기록 양식", ["클립보드", "문서", "연필", "체크"]),
    "nonconform": ("검수 부적합 처리", ["금지", "경고", "안전", "상자"]),
    "packaging": ("상품 보호 포장 구성", ["포장", "상자", "박스", "선물"]),
    "supplier_docs": ("공급사 품질 자료 확인", ["인증", "문서", "공장", "서류"]),
    "gift_direction": ("기념품 선정 방향", ["선물", "아이디어", "상자"]),
    "package": ("기념품 패키지 구성", ["선물", "상자", "포장", "박스"]),
    "branding": ("로고·문구 적용 명세", ["연필", "문서", "아이디어", "화면"]),
    "design_flow": ("디자인 승인과 제작 절차", ["아이디어", "공장", "체크", "연필"]),
    "make_schedule": ("맞춤 제작 일정", ["일정", "공장", "시계", "체크리스트"]),
}


def ref(sid: str) -> str:
    return REF + sid


def build(ids: list[str], req: BidRequirement, evals: list[Evaluation], *, profile: dict, mode: Mode) -> list[Section]:
    """요청한 장만 만든다. 제목은 '1. …' 로 두고 양식 정리(arrange)가 번호를 다시 매긴다."""
    c = _Ctx(req, evals, profile, mode)
    out = []
    for sid in ids:
        fn = getattr(c, sid, None)
        if fn is None or sid not in CHAPTERS:
            continue
        out.append(Section(id=sid, title=f"1. {CHAPTERS[sid][0]}", elements=fn()))
    return out


class _Ctx:
    def __init__(self, req: BidRequirement, evals: list[Evaluation], pf: dict, mode: Mode):
        self.req, self.evals, self.pf, self.mode = req, evals, pf, mode
        self.ship = f"{req.delivery_business_days}영업일" if req.delivery_business_days else "[확인 필요: 배송 기한]"
        self.ex = f"{req.exchange_business_days}영업일" if req.exchange_business_days else "[확인 필요: 교환 기한]"
        self.setup = f"{req.setup_days}일" if req.setup_days else "[확인 필요: 구축 기한]"
        self.vat = "VAT 포함" if req.vat_included else "VAT 별도" if req.vat_included is False else "[확인 필요: VAT 기준]"
        self.cats = [x.name for x in req.categories]
        self.food = any(k in n for n in self.cats for k in ("식품", "농", "수산", "축산", "건강"))

    # ── 공통 (모든 trendguide 유형의 뒤쪽 장) ──────────────────
    def org(self):
        pm = _todo(self.pf.get("contact_name"), "총괄 담당자")
        rows = [
            ["사업 총괄(PM)", "계약·일정 관리, 발주기관 보고 창구", "변경·대체 상품 승인 요청", pm],
            ["상품 소싱", "후보 검증, 공급사 견적·확약 관리", "공급사 선정 (내부 승인)", "[확인 필요: 담당자]"],
            ["물류·배송", "출고 계획, 송장 회신·도착 확인", "출고 일정 조정 보고", "[확인 필요: 담당자]"],
            ["고객응대(CS)", "직원 문의·교환 접수와 처리 기록", "교환·재발송 결정", _todo((self.pf.get("capabilities") or {}).get("cs"), "CS 담당")],
            ["정산·증빙", "지급 수량 확정, 정산 자료 작성", "정산서 제출", "[확인 필요: 담당자]"],
        ]
        return [Element(kind="table", headers=["업무", "역할", "승인 권한", "담당"], rows=rows),
                Element(kind="callout", tone="info", text="업무별 담당자와 승인 권한은 계약 전에 확정해 발주기관과 공유합니다.")]

    def evidence(self):
        track = self.pf.get("track_record") or []
        rows = [
            ["유사 사업 수행 실적", f"실적 {len(track)}건 (계약서·완료 확인서)" if track else "[확인 필요: 실제 실적만 기재]",
             "준비됨" if track else "[확인 필요]"],
            ["사업자 등록", "사업자등록증 사본", "준비됨" if not str(self.pf.get("business_no", "[")).startswith("[") else "[확인 필요]"],
            ["공급사 확약", "품목별 공급 확약서·견적서", "[확인 필요: 공급사 회신 후]"],
            ["온라인 판매가 증빙", "동일 옵션 판매 화면 캡처(관측일 표기)", "[확인 필요: 제출 시점 캡처]"],
            ["품질·인증 자료", "해당 상품의 유효한 인증·시험 자료", "[확인 필요: 품목 확정 후]"],
        ]
        return [Element(kind="table", headers=["증빙 항목", "제출 자료", "상태"], rows=rows),
                Element(kind="callout", tone="info", text="실제로 확인 가능한 자료만 등록하며, 없는 실적·인증은 적지 않습니다.")]

    def settlement(self):
        return [Element(kind="table", headers=["단계", "기준", "증빙"], rows=[
            ["지급 수량 확정", "선택 마감 후 실제 지급 수량", "선택·주문 내역"],
            ["정산 기준 적용", _todo(self.req.settlement, "정산 기준"), "정산서"],
            ["정산 자료 제출", "배송 완료·교환 처리 반영", "배송 완료 내역"],
            ["사업 종료", "개인정보 파기·결과 보고", "파기 확인서"],
        ]), Element(kind="callout", tone="info", text="계약에서 정한 정산 기준과 증빙 범위를 그대로 적용합니다.")]

    def docmap(self):
        rows = [
            ["사업 이해·제안 개요", ref("summary"), "제안서 본문", "[확인 필요: 쪽수]"],
            ["요구사항 대응", ref("compliance"), "요구사항 대응표", "[확인 필요: 쪽수]"],
            ["상품 구성", ref("products"), "공급 확약서·판매가 증빙", "[확인 필요: 쪽수]"],
            ["배송·교환", ref("delivery"), "배송 계약·출고 계획", "[확인 필요: 쪽수]"],
            ["가격", ref("price"), "가격 제안서(별도 봉투 시 해당 없음)", "[확인 필요: 쪽수]"],
            ["수행 실적", ref("evidence"), "실적 증명서", "[확인 필요: 쪽수]"],
        ]
        return [Element(kind="table", headers=["평가·요구 항목", "제안서 장", "증빙 문서", "쪽수"], rows=rows),
                Element(kind="callout", tone="info", text="제출본에서는 확정 자료의 문서번호·쪽수를 입력합니다.")]

    # ── 01 평가항목 대응형 ────────────────────────────────────
    def eval_evidence(self):
        rows = [
            ["사업 이해도", "[확인 필요: 배점]", "사업 조건·직원 선택권 보장 방안", ref("understanding")],
            ["상품 구성·품질", "[확인 필요: 배점]", "조건 충족 후보 복수 확보, 확약분만 등재", ref("products")],
            ["배송·교환 관리", "[확인 필요: 배점]", f"선택일부터 {self.ship} 이내 도착, 교환 {self.ex}", ref("delivery")],
            ["가격 적정성", "[확인 필요: 배점]", f"1인 {won(self.req.budget_per_person)} ({self.vat})", ref("price")],
            ["수행 능력·실적", "[확인 필요: 배점]", "수행조직·실적 증빙", ref("evidence")],
        ]
        return [Element(kind="table", headers=["평가 항목", "배점", "제안 내용", "근거 장"], rows=rows),
                Element(kind="callout", tone="warn", text="평가항목과 배점은 실제 공고의 평가표로 바꿔 제출합니다.")]

    def review_flow(self):
        return [Element(kind="table", headers=["단계", "내용", "결과물"], rows=[
            ["공고 요건 정리", "인원·단가·품목·기한을 항목별로 정리", "요건표"],
            ["후보 검증", "판매가·원산지·배송 조건 대조", "후보 판정표"],
            ["공급사 확약", "수량·출고 마감·대체 상품 확약", "확약서"],
            ["상품 확정", "발주기관 검토 의견 반영 후 확정", "확정 목록"],
        ])]

    def change(self):
        return [Element(kind="table", headers=BRANCH_HEAD, rows=[
            ["사양·납기 변경 요청 접수", "계약 범위 안의 변경", "가격·납기 영향을 검토해 발주기관 승인 후 반영, 변경 기록 보관"],
            ["사양·납기 변경 요청 접수", "계약 범위를 넘는 변경", "변경 계약·추가 비용을 협의하고 승인 전에는 진행하지 않음"],
        ]), Element(kind="callout", tone="info", text="변경 내용은 계약 조건과 대조하고, 승인 문서를 정산 증빙에 함께 남깁니다.")]

    def timeline(self):
        d = self.req.setup_days
        return [Element(kind="table", headers=["일정", "작업", "산출물"], rows=[
            ["D+0", "계약·착수 회의, 명단·배송 정책 수령", "착수 보고"],
            [f"D+{d}" if d else "[확인 필요: 오픈일]", "상품 확정·선택몰 오픈", "오픈 보고"],
            ["선택 마감", "주문 확정·공급사 발주", "주문 내역"],
            [f"마감+{self.req.delivery_business_days}영업일" if self.req.delivery_business_days else "[확인 필요: 도착 기한]",
             "배송 완료·교환 처리", "배송 완료 보고"],
            ["종료", "정산·개인정보 파기", "정산서·파기 확인서"],
        ]), Element(kind="callout", tone="info", text="상대 일정입니다. 실제 행사일과 공고 기한으로 바꿔 확정합니다.")]

    # ── 02 예산·가치 비교형 ───────────────────────────────────
    def budget_rule(self):
        r = self.req
        n = f"{r.headcount:,}명" if r.headcount else "[확인 필요: 인원]"
        return [Element(kind="bullets", items=[
            f"예산 조건: 1인 {won(r.budget_per_person)} ({self.vat}), {n}, 예정 총액 {won(r.computed_total())}.",
            "비교 단위: 원/세트로 맞추고 VAT·선물 포장·기본 배송 포함 여부를 같은 기준으로 표시합니다.",
            "비교 원칙: 제안단가와 관측 소매가는 서로 다른 값으로 관리하고, 같은 구성·같은 조건끼리만 비교합니다.",
            "증빙: 관측 소매가는 판매 화면 캡처와 관측일을 함께 제출하며, 유효기간이 지난 값은 다시 확인합니다.",
        ])]

    def price_evidence(self):
        rows = []
        for e in self.evals:
            c = e.candidate
            if e.decision == "EXCLUDED" or c.is_sample or c.source == "market_search_transient":
                continue
            seen = f"{c.observed_price:,}원" if c.observed_price else "[확인 필요: 관측가]"
            rows.append([c.name, won(self.req.budget_per_person), seen, str(c.observed_date) if c.observed_date else "[확인 필요]",
                         "[확인 필요: 판매 화면 캡처]" if self.mode == "external" else (c.supplier or "-")])
            if len(rows) >= 6:
                break
        if not rows:
            rows = [[f"[확인 필요: 후보 {i}]", won(self.req.budget_per_person), "[확인 필요: 관측가]", "[확인 필요]",
                     "[확인 필요: 판매 화면 캡처]"] for i in (1, 2, 3)]
        return [Element(kind="table", headers=["후보 상품", "제안단가", "관측 소매가", "관측일", "증빙"], rows=rows),
                Element(kind="callout", tone="warn", text="관측 소매가는 시장 최저가가 아니며, 제출 시점에 같은 옵션으로 다시 확인합니다.")]

    def alternatives(self):
        return [Element(kind="bullets", items=[
            "기본안: 공고의 품목 구성을 그대로 따르고 같은 예산 안에서 선물 가치가 높은 상품을 고릅니다.",
            "대안: 품절·가격 변동에 대비해 같은 구성의 동급 이상 상품을 미리 지정합니다 (발주기관 승인 후 사용).",
            "선택 기준: 공고 허용 범위, 직원 선호, 공급 안정성, 배송 기한 충족 순으로 판단합니다.",
        ])]

    def extra_cost(self):
        return [Element(kind="table", headers=["비용 항목", "단가 포함", "비고"], rows=[
            ["상품·선물 포장", "포함", "공급사 견적 기준"],
            ["기본 배송(국내 개별 주소)", "포함", f"선택일부터 {self.ship} 이내"],
            ["도서산간 추가 배송", "포함 원칙", "[확인 필요: 공급사 견적]"],
            ["교환 회수·재발송", "포함 원칙", "단순 변심 기준은 [확인 필요: 발주기관 협의]"],
            ["선택몰 구축·운영", "포함", "운영 기간 [확인 필요]"],
        ]), Element(kind="callout", tone="info", text="불명확한 비용은 견적 단계에서 확정하고, 단가 밖 청구는 하지 않는 것을 원칙으로 합니다.")]

    # ── 03 직원 선택 경험형 ───────────────────────────────────
    def journey(self):
        return [Element(kind="table", headers=["단계", "직원 행동", "운영 확인"], rows=[
            ["안내 수신", "문자·메일로 선택몰 안내 받음", "발송 대상·문구 승인"],
            ["본인 인증", "사번·휴대폰으로 입장", "명부 대조·중복 방지"],
            ["상품 선택", "1인 1개 선택", "재고·선택 현황 점검"],
            ["배송지 입력", "마감 전 변경 가능", "주소 오류 점검"],
            ["수령·교환", "도착 후 교환 신청", f"교환 {self.ex} 이내 처리"],
        ]), Element(kind="callout", tone="info", text="제공 가능한 기능만 계약 범위에 넣고, 시안이 아닌 실제 지원 여부를 확인합니다.")]

    def touchpoints(self):
        return [Element(kind="table", headers=["접점", "직원", "운영자", "확인 사항"], rows=[
            ["안내", "안내 확인", "대상자 명단 발송", "발송 성공·실패 건"],
            ["선택", "상품 비교·선택", "재고·쏠림 점검", "품목별 선택 수"],
            ["배송", "배송지 확인", "주문 전달·송장 회신", "미출고 건"],
            ["교환·문의", "교환 신청·문의", "접수·처리 기록", "처리 기한 준수"],
        ])]

    def choice_report(self):
        return [Element(kind="table", headers=["보고 항목", "주기", "내용"], rows=[
            ["선택 완료율", "매일", "대상 인원 대비 누적 선택 인원"],
            ["미선택자", "마감 전", "미선택자 수와 독려 안내 계획"],
            ["품목별 선택 수량", "매일", "확보 수량 대비 소진율"],
            ["배송 현황", "출고 후 매일", "출고·도착·지연 건"],
            ["교환·문의", "주간", "유형별 건수와 처리 결과"],
        ])]

    def stockout(self):
        return [Element(kind="table", headers=BRANCH_HEAD, rows=[
            ["특정 상품 선택 쏠림 감지", "추가 확보 가능", "공급사 추가 확약 후 수량을 늘리고 발주기관에 보고"],
            ["특정 상품 선택 쏠림 감지", "추가 확보 곤란", "미리 승인받은 대체 상품을 열고 해당 직원에게 안내"],
        ]), Element(kind="callout", tone="info", text="직원에게 제공할 대안은 사전에 발주기관 승인을 받습니다.")]

    def privacy(self):
        return [Element(kind="table", headers=["항목", "기준"], rows=[
            ["수집 항목", "[확인 필요: 발주기관 제공 범위 — 예) 사번·이름·연락처·배송지]"],
            ["이용 목적", "본인 인증·선물 배송·교환 처리"],
            ["위탁 범위", "배송 공급사에 배송 정보만 전달 [확인 필요: 위탁 계약]"],
            ["보유 기간", "[확인 필요: 계약 조건]"],
            ["파기", "사업 종료 후 파기하고 파기 확인서 제출"],
            ["접근 통제", "담당자 계정 분리, 접속 기록 보관"],
        ])]

    # ── 04 납기·배송 관리형 ───────────────────────────────────
    def logistics_terms(self):
        r = self.req
        return [Element(kind="table", headers=["항목", "조건"], rows=[
            ["도착 기한", f"선택일부터 {self.ship} 이내"],
            ["배송 범위", "국내 개별 주소 [확인 필요: 해외·특수 지역]"],
            ["예정 물량", f"{r.headcount:,}개 (1인 1개)" if r.headcount else "[확인 필요: 물량]"],
            ["교환", f"접수일부터 {self.ex} 이내"],
            ["온도대", "[확인 필요: 냉장·냉동 여부]" if self.food else "상온"],
            ["포장", "선물 포장 포함, 파손 방지 완충"],
        ])]

    def backward(self):
        n = self.req.delivery_business_days
        rows = ([[f"D-{n + 3}", "주문 확정·공급사 발주", "발주서"], [f"D-{n + 1}", "포장·출고 준비 점검", "출고 계획"],
                 [f"D-{n}", "출고·송장 회신", "송장 목록"], ["D-1", "미도착 건 점검·대체 출고", "예외 보고"],
                 ["D", "목표 도착일 — 도착 확인", "도착 보고"]] if n else
                [["[확인 필요: 목표 도착일]", "배송 기한 확인 후 역산", "공정표"]])
        return [Element(kind="table", headers=["일정", "작업", "확인"], rows=rows),
                Element(kind="callout", tone="info", text="D는 목표 도착일입니다. 실제 기한·지역·온도대로 다시 산정합니다.")]

    def ship_steps(self):
        return [Element(kind="table", headers=["단계", "확인 내용", "기록"], rows=[
            ["출고 전 대조", "주문 수량·사양·주소", "출고 대조표"],
            ["포장 검수", "선물 포장·완충 상태", "검수 기록"],
            ["송장 회신", "공급사별 송장 등록", "송장 목록"],
            ["도착 확인", "배송 완료·미도착 건 추적", "도착 보고"],
        ])]

    def late_risk(self):
        return [Element(kind="table", headers=BRANCH_HEAD, rows=[
            ["미출고·집하 지연 감지", "기한 내 회복 가능", "추가 작업·출고편 확인, 변경 일정을 기록해 보고"],
            ["미출고·집하 지연 감지", "기한 내 회복 곤란", "영향 대상과 대안을 보고하고 승인 후 대체 조치"],
        ]), Element(kind="callout", tone="info", text="발주기관 보고와 승인 지점을 미리 정해 두고, 임의로 기한을 바꾸지 않습니다.")]

    def exception_report(self):
        return [Element(kind="table", headers=["유형", "내용", "조치", "보고 시점"], rows=[
            ["주소 불명", "주소 오류·수취인 부재", "직원 확인 후 재발송", "확인 당일"],
            ["파손", "포장·상품 파손", "회수 후 재발송", "접수 당일"],
            ["지연", "기한 내 도착 곤란", "대체 출고·일정 보고", "감지 즉시"],
            ["수취 거부", "직원 수령 거부", "사유 확인 후 처리 협의", "확인 당일"],
        ]), Element(kind="callout", tone="info", text="견본 양식입니다. 실제 보고 항목은 발주기관과 협의해 정합니다.")]

    # ── 05 품질·검수 증빙형 ───────────────────────────────────
    def quality_items(self):
        rows = []
        if self.food or not self.cats:
            rows.append(["식품", "원산지·제조일·소비기한·보관 온도", "표시사항·시험성적서 [확인 필요: 해당 품목]"])
        if not self.cats or any(not any(k in n for k in ("식품", "농", "수산", "축산", "건강")) for n in self.cats):
            rows.append(["비식품", "규격·재질·안전 표시·구성품", "KC 등 해당 인증 [확인 필요: 해당 품목]"])
        rows.append(["공통", "선물 포장 상태·수량·사양 일치", "검수 기록"])
        return [Element(kind="table", headers=["구분", "확인 항목", "확인 자료"], rows=rows)]

    def quality_steps(self):
        return [Element(kind="table", headers=["단계", "확인", "기록"], rows=[
            ["사양 확정", "구성·규격·포장 사양 합의", "확정 사양서"],
            ["샘플 확인", "샘플과 사양 대조", "샘플 기록"],
            ["입고 검수", "수량·상태·표시 확인", "입고 검수표"],
            ["출고 검수", "포장·주소·수량 최종 확인", "출고 검수표"],
        ])]

    def sample_log(self):
        names = [e.candidate.name for e in self.evals if e.decision != "EXCLUDED" and not e.candidate.is_sample][:4]
        names = names or [f"[확인 필요: 상품 {i}]" for i in (1, 2, 3)]
        return [Element(kind="table", headers=["샘플 번호", "상품", "확인 항목", "결과", "확정 사양"],
                        rows=[[f"S-{i:02d}", n, "구성·포장·표시", "[작성]", "[작성]"] for i, n in enumerate(names, 1)]),
                Element(kind="callout", tone="info", text="샘플 번호와 확정 납품 사양을 연결해 출고 검수 때 대조합니다.")]

    def nonconform(self):
        return [Element(kind="table", headers=BRANCH_HEAD, rows=[
            ["검수 부적합 발견", "경미 (포장·표시 등)", "재포장·재검수 후 출고, 조치 기록"],
            ["검수 부적합 발견", "중대 (사양·품질)", "출고 보류, 발주기관 보고 후 교체·대체 승인"],
        ]), Element(kind="callout", tone="info", text="부적합품의 출고 여부를 임의로 판단하지 않습니다.")]

    def packaging(self):
        return [Element(kind="bullets", items=[
            "내포장: 상품 고정과 오염 방지를 위한 개별 포장.",
            "완충: 이동 중 파손을 막는 완충재 (식품은 보냉재 [확인 필요: 온도대]).",
            "선물 상자: 기관 행사에 맞는 선물 상자와 안내 카드.",
            "외박스: 송장 부착·적재용 외박스, 파손 주의 표시.",
        ]), Element(kind="callout", tone="info", text="포장 구조 개념입니다. 실제 크기·재질·강도는 최종 사양으로 확정합니다.")]

    def supplier_docs(self):
        rows = [["사업자 등록", "공급사 사업자등록증", "계약 기간 유효"]]
        if self.food or not self.cats:
            rows.append(["식품 영업 신고", "제조·판매 영업 신고증", "해당 사업장"])
            rows.append(["위생 인증", "HACCP 등 [확인 필요: 해당 시]", "해당 상품·사업장"])
        rows += [["시험·검사 성적", "해당 상품 시험성적서", "발급일·대상 상품 확인"],
                 ["원산지 증빙", "원산지 표시·증빙 자료", "해당 상품"],
                 ["보험", "제조물책임보험 [확인 필요]", "계약 기간 유효"]]
        return [Element(kind="table", headers=["자료", "확인 내용", "유효 범위"], rows=rows),
                Element(kind="callout", tone="info", text="인증은 해당 상품·사업장의 유효 범위로 확인하며, 받지 않은 자료를 받은 것처럼 적지 않습니다.")]

    # ── 06 기념품·패키지 제안형 ───────────────────────────────
    def gift_direction(self):
        return [Element(kind="bullets", items=[
            "행사 목적: 창립·근속·명절 등 행사 성격과 전달할 메시지, 기관 브랜드 사용 기준을 먼저 확인합니다.",
            "직원 이용 조건: 사용 장소와 휴대성, 보관·관리 편의, 선택권·비식품 대안 필요 여부를 함께 봅니다.",
        ])]

    def package(self):
        return [Element(kind="bullets", items=[
            "본품: 공고 품목 구성에 맞춘 선물 본품 [확인 필요: 최종 품목].",
            "패키지: 선물 상자·띠지 등 기관 행사에 맞는 포장.",
            "브랜딩: 기관 로고·행사 문구 적용 (승인된 시안만 사용).",
            "동봉물: 메시지 카드·사용 안내문.",
        ]), Element(kind="callout", tone="info", text="레이어별 역할을 설명하는 개념이며, 실물 사진이나 최종 디자인이 아닙니다.")]

    def branding(self):
        return [Element(kind="table", headers=["적용 위치", "방식", "내용", "확인"], rows=[
            ["선물 상자", "인쇄 [확인 필요: 방식]", "기관 로고·행사명", "시안 승인"],
            ["본품", "각인·인쇄 [해당 시]", "[확인 필요: 문구]", "샘플 확인"],
            ["메시지 카드", "인쇄", "기관 인사말 [확인 필요]", "문구 승인"],
        ]), Element(kind="callout", tone="warn", text="[확인 필요: 발주기관 로고 원본 파일과 사용 기준]")]

    def design_flow(self):
        return [Element(kind="table", headers=["단계", "내용", "승인"], rows=[
            ["시안 제작", "로고·문구 적용 시안", "발주기관 검토"],
            ["시안 확정", "수정 반영·최종 시안", "서면 승인"],
            ["샘플 확인", "실물 샘플 제작·확인", "샘플 승인"],
            ["본 생산", "승인 사양으로 생산·검수", "출고 승인"],
        ]), Element(kind="callout", tone="info", text="승인 뒤 변경하면 일정·비용 영향을 다시 확인합니다.")]

    def make_schedule(self):
        return [Element(kind="table", headers=["일정", "작업", "산출물"], rows=[
            ["착수", "요구사항·로고 파일 수령", "착수 보고"],
            ["시안", "시안 제작·확정", "확정 시안"],
            ["샘플", "샘플 제작·승인", "샘플 승인서"],
            ["생산", "본 생산·검수", "검수 기록"],
            ["납품", "포장·배송", "납품 확인서"],
        ]), Element(kind="callout", tone="info", text="인쇄·각인·해외 생산 여부에 따라 기간을 다시 산정합니다 [확인 필요: 제작 기간].")]
