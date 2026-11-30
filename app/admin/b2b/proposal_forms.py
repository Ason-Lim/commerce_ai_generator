"""제안서 양식 — 색 템플릿(proposal_templates)과 따로 고르는 '장 구성' (2026-11-27 사용자 요청).

색 템플릿은 색·표지 모양·애니메이션만 바꾼다. 양식은 어떤 장을 어떤 순서·이름으로 넣을지와
표지 뒤 보조 장(한눈에 보는 제안 · 시장 동향 · 목차)을 넣을지를 정한다.

* 발표형      — 지금까지의 구성 (발표·설명회용)
* 공공 제출형  — 공공기관 제안서 목차 순서(개요 → 평가 항목 대조 → 수행 방안 → 관리 → 가격 → 제안사), 표 중심, 모션 없음
* 조달 단가형  — 기념품 단가계약용. 단가·품목·납품 조건을 앞에, 폐쇄몰·전략 장은 뺀다
* 요약형      — 핵심 6개 장만, 슬라이드는 장마다 1쪽

내부용 부록(internal_only)은 어느 양식이든 맨 뒤에 그대로 둔다. 같은 장 구성이 HTML 슬라이드·PPTX·PDF·Word·HWPX 에 똑같이 들어간다.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field


class Form(BaseModel):
    id: str
    name: str
    description: str = ""
    order: list[str] | None = None          # 장 id 순서 (None 이면 만든 순서 그대로)
    keep_others: bool = True                # order 에 없는 장을 뒤에 붙일지 (False 면 뺀다)
    titles: dict[str, str] = Field(default_factory=dict)   # 장 이름 바꾸기 {장 id: 새 이름}
    glance: bool = True                     # '한눈에 보는 제안' 수치판
    market: bool = True                     # '임직원 선물 조달 동향' 장
    toc: bool = True                        # 목차 장
    motion: bool = True                     # False 면 색 템플릿과 관계없이 애니메이션 끔
    max_pages: int | None = None            # 슬라이드: 장마다 최대 쪽 수 (넘는 '계속' 쪽은 뺀다)
    aliases: list[str] = Field(default_factory=list)
    extra: list[str] = Field(default_factory=list)   # proposal_chapters 에서 더 만들 장 (trendguide 유형)
    template: str | None = None             # 어울리는 색 템플릿 (화면에서 양식을 고르면 같이 바뀜)
    group: str = "기본"                      # 화면 묶음: 기본 · trendguide


FORMS: list[Form] = [
    # 2026-11-28: 공고 성격(설·추석·창립·퇴직 …)에 맞는 trendguide 유형으로 — 콘솔이 성격을 보고 실제 양식을 고른다
    # 2026-11-28 2차 (사용자: '공고 성격 추천·평가항목 대응형이 맞지 않는다'): 성격만 보지 않고 공고 종류를 먼저 본다.
    #   단가계약·수의시담 → 조달 단가형, 제안서 평가 공고 → 평가항목 대응형, 선택몰·위탁운영 → 직원 선택 경험형,
    #   그 밖에는 성격(명절·퇴직·홍보 …)의 추천 양식, 성격도 모르면 발표형. 고른 이유는 콘솔 답에 적는다.
    Form(id="auto", name="자동 추천", aliases=["공고 성격 추천", "성격 추천", "추천 양식", "자동 양식"],
         description="공고 종류(단가계약·제안서 평가·선택몰)와 성격(명절·퇴직·홍보 등)을 보고 어울리는 양식을 고른다"),
    Form(id="presentation", name="발표형", aliases=["발표용"],
         description="지금까지의 구성. 한눈에 보는 제안·시장 동향·전략·평가 대응까지 모두 담은 발표·설명회용"),
    Form(id="public", name="공공 제출형", aliases=["공공제출", "공공 제출용", "공공기관 제출"],
         description="공공기관 제안서 목차 순서(개요 → 평가 항목 대조 → 수행 방안 → 관리 → 가격 → 제안사). 표 중심, 모션 없음",
         order=["summary", "understanding", "evaluation", "strategy", "compliance", "products", "mall", "delivery",
                "operations", "schedule", "risk", "price", "company", "questions"],
         titles={"summary": "제안 개요", "understanding": "사업 이해 및 목표", "evaluation": "평가 항목 대조표",
                 "compliance": "과업 요구사항 대응표", "products": "상품 구성 및 공급 방안", "mall": "폐쇄몰 구축 방안",
                 "delivery": "배송·교환·CS 방안", "operations": "운영 관리 방안", "schedule": "사업 수행 일정",
                 "risk": "품질·사업 관리", "price": "가격 제안", "company": "제안사 일반 현황",
                 "questions": "발주기관 질의 사항"},
         glance=False, market=False, motion=False),
    Form(id="unit_price", name="조달 단가형", aliases=["단가형", "단가계약", "조달 단가"],
         description="기념품 구매 단가계약용. 단가·품목·납품 조건을 앞에 두고 폐쇄몰·전략·운영 장은 뺀다",
         order=["summary", "price", "products", "understanding", "compliance", "delivery", "schedule", "risk",
                "company", "questions"], keep_others=False,
         titles={"summary": "제안 요약", "price": "단가 제안", "products": "품목별 공급 상품", "understanding": "구매 개요",
                 "compliance": "규격·납품 조건 대응", "delivery": "납품·교환", "schedule": "납품 일정",
                 "risk": "품질 보증·하자 처리", "company": "공급사 현황", "questions": "발주기관 확인 사항"},
         market=False, motion=False),
    Form(id="summary", name="요약형", aliases=["요약본", "요약 제안서"],
         description="핵심 6개 장(요약·사업 이해·상품·가격·배송·제안사)만. 슬라이드는 장마다 1쪽",
         order=["summary", "understanding", "products", "price", "delivery", "company"], keep_others=False,
         market=False, toc=False, max_pages=1),
]
# ── trendguide 유형별 양식 (2026-11-28 — 사용자가 준 trendguide 01~06 제안서 템플릿의 장 구성) ──
# 자료의 장 순서를 따르되, 자료에 없는 필수 장(상품·배송·가격·제안사)은 우리 제안서 장으로 채운다.
# 자료의 '수행조직·실적 증빙·정산과 사업 종료'는 모든 유형의 뒤쪽 공통 장.
_TG = dict(group="trendguide", keep_others=False, glance=True, market=False, motion=False)
FORMS += [
    Form(id="tg_eval", name="평가항목 대응형", aliases=["평가 대응형", "평가항목형"], template="tg_eval",
         description="trendguide 01. 평가항목별 제안과 증빙을 앞에 두고, 제출 문서 연결표로 끝나는 공공 평가 대응 구성",
         order=["summary", "understanding", "eval_evidence", "evaluation", "compliance", "products", "review_flow", "org",
                "timeline", "mall", "delivery", "price", "change", "risk", "evidence", "settlement", "company", "docmap"],
         extra=["eval_evidence", "review_flow", "org", "timeline", "change", "evidence", "settlement", "docmap"],
         titles={"understanding": "사업 조건과 제안 범위", "compliance": "요구사항·규격 대응표",
                 "price": "가격 제안과 비용 포함 범위", "timeline": "선물 공급 수행 일정"}, **_TG),
    Form(id="tg_budget", name="예산·가치 비교형", aliases=["예산 비교형", "가치 비교형", "예산형"], template="tg_budget",
         description="trendguide 02. 예산 조건·비교 원칙 → 단가 → 비교가격 증빙 → 구성 대안. 같은 조건끼리 비교하는 가격 중심 구성",
         order=["summary", "budget_rule", "price", "price_evidence", "products", "alternatives", "understanding", "org",
                "timeline", "extra_cost", "delivery", "evidence", "settlement", "company"],
         extra=["budget_rule", "price_evidence", "alternatives", "org", "timeline", "extra_cost", "evidence", "settlement"],
         titles={"price": "후보 구성별 제안단가", "products": "상품 구성과 사용 조건 비교", "understanding": "사업 조건",
                 "timeline": "견적부터 납품까지의 일정"}, **_TG),
    Form(id="tg_choice", name="직원 선택 경험형", aliases=["직원 선택형", "선택 경험형", "선택형"], template="tg_choice",
         description="trendguide 03. 직원의 이용 과정·운영자 업무 연결·선택 현황 보고·품절 대응·개인정보까지 선택몰 운영 중심 구성",
         order=["summary", "understanding", "journey", "touchpoints", "products", "mall", "stockout", "delivery",
                "choice_report", "org", "privacy", "price", "settlement", "company"],
         extra=["journey", "touchpoints", "stockout", "choice_report", "org", "privacy", "settlement"],
         titles={"understanding": "선택형 선물 운영 조건", "products": "직원이 비교할 상품 정보",
                 "mall": "선택몰 준비와 운영 일정", "delivery": "선택 오류와 고객응대"}, **_TG),
    Form(id="tg_delivery", name="납기·배송 관리형", aliases=["납기 배송형", "배송 관리형", "납기형", "배송형"], template="tg_delivery",
         description="trendguide 04. 도착 기한·역산 공정표·출고 확인 단계·지연 대응·예외 보고까지 납기 중심 구성",
         order=["summary", "logistics_terms", "backward", "ship_steps", "delivery", "late_risk", "exception_report",
                "products", "org", "price", "extra_cost", "evidence", "settlement", "company"],
         extra=["logistics_terms", "backward", "ship_steps", "late_risk", "exception_report", "org", "extra_cost",
                "evidence", "settlement"],
         titles={"delivery": "배송·교환 운영", "extra_cost": "포장·배송 견적 포함 범위"}, **_TG),
    Form(id="tg_quality", name="품질·검수 증빙형", aliases=["품질 검수형", "검수 증빙형", "품질형"], template="tg_quality",
         description="trendguide 05. 품질 확인 항목·네 단계·샘플 기록·부적합 처리·포장·공급사 자료까지 검수 증빙 중심 구성",
         order=["summary", "understanding", "quality_items", "quality_steps", "sample_log", "nonconform", "packaging",
                "supplier_docs", "products", "delivery", "org", "timeline", "price", "evidence", "settlement", "company"],
         extra=["quality_items", "quality_steps", "sample_log", "nonconform", "packaging", "supplier_docs", "org",
                "timeline", "evidence", "settlement"],
         titles={"timeline": "샘플 승인부터 출고 검수까지"}, **_TG),
    Form(id="tg_package", name="기념품·패키지 제안형", aliases=["기념품 패키지형", "패키지 제안형", "기념품형", "패키지형"],
         template="tg_package",
         description="trendguide 06. 선정 방향·패키지 구성·로고 적용·디자인 승인·맞춤 제작 일정까지 기념품 제작 중심 구성",
         order=["summary", "understanding", "gift_direction", "products", "package", "branding", "design_flow",
                "make_schedule", "change", "org", "price", "delivery", "settlement", "company"],
         extra=["gift_direction", "package", "branding", "design_flow", "make_schedule", "change", "org", "settlement"],
         titles={"products": "후보 품목 비교", "change": "맞춤 제작 변경 관리", "price": "맞춤 제작 가격과 납품 명세"}, **_TG),
]
DEFAULT_ID = "auto"


def list_all() -> list[Form]:
    return list(FORMS)


def get(fid: str | None) -> Form:
    """양식(제안 특징). 'auto'(자동 추천)는 여기서는 발표형 (콘솔은 resolve()·recommend() 로 공고에 맞는 양식을 고른다).
    2026-11-28 제안 특징 여러 개 ('unit_price,tg_delivery') → 하나로 합친 Form (수치판·동향은 하나라도 켜면, 움직임은 모두 켤 때만)."""
    if fid and ("," in fid or ":" in fid):
        fs = [get(x) for x in fid.split(",") if x.strip() and x.strip() != "auto" and ":" not in x]
        if fs:
            pages = [f.max_pages for f in fs if f.max_pages]
            return fs[0].model_copy(update={
                "id": ",".join(f.id for f in fs), "name": " + ".join(f.name for f in fs),
                "glance": any(f.glance for f in fs), "market": any(f.market for f in fs), "motion": all(f.motion for f in fs),
                "max_pages": min(pages) if pages else None, "extra": list(dict.fromkeys(x for f in fs for x in f.extra))})
    f = next((f for f in FORMS if f.id == fid), None)
    return f if f and f.id != "auto" else next(f for f in FORMS if f.id == "presentation")


# 공고 종류 규칙 (위에서부터) — (찾을 말, 양식, 이유)
KIND_RULES: list[tuple[str, str, str]] = [
    (r"단가\s*계약|수의\s*시담|최저\s*가|단가\s*입찰|물품\s*구매\s*단가", "unit_price",
     "단가계약·수의시담 공고라 단가와 납품 조건을 앞에 두는 양식"),
    (r"협상에\s*의한|제안서\s*평가|기술\s*평가|평가\s*항목|정성\s*평가|제안\s*발표|배점", "tg_eval",
     "제안서 평가가 있는 공고라 평가항목별로 대응하는 양식"),
    (r"복지몰|선택형|포인트\s*몰|폐쇄몰|직접\s*선택|골라\s*받|위탁\s*운영", "tg_choice",
     "직원이 직접 고르는 선택몰·위탁운영 공고라 선택 경험 중심 양식"),
]


def recommend(occasion_id: str | None, *texts: str | None) -> tuple[Form, str]:
    """'자동 추천' — (양식, 고른 이유). 공고 종류 → 공고 성격 → 발표형 순서."""
    s = " ".join(t for t in texts if t)[:6000]
    for pat, fid, why in KIND_RULES:
        if re.search(pat, s):
            return get(fid), why
    from app.admin.b2b import proposal_occasions

    o = proposal_occasions.get(occasion_id)
    if o and o.form != "presentation":
        return get(o.form), f"공고 성격 '{o.name}'에 어울리는 양식"
    return get("presentation"), "공고 종류·성격을 특정하지 못해 기본 발표형"


def resolve(fid: str | None, occasion_id: str | None, *texts: str | None) -> Form:
    """'auto' 또는 미지정 → recommend(). 그 밖에는 고른 양식.
    2026-11-28 형식 + 특징 ('presentation,auto,body:gpt') — 'auto' 자리에 추천 특징을 넣는다 (형식과 같으면 하나만)."""
    toks = [x.strip() for x in (fid or "").split(",") if x.strip() and ":" not in x]
    if not toks or toks == ["auto"]:
        return recommend(occasion_id, *texts)[0]
    if "auto" in toks:
        rec = recommend(occasion_id, *texts)[0].id
        toks = [t for t in toks if t != "auto"] + ([rec] if rec not in toks else [])
    return get(",".join(dict.fromkeys(toks)))


def find_in_text(text: str) -> Form | None:
    """'공공 제출형으로 제안서 만들어줘' · '단가형 제안서' 처럼 양식 이름이 들어 있으면 그 양식."""
    s = re.sub(r"\s+", "", text or "")
    for f in sorted(FORMS, key=lambda x: -max(len(n) for n in [x.name, *x.aliases])):
        if any(re.sub(r"\s+", "", n) in s for n in [f.name, *f.aliases]):
            return f
    return None


# 만들 수 있는 장 (발표형 순서) — (장 id, 기본 이름, AI 본문이 있을 때만 생기는 장인지)
CHAPTERS: list[tuple[str, str, bool]] = [
    ("summary", "제안 요약", False), ("understanding", "사업 이해", False), ("strategy", "추진 전략", True),
    ("evaluation", "평가 항목별 대응·차별화", True), ("compliance", "요구사항 대응표", False),
    ("products", "상품 구성안", False), ("mall", "폐쇄몰 구축·운영", False), ("delivery", "배송·교환·CS", False),
    ("operations", "운영 방안", True), ("schedule", "수행 일정", True), ("price", "가격 제안", False),
    ("risk", "품질·리스크 관리", False), ("questions", "발주기관 확인 사항", True), ("company", "제안사 소개", False),
]


def outline(f: Form) -> list[dict]:
    """양식의 장 목록 (템플릿 화면 표시용). ai_only: AI 본문으로 만들 때만 생기는 장."""
    from app.admin.b2b.proposal_chapters import CHAPTERS as EXTRA

    base = {i: (t, a) for i, t, a in CHAPTERS} | {i: (EXTRA[i][0], False) for i in f.extra if i in EXTRA}
    ids = [i for i, _, _ in CHAPTERS]
    if f.order is not None:
        ids = [i for i in f.order if i in base] + ([i for i in ids if i not in f.order] if f.keep_others else [])
    return [{"id": i, "title": f.titles.get(i, base[i][0]), "ai_only": base[i][1]} for i in ids]


WHEN = {"presentation": "설명회·발표", "public": "공공기관 서면 제출 (표 중심·움직임 없음)", "unit_price": "단가계약·수의시담",
        "summary": "짧게 낼 때 (장마다 1쪽)", "tg_eval": "제안서 평가(배점) 공고", "tg_budget": "가격 경쟁이 중요할 때",
        "tg_choice": "복지몰·선택형 선물", "tg_delivery": "명절처럼 기한이 중요할 때", "tg_quality": "식품·품질 요구가 클 때",
        "tg_package": "로고 인쇄·맞춤 제작", "auto": "공고 종류를 보고 자동으로"}


def public(f: Form) -> dict:
    from app.admin.b2b import proposal_outline

    return {"id": f.id, "name": f.name, "description": f.description, "outline": outline(f), "group": f.group,
            "when": WHEN.get(f.id, ""), "adds": [t for _, t, _ in proposal_outline.FEATURES.get(f.id, [])],   # 2026-11-28 제안 특징 — 더해지는 장
            "template": f.template, "glance": f.glance, "market": f.market, "toc": f.toc, "motion": f.motion,
            "max_pages": f.max_pages}


def arrange(sections: list, form: Form | str | None) -> list:
    """장 순서·선택·이름을 양식대로 바꾸고 장 번호를 다시 매긴다. 내부용 부록은 맨 뒤에 그대로."""
    f = form if isinstance(form, Form) else get(form)
    body = [s for s in sections if not s.internal_only and s.id != "occasion"]
    apx = [s for s in sections if s.internal_only]
    occ = [s for s in sections if s.id == "occasion"]     # 2026-11-28 공고 성격 콘셉트 장 — 어느 양식이든 요약 다음
    if f.order is not None:
        by_id = {s.id: s for s in body}
        picked = [by_id[i] for i in f.order if i in by_id]
        rest = [s for s in body if s.id not in f.order] if f.keep_others else []
        body = picked + rest
    if occ:
        at = next((i + 1 for i, s in enumerate(body) if s.id == "summary"), 0)
        body = body[:at] + occ + body[at:]
    out = []
    n = 0
    for s in body:
        title = s.title
        if s.id in f.titles:
            title = re.sub(r"^(\d+\.\s*)?.*$", lambda m: (m.group(1) or "1. ") + f.titles[s.id], title)
        if re.match(r"\d+\.\s", title):
            n += 1
            title = re.sub(r"^\d+\.\s*", f"{n}. ", title)
        out.append(s.model_copy(update={"title": title}))
    # '@장id' 칸 → 그 장의 최종 제목 (trendguide 제출 문서 연결표·평가항목 표). 없는 장은 그 줄을 뺀다
    names = {s.id: re.sub(r"^\d+\.\s*", "", s.title) for s in out}
    final = []
    for s in out:
        if any(c.startswith("@") for e in s.elements for r in e.rows for c in r):
            els = []
            for e in s.elements:
                rows = [[names.get(c[1:], "") if c.startswith("@") else c for c in r] for r in e.rows
                        if all(not c.startswith("@") or c[1:] in names for c in r)]
                els.append(e.model_copy(update={"rows": rows}))
            s = s.model_copy(update={"elements": els})
        final.append(s)
    return final + apx
