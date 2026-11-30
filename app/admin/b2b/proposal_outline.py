"""공고 성격별 목차 + 제안 특징 (2026-11-28 사용자 요청).

- 목차는 템플릿(공고 성격) 12종에 맞춘다 — 사용자가 준 trendguide 목차 12장(설·추석·임직원 … 지역상생)의 장 제목·설명 그대로.
  각 장은 시스템이 만드는 장(요약·사업 이해·상품·가격 … · trendguide 장 라이브러리)을 묶어서 채운다.
- '양식'은 '제안 특징'으로 바뀐다 — 여러 개를 고를 수 있고, 고른 특징의 특징적인 장이 목차에 더해진다
  (예: 조달 단가형 → '단가 제안' 장이 2번째에, 납기·배송 관리형 → 도착일 역산 공정표·출고 확인·지연 대응·배송 예외 보고).
- 목차는 제안서 작성자가 고칠 수 있다 (장 이름·설명·순서·빼기·새 장) — 콘솔 내부 검토의 '목차 편집'.
- 본문 색: 템플릿마다 trendguide 본문 템플릿(84장)의 바탕색·주색 (BODY).
"""

from __future__ import annotations

import copy
import re

# 목차 머리말·부제·장 (제목, 설명, 채울 장 id들) — trendguide 목차 12장 (2026-11-28 사용자 자료)
_STD_LAST = ["org", "evidence", "price", "settlement", "company"]
TOC: dict[str, dict] = {
    "seollal": dict(heading="목차", subtitle="설 명절 임직원 선물세트", chapters=[
        ("사업 이해와 제안 개요", "대상·예산·명절 일정·요구사항", ["summary", "understanding", "compliance"]),
        ("선물세트 구성", "상품별 규격·구성·가격 근거", ["occasion", "products"]),
        ("선물 포장과 인사말", "보자기·상자·새해 메시지", ["packaging"]),
        ("명절 배송 계획", "물량 확보·출고 마감·개별 배송", ["backward", "delivery"]),
        ("품질과 고객응대", "검수·교환·배송 사고 대응", ["risk", "late_risk"]),
        ("수행 계획과 가격", "수행 역량·조직·일정·견적·정산", ["org", "price", "settlement", "company"])]),
    "chuseok": dict(heading="목차", subtitle="추석 명절 선물세트", chapters=[
        ("사업 이해와 제안 방향", "대상·예산·추석 전 도착 조건", ["summary", "understanding", "compliance"]),
        ("상품 구성과 선정 근거", "품목·원산지·규격·비교가격", ["occasion", "products", "price_evidence"]),
        ("신선도와 포장 관리", "보관 조건·검수·보호 포장", ["quality_items", "packaging"]),
        ("수급과 명절 배송", "확보 물량·분할 출고·지역별 납기", ["backward", "delivery"]),
        ("교환과 비상 대응", "품절·파손·지연·고객응대", ["stockout", "late_risk", "risk"]),
        ("수행 역량과 가격 제안", "조직·실적·일정·견적·정산", _STD_LAST)]),
    "general": dict(heading="제안 구성", subtitle="임직원 기념품", chapters=[
        ("사업 이해", "행사 목적·대상·요구조건", ["summary", "understanding", "compliance"]),
        ("기념품 라인업", "품목·사양·선정 이유", ["occasion", "products"]),
        ("구성 비교", "사용성·가격·공급 조건", ["alternatives"]),
        ("브랜드 적용", "로고·문구·도안 승인", ["branding"]),
        ("제작과 포장", "샘플·양산·포장 사양", ["design_flow", "packaging"]),
        ("납품과 검수", "배부·배송·완료 확인", ["delivery", "ship_steps"]),
        ("품질과 사후관리", "하자·교환·고객응대", ["risk"]),
        ("수행 계획·견적", "역량·조직·일정·정산", ["org", "price", "settlement", "company"])]),
    "anniversary": dict(heading="CONTENTS", subtitle="창립기념일 기념품 공급 제안", chapters=[
        ("행사의 의미와 제안 방향", "기념 목적·대상·운영 조건", ["summary", "occasion", "understanding", "compliance"]),
        ("기념품 구성과 선정 근거", "상품·사용성·비교가격", ["products", "price_evidence"]),
        ("기관 브랜드와 메시지", "로고·기념 문구·승인 도안", ["branding", "design_flow"]),
        ("제작과 품질 관리", "샘플 승인·양산·출고 검수", ["sample_log", "quality_steps"]),
        ("행사일 납품과 배부", "납기 역산·포장·수령 방식", ["backward", "delivery"]),
        ("수행 역량과 가격", "실적·조직·일정·견적·정산", _STD_LAST)]),
    "retirement": dict(heading="목차", subtitle="퇴직자 감사 선물", chapters=[
        ("제안 취지와 사업 이해", "대상·예산·퇴직 행사 일정", ["summary", "occasion", "understanding", "compliance"]),
        ("감사 선물 구성", "품목·규격·선정 이유", ["products"]),
        ("개인별 메시지와 포장", "성명·문구·각인 확인", ["branding", "packaging"]),
        ("제작과 전달 일정", "샘플·승인·행사일 납품", ["make_schedule", "delivery"]),
        ("품질과 사후관리", "검수·오각인·하자 교환", ["quality_items", "risk"]),
        ("수행 계획과 가격", "실적·담당 조직·견적·정산", _STD_LAST)]),
    "birthday": dict(heading="목차", subtitle="임직원 생일 선물 운영", chapters=[
        ("사업 이해와 운영 기준", "대상·예산·월별 지급 방식", ["summary", "occasion", "understanding", "compliance"]),
        ("생일 선물 구성", "선택지·규격·비교가격", ["products", "price_evidence"]),
        ("안내와 선택 운영", "대상 확인·신청·미선택 안내", ["journey", "touchpoints"]),
        ("월별 발송과 메시지", "발송일·주소 확인·축하 카드", ["delivery"]),
        ("고객응대와 정보 관리", "배송 문의·교환·접근 권한", ["risk", "privacy"]),
        ("수행 역량과 비용", "조직·일정·단가·월별 정산", ["org", "timeline", "price", "settlement", "company"])]),
    "newcomer": dict(heading="목차", subtitle="새로운 시작을 위한 웰컴키트", chapters=[
        ("사업 이해", "입사·임용 대상과 지급 기준", ["summary", "occasion", "understanding", "compliance"]),
        ("키트 구성", "품목·사용성·선정 근거", ["products"]),
        ("기관 브랜드 적용", "로고·환영 문구·안내물", ["branding"]),
        ("제작·품질 확인", "샘플·구성 검수·승인", ["sample_log", "quality_steps"]),
        ("입사일 전달", "개별·집합 납품과 재고 운영", ["delivery"]),
        ("수행 계획·가격", "역량·담당 조직·일정·정산", ["org", "timeline", "price", "settlement", "company"])]),
    "promo": dict(heading="제안 구성", subtitle="홍보용 기념품 제작·공급", chapters=[
        ("홍보 목적과 배포 대상", "행사·배포 환경·요구조건", ["summary", "occasion", "understanding", "compliance"]),
        ("기념품 선정과 비교", "사용 상황·규격·예산", ["products", "alternatives"]),
        ("로고와 제작 사양", "인쇄 위치·색상·승인 도안", ["branding", "design_flow"]),
        ("샘플과 양산 관리", "교정·승인·공정 일정", ["sample_log", "make_schedule"]),
        ("검수와 배포 계획", "수량·포장·행사장 납품", ["ship_steps", "delivery"]),
        ("사후관리와 변경 대응", "하자·추가 제작·잔여 재고", ["risk", "change"]),
        ("수행 역량과 견적", "조직·실적·일정·가격·정산", _STD_LAST)]),
    "longservice": dict(heading="목차", subtitle="장기근속 기념 선물", chapters=[
        ("사업 이해와 대상 기준", "근속 구간·지급 인원·예산", ["summary", "occasion", "understanding", "compliance"]),
        ("구간별 선물 구성", "품목·규격·차등 구성", ["products"]),
        ("기념 문구와 개인화", "성명·근속연수·각인 승인", ["branding"]),
        ("제작과 전달 계획", "샘플·납기·개별 포장", ["make_schedule", "delivery"]),
        ("품질과 교환 관리", "구성·각인 검수·하자 대응", ["quality_items", "risk"]),
        ("수행 역량과 가격", "실적·조직·일정·견적·정산", _STD_LAST)]),
    "award": dict(heading="목차", subtitle="우수직원 포상 기념품", chapters=[
        ("포상 목적과 사업 이해", "대상·등급·행사 일정", ["summary", "occasion", "understanding", "compliance"]),
        ("포상품 구성", "품목·규격·가격 근거", ["products", "price_evidence"]),
        ("각인과 증정 패키지", "성명·수상 문구·도안 승인", ["branding", "package"]),
        ("제작·품질·검수", "샘플 확인·수량·각인 대조", ["sample_log", "quality_steps"]),
        ("시상식 납품과 대응", "행사장 전달·긴급 변경·교환", ["delivery", "late_risk"]),
        ("수행 역량과 견적", "실적·조직·일정·정산", _STD_LAST)]),
    "client": dict(heading="제안 구성", subtitle="고객·거래처 감사 선물", chapters=[
        ("사업 이해와 전달 목적", "대상 구분·예산·전달 일정", ["summary", "occasion", "understanding", "compliance"]),
        ("선물 큐레이션", "품목·규격·선정 근거", ["products"]),
        ("감사 메시지와 포장", "기관 문구·카드·패키지", ["packaging", "branding"]),
        ("개별 배송과 정보 관리", "수령 정보·배송·접근 권한", ["delivery", "privacy"]),
        ("품질과 고객응대", "검수·교환·배송 예외", ["risk"]),
        ("수행 계획과 가격", "실적·조직·일정·견적·정산", _STD_LAST)]),
    "sustainable": dict(heading="목차", subtitle="지역상생·친환경 선물", chapters=[
        ("사업 이해와 선정 원칙", "기관 목적·대상·예산", ["summary", "occasion", "understanding", "compliance"]),
        ("지역 공급처와 상품", "생산지·공급사·규격", ["products", "supplier_docs"]),
        ("확인 자료와 비교 기준", "원산지·해당 인증·가격 근거", ["price_evidence", "quality_items"]),
        ("포장과 납품 계획", "포장 재질·수급·배송", ["packaging", "delivery"]),
        ("품질과 사후관리", "검수·하자·교환·문의", ["risk"]),
        ("수행 역량과 견적", "실적·조직·일정·가격·정산", _STD_LAST)]),
}
_GENERIC = [("사업 이해와 제안 방향", "대상·예산·일정·요구사항", ["summary", "occasion", "understanding", "compliance"]),
            ("선물 구성과 선정 근거", "품목·규격·비교가격", ["products", "price_evidence"]),
            ("포장과 메시지", "포장 사양·카드·문구", ["packaging"]),
            ("배송과 전달 계획", "도착일 역산·출고·개별 배송", ["backward", "delivery"]),
            ("품질과 고객응대", "검수·교환·배송 예외", ["risk"]),
            ("수행 역량과 가격", "실적·조직·일정·견적·정산", _STD_LAST)]
TOC["yearend"] = dict(heading="목차", subtitle="연말·송년 감사 선물", chapters=_GENERIC)
TOC["family"] = dict(heading="목차", subtitle="가정의 달 선물", chapters=_GENERIC)

# 본문 색 — trendguide 본문 템플릿 84장(2026-11-28)의 성격별 바탕색·주색 (표 머리·번호·강조)
BODY: dict[str, tuple[str, str]] = {
    "seollal": ("#FFFBF3", "#274C40"), "chuseok": ("#FAFBFE", "#24365B"), "general": ("#F7F9F9", "#233A44"),
    "anniversary": ("#FFFCF4", "#725A2B"), "retirement": ("#FFF9F1", "#654C3E"), "birthday": ("#FCF8FF", "#684785"),
    "newcomer": ("#F6FBFF", "#285A7C"), "promo": ("#F7FCF9", "#136548"), "longservice": ("#FFFBF5", "#6C543A"),
    "award": ("#F7FBFA", "#245C57"), "client": ("#FFF9FA", "#7A283A"), "sustainable": ("#F9FCF4", "#34644D"),
    "yearend": ("#FBF8F4", "#6A3B2E"), "family": ("#FFF9F6", "#7A4B5C"),
}
BODY_INK, BODY_MUTED = "#21372F", "#596B61"

# 제안 특징 → 더해지는 특징적인 장 (장 id, 장 이름, 설명). pos="front": 목차 2번째에 (단가가 앞에 와야 하는 조달 단가형)
FEATURES: dict[str, list[tuple[str, str, str]]] = {
    # 제안서 형식 (하나만) — 문서 모양. 발표형·요약형은 장을 더하지 않고, 공공 제출형은 요구사항 대응표를 따로 세운다
    "presentation": [],
    "public": [("compliance", "과업 요구사항 대응표", "요구사항별 대응과 근거")],
    "unit_price": [("price", "단가 제안", "품목별 단가·포함 비용·정산 기준"), ("compliance", "규격·납품 조건 대응", "규격·수량·납품 조건"),
                   ("risk", "품질 보증·하자 처리", "하자·교환·회수 절차")],
    "summary": [],
    "tg_eval": [("eval_evidence", "평가항목별 제안과 증빙", "배점 항목별 대응과 증빙"), ("evidence", "실적과 제출 증빙", "실적·인증·확약 자료"),
                ("docmap", "제출 문서 연결표", "제출 서류와 제안서 장 연결")],
    "tg_budget": [("budget_rule", "예산 조건과 비교 원칙", "같은 조건끼리 비교하는 원칙"), ("price_evidence", "비교가격 증빙", "관측가·견적·확정 공급가 구분"),
                  ("alternatives", "구성 대안과 선택 기준", "예산별 대안 구성")],
    "tg_choice": [("mall", "선택몰 구축·운영", "선택몰 구축·운영·정산"), ("journey", "직원의 선물 이용 과정", "안내·선택·배송 확인"), ("stockout", "선택 쏠림과 품절 대응", "인기 상품 확보·대체 기준"),
                  ("choice_report", "선택 완료 현황 보고", "선택률·미선택자 관리"), ("privacy", "개인정보와 이용 기록 관리", "수집 범위·접근 권한·파기")],
    "tg_delivery": [("backward", "도착일 역산 공정표", "도착일 기준 거꾸로 짠 일정"), ("ship_steps", "출고 전후의 확인 단계", "구성·포장·송장 확인"),
                    ("late_risk", "기한 내 도착 위험 대응", "지연 징후와 대응"), ("exception_report", "배송 예외 보고서 견본", "미배송·반송 보고")],
    "tg_quality": [("quality_steps", "품질 확인의 네 단계", "입고·샘플·출고·수령 확인"), ("sample_log", "샘플 확인 기록 양식", "샘플 승인 기록"),
                   ("nonconform", "검수 부적합 처리", "부적합 판정·재작업·교환"), ("supplier_docs", "공급사 품질 자료 확인", "인증·시험 성적·원산지")],
    "tg_package": [("gift_direction", "기념품 선정 방향", "목적·대상·사용 상황"), ("package", "기념품 패키지 구성", "구성품·포장·카드"),
                   ("branding", "로고·문구 적용 명세", "인쇄 위치·색·승인 도안"), ("design_flow", "디자인 승인과 제작 절차", "시안·교정·승인"),
                   ("make_schedule", "맞춤 제작 일정", "제작 기간 역산")],
}
FRONT = {"unit_price": {"price"}}       # 목차 앞쪽(2번째)에 오는 특징 장
FORMATS = ("presentation", "public", "summary")   # 2026-11-28 제안서 형식 — 하나만 (나머지는 더할 특징)
BODY_MODES = ("claude", "gpt", "both")            # 본문: Claude 본문(시스템) · GPT 본문(trendguide 본문 템플릿) · 둘 다
# 2026-11-29 장마다 더: ai(AI 로 다른 본문 — 장의 'ai' 요소) · upload(담당자가 고친 PPTX — 장의 'up' 슬라이드)
CHAPTER_MODES = BODY_MODES + ("ai", "upload")


def body_mode_of(form: str | None) -> str:
    """'presentation,tg_delivery,body:gpt' → 'gpt' (없으면 claude)."""
    m = re.search(r"body:(claude|gpt|both)", form or "")
    return m.group(1) if m else "claude"


def features_of(form: str | None) -> list[str]:
    """'unit_price,tg_delivery' → ['unit_price', 'tg_delivery'] ('auto'·빈 값 제외, 모르는 id 제외)."""
    return [f for f in re.split(r"[,\s]+", form or "") if f in FEATURES]


def default_outline(occasion_id: str | None, features: list[str] | None = None, body: str = "claude") -> list[dict]:
    """편집 전 목차 — [{title, desc, ids, kind, gpt, body}] (kind: occasion | feature | custom).
    gpt: 그 장에 넣을 수 있는 GPT 본문(trendguide 본문 템플릿) · body: claude | gpt | both (GPT 본문이 있는 장만 의미)."""
    from app.admin.b2b import proposal_tgbody

    oid = occasion_id if occasion_id in TOC else "general"
    base = TOC[oid]
    feats = [f for f in (features or []) if f in FEATURES]
    pulled = {sid for f in feats for sid, _, _ in FEATURES[f]}
    out = []
    for n, (t, d, ids) in enumerate(base["chapters"], 1):
        keep = [i for i in ids if i not in pulled]
        refs = proposal_tgbody.refs_for(oid, n)
        if keep or refs:
            out.append({"title": t, "desc": d, "ids": keep, "kind": "occasion", "gpt": refs,
                        "body": (body if body in BODY_MODES else "claude") if refs else "claude"})
    front, back, seen = [], [], set()
    for f in feats:
        for sid, t, d in FEATURES[f]:
            if sid in seen:
                continue
            seen.add(sid)
            (front if sid in FRONT.get(f, set()) else back).append({"title": t, "desc": d, "ids": [sid], "kind": "feature", "feature": f})
    if not out:
        return front + back
    last = out[-1:]
    return out[:1] + front + out[1:-1] + back + last


def needed_ids(outline: list[dict]) -> set[str]:
    return {i for ch in outline for i in ch.get("ids") or []}


def clean_outline(items) -> list[dict] | None:
    """콘솔 '목차 편집'에서 받은 목차를 다듬는다 — 제목 없는 줄 빼기, 글자 수 제한, 장 id 는 영문·숫자·_ 만."""
    if not isinstance(items, list):
        return None
    out = []
    for it in items[:30]:
        if not isinstance(it, dict):
            continue
        t = re.sub(r"\s+", " ", str(it.get("title") or "")).strip()[:40]
        if not t:
            continue
        ids = [i for i in (it.get("ids") or []) if isinstance(i, str) and re.fullmatch(r"[a-z_]{2,30}", i)]
        refs = [r for r in (it.get("gpt") or []) if isinstance(r, str) and re.fullmatch(r"[a-z]{3,12}:[1-6]", r)][:3]
        ai = _clean_ai(it.get("ai"))
        up = [r for r in (it.get("up") or []) if isinstance(r, str) and re.fullmatch(r"up:[a-f0-9]{16}:\d{1,2}", r)][:12]
        body = it.get("body") if it.get("body") in CHAPTER_MODES else "claude"
        if (body in ("gpt", "both") and not refs) or (body == "ai" and not ai) or (body == "upload" and not up):
            body = "claude"
        out.append({"title": t, "desc": re.sub(r"\s+", " ", str(it.get("desc") or "")).strip()[:60], "ids": ids[:8],
                    **({"gpt": refs} if refs else {}), "body": body,
                    **({"ai": ai, "ai_note": str(it.get("ai_note") or "")[:200]} if ai else {}),
                    **({"up": up, "up_name": str(it.get("up_name") or "")[:120]} if up else {}),
                    "kind": it.get("kind") if it.get("kind") in ("occasion", "feature", "custom") else ("custom" if not ids else "occasion"),
                    **({"feature": it["feature"]} if isinstance(it.get("feature"), str) else {})})
    return out or None


def _clean_ai(v) -> list[dict]:
    """AI 로 만든 장 본문 요소 — Element 로 읽히는 것만 (최대 5개)."""
    from app.admin.b2b.proposal import Element

    out = []
    for d in (v or [])[:5] if isinstance(v, list) else []:
        try:
            out.append(Element(**d).model_dump())
        except Exception:  # noqa: BLE001
            continue
    return out


def compose(sections: list, outline: list[dict]) -> list:
    """만든 장들을 목차대로 묶는다 — 장마다 Section 하나 (제목 '1. 장 이름', desc 는 목차 설명).
    묶이는 장이 여럿이면 두 번째부터 '■ 원래 장 이름' 소제목을 붙인다. 목차에 없는 장은 빠진다(내부용 부록은 맨 뒤 그대로).
    '@장id' 칸(제출 문서 연결표)은 그 장이 들어간 목차 장 이름으로."""
    from app.admin.b2b.proposal import Element, Section

    body = {s.id: s for s in sections if not s.internal_only}
    apx = [s for s in sections if s.internal_only]
    where: dict[str, str] = {}
    out = []
    for n, ch in enumerate(outline, 1):
        parts = [body[i] for i in ch.get("ids") or [] if i in body]
        for i in ch.get("ids") or []:
            where.setdefault(i, ch["title"])
        els: list = []
        for k, s in enumerate(parts):
            if k:
                els.append(Element(kind="para", text="■ " + re.sub(r"^\d+\.\s*", "", s.title)))
            els.extend(s.elements)
        refs = ch.get("gpt") or []
        mode = ch.get("body") if refs and ch.get("body") in BODY_MODES else "claude"
        if ch.get("body") == "ai" and ch.get("ai"):            # AI 로 다른 본문 — 시스템 본문 대신
            els, mode, refs = [Element(**d) for d in ch["ai"]], "claude", []
        elif ch.get("body") == "upload" and ch.get("up"):      # 담당자가 고친 PPTX 슬라이드만
            refs, mode = list(ch["up"]), "gpt"
        if not els and not (refs and mode != "claude"):
            els = [Element(kind="callout", tone="warn", text=f"[확인 필요: '{ch['title']}' 장 내용 — 제안서 작성자가 채워 주세요]")]
            if ch.get("desc"):
                els.insert(0, Element(kind="bullets", items=[x.strip() for x in re.split(r"[·,]", ch["desc"]) if x.strip()]))
        sid = parts[0].id if parts else f"custom{n}"
        sec = Section(id=sid, title=f"{n}. {ch['title']}", elements=els, desc=ch.get("desc") or "",
                      gpt=list(refs) if mode != "claude" else [], body=mode)
        out.append(sec)
    final = []
    for s in out:
        if any(c.startswith("@") for e in s.elements for r in e.rows for c in r):
            els = []
            for e in s.elements:
                rows = [[where.get(c[1:], "") if c.startswith("@") else c for c in r] for r in e.rows
                        if all(not c.startswith("@") or c[1:] in where for c in r)]
                els.append(e.model_copy(update={"rows": rows}))
            s = s.model_copy(update={"elements": els})
        final.append(s)
    return final + apx


def public_outline(outline: list[dict]) -> list[dict]:
    return copy.deepcopy(outline)
