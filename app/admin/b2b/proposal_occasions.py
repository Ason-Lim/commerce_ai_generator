"""공고 성격별 표지·목차 (2026-11-28 사용자 요청) — 설·추석·임직원 기념품·창립기념일·퇴직자·생일·신규 입사·홍보용 등 12종.

* 표지: 성격마다 도형으로 그린 그림(투명 PNG, 외부 소재 없음)을 표지 그림 자리에 넣고, 부제·한 줄 소개를 성격에 맞게.
  그림은 data/admin/proposal_assets/_occasion/ 에 처음 한 번 그려 두고 HTML 슬라이드·PowerPoint 가 같이 쓴다.
* 목차: 성격마다 어울리는 trendguide 유형(사용자가 준 GPT 제작 템플릿 01~06, proposal_forms 의 tg_*)을 추천하고,
  요약 다음에 '○○ 선물 콘셉트' 장(occasion)을 넣는다. 양식 '공고 성격 추천'(auto)을 고르면 추천 유형으로 만든다.
* 판별: 공고 제목·본문 낱말로 자동. 사람이 고르면 그것을 쓴다.
정직성: 콘셉트 장은 제안사가 지킬 방향·약속이며, 날짜·수량·문구 같은 사실은 '[확인 필요]'로 둔다.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from pydantic import BaseModel, Field


class Occasion(BaseModel):
    id: str
    name: str                      # 화면 이름
    eyebrow: str                   # 표지 영문 머리 (작게)
    subtitle: str                  # 표지 부제 ('… 공급 제안서')
    tagline: str                   # 표지 한 줄 소개
    pattern: str                   # 판별 낱말 (정규식)
    form: str                      # 추천 양식 (trendguide 유형)
    colors: list[str]              # 그림 색 (주색·보조·강조·옅은 색)
    concept_title: str             # 콘셉트 장 제목
    concept: list[str] = Field(default_factory=list)   # '머리말: 설명' 4개 → 2×2 아이콘 카드
    words: list[str] = Field(default_factory=list)     # 콘셉트 장 아이콘 낱말 (학습 그림 태그)
    layout: str = "panel"          # 표지 배치 (LAYOUT)
    base: str = "#1F4E79"          # 표지 바탕·강조 색


OCCASIONS: list[Occasion] = [
    Occasion(id="seollal", name="설 명절", eyebrow="LUNAR NEW YEAR GIFT", subtitle="설 명절 임직원 선물 공급 제안서",
             tagline="새해 인사를 담아, 명절 연휴 전에 정확히 도착하는 설 선물", form="tg_delivery",
             pattern=r"(?<![가-힣])설(?:\s*명절|날|맞이|\s*선물|\s*특별)|구정|새해\s*선물",
             colors=["#B3261E", "#E8B04B", "#7A1712", "#FBEDE6"], concept_title="설 명절 선물 콘셉트",
             concept=["행사 취지: 설 명절을 맞아 임직원에게 감사와 새해 인사를 전하는 선물입니다.",
                      "도착 시점: 귀성 이동 전에 받도록 연휴 시작 전 도착을 목표로 역산 일정을 잡습니다 [확인 필요: 도착 목표일].",
                      "명절 물류: 성수기 택배 집하 마감·물량 제한을 미리 확인하고 출고일을 나눠 지연 위험을 줄입니다.",
                      "명절 포장: 명절 선물 상자·보자기와 새해 인사 카드를 넣습니다 (문구는 발주기관 승인)."],
             words=["선물", "상자", "배송"]),
    Occasion(id="chuseok", name="추석 명절", eyebrow="CHUSEOK GIFT", subtitle="추석 명절 임직원 선물 공급 제안서",
             tagline="풍성한 한가위 인사를, 연휴 전 도착 약속과 함께", form="tg_delivery", pattern=r"추석|한가위",
             colors=["#C4672B", "#F2C14E", "#5C3A1E", "#FBF1E2"], concept_title="추석 명절 선물 콘셉트",
             concept=["행사 취지: 추석 명절을 맞아 임직원과 가족에게 감사를 전하는 선물입니다.",
                      "도착 시점: 연휴 전 수령을 목표로 출고일을 역산합니다 [확인 필요: 도착 목표일].",
                      "신선 품질: 과일·정육 등 신선 품목은 산지 작황과 냉장 배송 조건을 함께 확인합니다.",
                      "명절 포장: 한가위 선물 상자와 인사 카드를 넣습니다 (문구는 발주기관 승인)."],
             words=["선물", "과일", "신선"]),
    Occasion(id="general", name="임직원 기념품", eyebrow="EMPLOYEE GIFT", subtitle="임직원 기념품 공급 제안서",
             tagline="쓰임새와 품질로 고른 임직원 기념품 제안", form="presentation",
             pattern=r"기념품|임직원\s*선물|복지\s*(?:포인트|선물)|선물\s*구매", colors=["#1F4E79", "#4FA3A5", "#14324D", "#EAF2F8"],
             concept_title="임직원 기념품 콘셉트",
             concept=["행사 취지: 임직원 사기 진작과 소속감을 높이는 실용적인 기념품입니다.",
                      "선택 기준: 공고 품목·단가·온라인가 조건을 먼저 충족하고, 직원 만족도가 높은 품목을 고릅니다.",
                      "근거: 평가 항목마다 제안 내용과 증빙 자료를 연결해 제출합니다.",
                      "운영: 배송·교환·문의 응대를 기한 안에 처리하고 결과를 보고합니다."],
             words=["선물", "비즈니스", "체크리스트"]),
    Occasion(id="anniversary", name="창립기념일", eyebrow="ANNIVERSARY", subtitle="창립기념 임직원 선물 공급 제안서",
             tagline="기관의 역사와 자부심을 담은 창립기념 선물", form="tg_package",
             pattern=r"창립|창사|개교|개원|설립\s*\d+\s*주년|\d+\s*주년\s*기념|주년", colors=["#7A5C1E", "#D4AF37", "#3E2F10", "#FAF4E4"],
             concept_title="창립기념 선물 콘셉트",
             concept=["행사 취지: 창립 [확인 필요: 주년]을 기념해 임직원과 함께 성과를 나누는 선물입니다.",
                      "기념성: 기관 로고·창립 연도·기념 문구를 넣어 오래 간직할 수 있게 만듭니다 (시안 승인).",
                      "실용성: 일상에서 쓰는 품목을 골라 기념 문구가 자주 보이게 합니다.",
                      "제작 일정: 각인·인쇄 등 맞춤 제작 기간을 포함해 기념일 전 납품을 목표로 합니다."],
             words=["선물", "비즈니스", "건물"]),
    Occasion(id="retirement", name="퇴직자 선물", eyebrow="WITH GRATITUDE", subtitle="퇴직(정년) 기념 선물 공급 제안서",
             tagline="오랜 헌신에 감사를 전하는 퇴직 기념 선물", form="tg_package", pattern=r"퇴직|정년|은퇴|퇴임",
             colors=["#6B4E71", "#E7A6B8", "#3D2B40", "#F7EEF3"], concept_title="퇴직 기념 선물 콘셉트",
             concept=["행사 취지: 오랜 기간 헌신한 퇴직(정년) 임직원에게 감사를 전하는 선물입니다.",
                      "개인화: 이름·재직 기간·감사 문구 각인 등 한 사람을 위한 선물로 만듭니다 [확인 필요: 각인 정보].",
                      "전달 방식: 퇴임식 현장 전달 또는 자택 배송 중 발주기관 일정에 맞춥니다.",
                      "품격: 고급 포장과 감사 카드를 넣고, 실물 샘플로 품질을 확인합니다."],
             words=["선물", "사람", "고객"]),
    Occasion(id="birthday", name="생일", eyebrow="HAPPY BIRTHDAY", subtitle="임직원 생일 선물 공급 제안서",
             tagline="한 해 내내, 생일마다 제때 도착하는 축하 선물", form="tg_choice", pattern=r"생일|생신|탄신",
             colors=["#E0567A", "#FFC145", "#5B8DEF", "#FFF0F4"], concept_title="생일 선물 콘셉트",
             concept=["행사 취지: 임직원 생일을 축하하며 소속감을 높이는 연중 선물입니다.",
                      "연중 발송: 생일 명부를 기준으로 매월(또는 매주) 나눠 발송하고 발송 일정표를 공유합니다.",
                      "선택권: 몇 가지 상품 중 직원이 고르게 하고, 미선택자는 기본 상품으로 보냅니다.",
                      "개인정보: 생일·연락처는 발송 목적에만 쓰고 사업 종료 후 파기합니다."],
             words=["선물", "모바일", "고객"]),
    Occasion(id="newcomer", name="신규 입사·임용", eyebrow="WELCOME ABOARD", subtitle="신규 입사(임용) 웰컴 키트 공급 제안서",
             tagline="첫날의 설렘을 담은 신규 직원 웰컴 키트", form="tg_package",
             pattern=r"신규\s*(?:입사|임용|채용|직원|교원|공무원)|신입|입사|임용|웰컴\s*키트|새내기",
             colors=["#2E8B57", "#8FD694", "#1B5E3A", "#EEF8F0"], concept_title="신규 입사 웰컴 키트 콘셉트",
             concept=["행사 취지: 신규 입사(임용) 직원을 환영하고 기관에 빨리 적응하도록 돕는 키트입니다.",
                      "구성: 업무에 바로 쓰는 실용품과 기관 소개·환영 메시지를 함께 넣습니다 [확인 필요: 구성 품목].",
                      "전달 시점: 입사(임용)일·교육 일정에 맞춰 차수별로 나눠 납품합니다.",
                      "브랜딩: 기관 로고·환영 문구를 넣은 시안을 승인받아 제작합니다."],
             words=["선물", "상자", "사람"]),
    Occasion(id="promo", name="홍보용 기념품", eyebrow="PROMOTION", subtitle="기관 홍보용 기념품 공급 제안서",
             tagline="기관의 메시지를 오래 남기는 홍보 기념품", form="tg_package", pattern=r"홍보|판촉|캠페인|행사\s*기념품",
             colors=["#0B6E99", "#F25C54", "#0A3D57", "#E8F4FA"], concept_title="홍보 기념품 콘셉트",
             concept=["행사 취지: 기관 정책·캠페인을 알리고 이미지를 높이는 홍보용 기념품입니다.",
                      "노출 효과: 자주 쓰고 오래 남는 품목에 로고·메시지를 잘 보이게 넣습니다.",
                      "단가·수량: 수량 구간별 단가와 인쇄 방식에 따른 비용을 함께 제시합니다 [확인 필요: 수량].",
                      "규격 준수: 공공 홍보물 사용 기준과 친환경 소재 여부를 확인합니다."],
             words=["비즈니스", "화면", "아이디어"]),
    Occasion(id="longservice", name="근속 기념", eyebrow="LONG SERVICE", subtitle="장기근속 기념품 공급 제안서",
             tagline="함께한 시간을 기리는, 품질로 증명하는 근속 기념품", form="tg_quality", pattern=r"근속|장기\s*근속",
             colors=["#8C6D1F", "#C9A227", "#2F3A4A", "#F7F2E3"], concept_title="근속 기념품 콘셉트",
             concept=["행사 취지: 장기근속 임직원의 헌신을 기리는 기념품입니다.",
                      "품질 증빙: 순도·재질·중량 등 품질을 시험성적서·보증서로 확인합니다 [확인 필요: 해당 품목].",
                      "개인화: 이름·근속 연수 각인 등 개인화 사양을 사전에 확정합니다.",
                      "전달: 시상식 일정에 맞춰 개별 포장·명단 대조 후 납품합니다."],
             words=["안전", "체크리스트", "선물"]),
    Occasion(id="yearend", name="연말·송년", eyebrow="SEASON'S GREETINGS", subtitle="연말 임직원 선물 공급 제안서",
             tagline="한 해의 수고에 감사하는, 예산 안에서 가치 높은 연말 선물", form="tg_budget",
             pattern=r"연말|송년|성탄|크리스마스|연말연시|새해맞이", colors=["#1D3557", "#E63946", "#2A9D8F", "#EEF3F8"],
             concept_title="연말 선물 콘셉트",
             concept=["행사 취지: 한 해 동안 수고한 임직원에게 감사를 전하는 연말 선물입니다.",
                      "가치 비교: 같은 예산에서 구성·온라인가를 비교해 체감 가치가 높은 구성을 제안합니다.",
                      "연말 물류: 연말 택배 성수기와 연휴 휴무를 반영해 출고 일정을 잡습니다.",
                      "포장: 연말 분위기의 선물 포장과 감사 카드를 넣습니다 (문구는 발주기관 승인)."],
             words=["선물", "돈", "상자"]),
    Occasion(id="family", name="가정의 달", eyebrow="FAMILY MONTH", subtitle="가정의 달 임직원 선물 공급 제안서",
             tagline="임직원과 가족이 함께 고르는 가정의 달 선물", form="tg_choice", pattern=r"가정의\s*달|어린이날|어버이날|가족\s*사랑",
             colors=["#D9534F", "#F4A259", "#5B8E7D", "#FDF0EC"], concept_title="가정의 달 선물 콘셉트",
             concept=["행사 취지: 가정의 달을 맞아 임직원 가족에게 감사를 전하는 선물입니다.",
                      "선택권: 가족 구성에 맞게 고를 수 있도록 품목 선택형으로 운영합니다.",
                      "도착 시점: 어린이날·어버이날 전에 받도록 마감과 출고일을 정합니다 [확인 필요: 도착 목표일].",
                      "안전: 아동용 상품은 KC 인증 등 안전 기준을 확인합니다."],
             words=["선물", "고객", "모바일"]),
    Occasion(id="award", name="포상·우수직원", eyebrow="EXCELLENCE AWARD", subtitle="우수직원 포상 기념품 공급 제안서",
             tagline="성과를 빛내는 우수직원 포상 기념품", form="tg_package", pattern=r"포상|우수\s*(?:직원|사원|공무원|기관)|시상|표창|모범",
             colors=["#B8860B", "#1F3A5F", "#F5C542", "#F6F1E2"], concept_title="포상 기념품 콘셉트",
             concept=["행사 취지: 우수 성과를 거둔 직원을 격려하고 동기를 높이는 포상 기념품입니다.",
                      "상징성: 상패·트로피 등 상징물과 실용 선물을 함께 구성할 수 있습니다 [확인 필요: 구성].",
                      "개인화: 수상자 이름·부문·연도 각인 정보를 사전에 받아 확정합니다.",
                      "전달: 시상식 일정에 맞춰 현장 납품하고 예비 수량을 준비합니다."],
             words=["선물", "비즈니스", "안전"]),
    # 2026-11-28 GPT 제작 표지 12종에 있던 성격 2개 (Claude 그림은 기념품·새싹 그림을 같이 씀)
    Occasion(id="client", name="고객·거래처 감사", eyebrow="CLIENT APPRECIATION", subtitle="고객·거래처 감사 선물 공급 제안서",
             tagline="신뢰와 협력에 감사의 마음을 담아", form="tg_package",
             pattern=r"고객\s*감사|거래처\s*(?:감사|선물)|협력사\s*(?:감사|선물)|VIP\s*선물|명예\s*고객|감사\s*선물",
             colors=["#7A1F2B", "#D9A15B", "#4A0F18", "#F8EDE9"], concept_title="고객·거래처 감사 선물 콘셉트",
             concept=["행사 취지: 함께해 온 고객·거래처에 신뢰와 협력에 대한 감사를 전하는 선물입니다.",
                      "격식: 받는 분의 직급·관계에 맞는 품격 있는 구성과 포장, 감사 카드를 넣습니다.",
                      "규정 확인: 청탁금지법 등 선물 가액 기준을 확인해 구성합니다 [확인 필요: 대상·가액 기준].",
                      "전달: 수령자 명단·주소를 받아 개별 발송하고 배송 결과를 보고합니다."],
             words=["선물", "고객", "비즈니스"]),
    Occasion(id="sustainable", name="지역상생·친환경", eyebrow="SUSTAINABLE GIFTS", subtitle="지역상생·친환경 선물 공급 제안서",
             tagline="선정 기준과 확인 가능한 근거를 담은 제안", form="tg_quality",
             pattern=r"지역\s*상생|친환경|로컬|ESG|사회적\s*(?:기업|가치|경제)|지역\s*특산|공정\s*무역|탄소|업사이클",
             colors=["#3F6B4F", "#C9B37E", "#244E3C", "#EEF3EC"], concept_title="지역상생·친환경 선물 콘셉트",
             concept=["행사 취지: 지역 생산자와 친환경 상품으로 사회적 가치를 함께 전하는 선물입니다.",
                      "선정 기준: 지역 생산·사회적 기업·친환경 인증 등 기준을 정하고 해당 여부를 근거로 확인합니다.",
                      "근거 자료: 인증서·생산지 증빙을 받은 상품만 넣습니다 [확인 필요: 인증·증빙].",
                      "포장: 재생지·무코팅 등 친환경 포장으로 불필요한 포장재를 줄입니다."],
             words=["식물", "친환경", "상자"]),
]
# 표지 배치·바탕색 — 그림만 다른 게 아니라 성격마다 배치와 색이 다르게 (4가지 배치 × 12색)
#   full  전면 색 바탕 + 흰 글자     panel 오른쪽 색 패널     frame 옅은 바탕 + 금색 액자     band 흰 바탕 + 아래 색 띠
LAYOUT = {
    "seollal": ("full", "#9E1F18"), "chuseok": ("full", "#1F2A44"), "yearend": ("full", "#1D3557"), "award": ("full", "#1F3A5F"),
    "general": ("panel", "#1F4E79"), "promo": ("panel", "#0B6E99"),
    "anniversary": ("frame", "#B08D2E"), "retirement": ("frame", "#6B4E71"), "longservice": ("frame", "#8C6D1F"),
    "birthday": ("band", "#E0567A"), "family": ("band", "#D9534F"), "newcomer": ("band", "#2E8B57"),
    "client": ("panel", "#6E1E2B"), "sustainable": ("band", "#3F6B4F"),
}
# Claude 표지 12종 (2026-11-28 2차: GPT 표지를 참고한 전면 일러스트 — proposal_cover_art). 연말·가정의 달은 도형 표지 그대로.
CLAUDE_IDS = ["seollal", "chuseok", "general", "anniversary", "retirement", "birthday", "newcomer", "promo",
              "longservice", "award", "client", "sustainable"]

# GPT 표지 12종 (2026-11-28 사용자 자료 'trendguide 표지 12' — GPT 가 만든 배경 그림 + 글자 배치)
# 배경: data/admin/proposal_assets/_occasion_gpt/<id>.jpg (git 제외). 글자 자리·색·크기는 원본 PPT 그대로 (1280×720 좌표, 글자 pt).
#   x·y·w: 글 상자 (y = 영문 머리 줄 위), align: 정렬, color: 글자색, size: 제목 pt, meta: 공고번호 줄 위치
GPT = {
    "seollal": dict(x=76, y=130, w=900, align="left", color="#274C40", size=39.75, meta=595),
    "chuseok": dict(x=470, y=130, w=720, align="right", color="#F1E6C9", size=39.75, meta=595),
    "general": dict(x=76, y=95, w=720, align="left", color="#233A44", size=44.25, meta=595),
    "anniversary": dict(x=150, y=85, w=980, align="center", color="#F2E4BC", size=43.5, meta=595),
    "retirement": dict(x=76, y=270, w=1010, align="left", color="#4C4240", size=39.75, meta=630),
    "birthday": dict(x=76, y=95, w=840, align="left", color="#593B76", size=41.25, meta=595),
    "newcomer": dict(x=110, y=35, w=1060, align="center", color="#224E75", size=41.25, meta=370),
    "promo": dict(x=76, y=125, w=850, align="left", color="#FFFFFF", size=42.0, meta=595),
    "longservice": dict(x=480, y=105, w=720, align="right", color="#5A4936", size=41.25, meta=595),
    "award": dict(x=76, y=115, w=920, align="left", color="#F3EEDC", size=41.25, meta=595),
    "client": dict(x=95, y=55, w=1090, align="center", color="#F8EFE6", size=40.5, meta=425),
    "sustainable": dict(x=76, y=190, w=910, align="left", color="#244E3C", size=40.5, meta=595),
}
DARK_LOGO_BG = {"chuseok", "anniversary", "promo", "award", "client"}   # 로고 자리 배경이 어두운 GPT 표지 (밝은 로고)


def gpt_bg(oid: str) -> Path | None:
    try:
        from app.admin.shared.config import data_dir

        p = data_dir() / "proposal_assets" / "_occasion_gpt" / f"{oid}.jpg"
        return p if oid in GPT and p.exists() else None
    except Exception:  # noqa: BLE001
        return None


def claude_bg(oid: str) -> Path | None:
    """Claude 전면 일러스트 표지 (12종). 연말·가정의 달은 None → 도형 표지."""
    if oid not in CLAUDE_IDS:
        return None
    from app.admin.b2b import proposal_cover_art

    r = proposal_cover_art.resolve(oid)
    return r[0] if r else None


def claude_spec(oid: str) -> dict:
    """claude_bg 그림에 맞는 글자 자리 (Magnific 그림이면 SPEC_ART, 코드 그림이면 SPEC)."""
    from app.admin.b2b import proposal_cover_art

    r = proposal_cover_art.resolve(oid)
    return r[1] if r else dict(proposal_cover_art.SPEC[oid])


def styles(oid: str) -> list[str]:
    """이 성격에서 고를 수 있는 표지 디자인 — claude(일러스트 12종 · 연말·가정의 달은 도형 그림) · gpt(배경 그림)."""
    out = ["claude"] if oid in BY_ID else []
    if gpt_bg(oid):
        out.append("gpt")
    return out or ["claude"]


VERSION_LABEL = {"claude": "1안", "gpt": "2안"}    # 2026-11-28 사용자: 'Claude·GPT 를 합쳐 템플릿으로' — 화면에서는 1안·2안


def template_label(oid: str | None, style: str | None = None) -> str:
    """콘솔·파일에 보이는 템플릿 이름 — '설 명절 · 1안' (디자인이 하나뿐이면 이름만)."""
    o = BY_ID.get(oid or "") or BY_ID[DEFAULT_ID]
    av = styles(o.id)
    return o.name if len(av) < 2 else f"{o.name} · {VERSION_LABEL[pick_style(o.id, style)]}"


def pick_style(oid: str, want: str | None) -> str:
    """원하는 디자인이 있으면 그것, 없으면 그 성격의 기본 (Claude 12종이면 claude, 아니면 gpt)."""
    av = styles(oid)
    if want in av:
        return want
    return "claude" if "claude" in av else av[0]


def parse_choice(v: str | None) -> tuple[str | None, str | None]:
    """화면 값 'seollal@gpt' · '@gpt'(자동·GPT) · 'seollal' · ''(자동) → (성격 id, 디자인)."""
    v = (v or "").strip()
    oid, _, style = v.partition("@")
    return (oid if oid in {o.id for o in OCCASIONS} else None), (style if style in ("claude", "gpt") else None)
for _o in OCCASIONS:
    _o.layout, _o.base = LAYOUT[_o.id]
BY_ID = {o.id: o for o in OCCASIONS}
DEFAULT_ID = "general"
DETECT_ORDER = ["seollal", "chuseok", "retirement", "birthday", "newcomer", "longservice", "family", "award",
                "client", "yearend", "anniversary", "sustainable", "promo", "general"]


def _lum(h: str) -> float:
    r, g, b = (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def highlight(o: Occasion) -> str:
    """표지 제목 강조 색 — 전면 색 바탕이면 바탕과 대비가 가장 큰 그림 색(3:1 미만이면 옅은 색), 아니면 바탕색."""
    if o.layout != "full":
        return o.base
    best = max(o.colors[:3], key=lambda c: contrast(c, o.base))
    return best if contrast(best, o.base) >= 3.0 else o.colors[3]


def get(oid: str | None) -> Occasion | None:
    return BY_ID.get(oid or "")


def detect(*texts: str | None) -> Occasion:
    """공고 제목·본문으로 성격을 고른다. 제목을 먼저 보고, 없으면 본문(앞 3,000자). 아무것도 없으면 임직원 기념품."""
    for t in texts:
        t = (t or "")[:3000]
        for oid in DETECT_ORDER:
            if oid != "general" and re.search(BY_ID[oid].pattern, t):
                return BY_ID[oid]
    return BY_ID[DEFAULT_ID]


def find_in_text(text: str) -> Occasion | None:
    """'추석 표지로' · '표지 창립기념일' — 표지·성격을 말했을 때만."""
    if not re.search(r"표지|성격|용도", text or ""):
        return None
    s = re.sub(r"\s+", "", text)
    for o in sorted(OCCASIONS, key=lambda x: -len(x.name)):
        if re.sub(r"\s+", "", o.name) in s or re.sub(r"[·\s]", "", o.name) in re.sub(r"[·]", "", s):
            return o
    for o in OCCASIONS:
        if re.search(o.pattern, text):
            return o
    return None


def public(o: Occasion) -> dict:
    from app.admin.b2b import proposal_forms

    f = proposal_forms.get(o.form)
    return {"id": o.id, "name": o.name, "eyebrow": o.eyebrow, "subtitle": o.subtitle, "tagline": o.tagline,
            "form": f.id, "form_name": f.name, "colors": o.colors, "concept_title": o.concept_title,
            "outline": occasion_outline(o), "styles": styles(o.id), "layout": o.layout,
            "claude_art": o.id in CLAUDE_IDS,       # True: 전면 일러스트 · False: 도형 표지 (연말·가정의 달)
            "versions": [{"style": st, "label": VERSION_LABEL[st] if len(styles(o.id)) > 1 else ""} for st in styles(o.id)],
            "body": list(_body(o.id)), "toc": _toc_titles(o.id)}       # 2026-11-28 템플릿 본문 색 · 기본 목차


def occasion_outline(o: Occasion) -> list[str]:
    """성격별 목차 — 추천 양식의 장 순서에 콘셉트 장을 요약 다음에 넣은 것 (AI 본문으로만 생기는 장은 뺌)."""
    from app.admin.b2b import proposal_forms

    out = [c["title"] for c in proposal_forms.outline(proposal_forms.get(o.form)) if not c["ai_only"]]
    out.insert(1 if out else 0, o.concept_title)
    return out


# ── 표지 그림 (도형으로 그린 투명 PNG) ──────────────────────────
SIZE = 900
_SS = 2       # 2배로 그린 뒤 줄여 가장자리를 부드럽게


def art_path(oid: str) -> Path | None:
    """표지 그림 파일 — 없으면 그린다. 실패하면 None (표지는 기존 그림으로)."""
    o = BY_ID.get(oid)
    if not o:
        return None
    try:
        from app.admin.shared.config import data_dir

        d = data_dir() / "proposal_assets" / "_occasion"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{o.id}_v1.png"
        if not p.exists():
            draw(o).save(p, "PNG", optimize=True)
        return p
    except Exception:  # noqa: BLE001 — 표지 그림은 꾸밈
        return None


def _hex(h: str, a: int = 255) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a


def draw(o: Occasion):
    from PIL import Image, ImageDraw

    n = SIZE * _SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    c = [_hex(x) for x in o.colors]
    k = n / 100            # 0~100 좌표계

    def P(*xy):
        return [v * k for v in xy]

    def circle(cx, cy, r, fill, outline=None, w=0):
        g.ellipse(P(cx - r, cy - r, cx + r, cy + r), fill=fill, outline=outline, width=int(w * k) if w else 0)

    def poly(pts, fill):
        g.polygon([(x * k, y * k) for x, y in pts], fill=fill)

    def rect(x0, y0, x1, y1, fill, r=0):
        g.rounded_rectangle(P(x0, y0, x1, y1), radius=r * k, fill=fill)

    def line(pts, fill, w):
        g.line([(x * k, y * k) for x, y in pts], fill=fill, width=int(w * k), joint="curve")

    soft = (*c[3][:3], 255)
    circle(52, 52, 44, soft)                                  # 바탕 원 (모든 표지 공통)
    getattr(_Motifs, o.id)(circle, poly, rect, line, c)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _star(cx, cy, r, n=5, inner=0.45):
    pts = []
    for i in range(n * 2):
        a = -math.pi / 2 + i * math.pi / n
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


class _Motifs:
    """성격별 그림 — 0~100 좌표, 바탕 원(중심 52,52 반지름 44) 위에. (client·sustainable 은 아래에서 다른 그림을 같이 씀)"""

    @staticmethod
    def seollal(circle, poly, rect, line, c):            # 복주머니 + 매화
        poly([(30, 50), (74, 50), (80, 76), (70, 88), (34, 88), (24, 76)], c[0])
        rect(38, 40, 66, 52, c[0], 4)
        rect(34, 48, 70, 53, c[1], 2)                         # 끈
        circle(52, 37, 5, c[1])
        line([(52, 42), (44, 30)], c[1], 1.6)
        line([(52, 42), (60, 30)], c[1], 1.6)
        for x, y in ((40, 66), (52, 72), (64, 66), (46, 80), (58, 80)):     # 금박 무늬
            circle(x, y, 2.6, c[1])
        for cx, cy, r in ((20, 26, 5), (84, 30, 4), (82, 18, 3)):           # 매화
            for i in range(5):
                a = -math.pi / 2 + i * 2 * math.pi / 5
                circle(cx + r * 0.9 * math.cos(a), cy + r * 0.9 * math.sin(a), r * 0.6, (*c[0][:3], 200))
            circle(cx, cy, r * 0.35, c[1])

    @staticmethod
    def chuseok(circle, poly, rect, line, c):            # 보름달 + 억새 + 송편
        circle(56, 40, 24, c[1])
        circle(62, 34, 6, (*c[3][:3], 120))
        for i, x in enumerate((20, 26, 32, 38)):           # 억새
            line([(x, 92), (x + 4, 60 - i * 3), (x + 10, 50 - i * 4)], c[2], 1.2)
            circle(x + 10, 50 - i * 4, 2.2, c[0])
        for x, col in ((58, c[0]), (70, (*c[1][:3], 255)), (82, (130, 170, 90, 255))):   # 송편
            g = [(x - 7, 82), (x + 7, 82)]
            poly([g[0], (x - 6, 76), (x - 2, 73), (x + 2, 73), (x + 6, 76), g[1]], col)

    @staticmethod
    def general(circle, poly, rect, line, c):             # 선물 상자 + 리본
        rect(26, 46, 78, 86, c[0], 3)
        rect(22, 36, 82, 48, c[2], 3)
        rect(48, 36, 56, 86, c[1])
        circle(44, 30, 8, None, c[1], 2.6)
        circle(60, 30, 8, None, c[1], 2.6)
        circle(52, 34, 3.5, c[1])

    @staticmethod
    def anniversary(circle, poly, rect, line, c):         # 월계관 + 메달
        for deg in list(range(110, 260, 18)) + list(range(-70, 80, 18)):     # 양옆 월계관 (위·아래는 비움)
            a = math.radians(deg)
            circle(52 + 30 * math.cos(a), 54 + 30 * math.sin(a), 4.4, c[0] if deg % 36 else (*c[0][:3], 210))
        circle(52, 52, 20, c[1])
        circle(52, 52, 15, c[3])
        poly(_star(52, 52, 11), c[1])
        rect(40, 74, 64, 82, c[2], 2)

    @staticmethod
    def retirement(circle, poly, rect, line, c):          # 꽃다발
        poly([(40, 58), (64, 58), (56, 92), (48, 92)], c[2])
        line([(46, 66), (58, 66)], c[1], 2.2)
        for x, y, r, col in ((40, 40, 9, c[0]), (60, 38, 10, c[1]), (50, 28, 8, c[0]), (34, 54, 7, c[1]), (68, 52, 8, c[0])):
            circle(x, y, r, col)
            circle(x, y, r * 0.38, (255, 255, 255, 230))
        for x, y in ((28, 44), (74, 40)):
            poly([(x, y), (x + 6, y - 8), (x + 10, y + 2)], (110, 160, 110, 255))

    @staticmethod
    def birthday(circle, poly, rect, line, c):            # 케이크 + 초 + 색종이
        rect(26, 62, 78, 86, c[0], 3)
        rect(32, 46, 72, 64, (*c[3][:3], 255), 3)
        rect(32, 46, 72, 52, c[1], 2)
        for x in (40, 52, 64):
            rect(x - 1.5, 34, x + 1.5, 46, c[2], 1)
            poly([(x, 26), (x - 3, 32), (x, 35), (x + 3, 32)], c[1])
        for x, y, col in ((18, 30, c[1]), (86, 26, c[0]), (80, 50, c[2]), (20, 58, c[2]), (30, 16, c[0]), (72, 14, c[1])):
            circle(x, y, 2.5, col)

    @staticmethod
    def newcomer(circle, poly, rect, line, c):            # 새싹 + 해
        circle(70, 30, 12, (*c[1][:3], 200))
        rect(36, 70, 68, 90, c[2], 3)
        rect(33, 66, 71, 72, c[2], 2)
        line([(52, 68), (52, 44)], c[0], 2.4)
        poly([(52, 52), (34, 42), (30, 50), (42, 56)], c[0])
        poly([(52, 46), (70, 34), (74, 42), (62, 50)], c[1])

    @staticmethod
    def promo(circle, poly, rect, line, c):               # 확성기 + 퍼지는 선
        poly([(26, 46), (52, 34), (52, 74), (26, 62)], c[0])
        rect(20, 46, 28, 62, c[2], 2)
        rect(30, 62, 38, 78, c[2], 2)
        for i, r in enumerate((10, 18, 26)):
            line([(58 + r * 0.3, 54 - r), (60 + r * 0.6, 54), (58 + r * 0.3, 54 + r)], c[1] if i % 2 == 0 else c[0], 2.2)

    @staticmethod
    def longservice(circle, poly, rect, line, c):         # 메달 + 리본
        poly([(40, 18), (50, 18), (56, 46), (46, 46)], c[2])
        poly([(54, 18), (64, 18), (58, 46), (48, 46)], c[0])
        circle(52, 62, 22, c[1])
        circle(52, 62, 16, c[0])
        poly(_star(52, 62, 11), c[1])

    @staticmethod
    def yearend(circle, poly, rect, line, c):             # 별 + 눈송이 + 장식 공
        for cx, cy, r in ((34, 36, 12), (70, 60, 9)):
            for i in range(6):
                a = i * math.pi / 3
                line([(cx, cy), (cx + r * math.cos(a), cy + r * math.sin(a))], c[0], 1.6)
        poly(_star(66, 28, 10), c[1])
        for x, y, r, col in ((40, 72, 9, c[1]), (56, 80, 7, c[2]), (26, 64, 5, c[0])):
            circle(x, y, r, col)
            rect(x - 2, y - r - 3, x + 2, y - r + 1, c[0], 1)

    @staticmethod
    def family(circle, poly, rect, line, c):              # 하트 + 카네이션
        circle(42, 46, 13, c[0])
        circle(62, 46, 13, c[0])
        poly([(29.5, 50), (74.5, 50), (52, 80)], c[0])
        line([(76, 90), (76, 58)], (100, 150, 100, 255), 1.8)
        for i in range(6):
            a = math.pi + i * math.pi / 5
            circle(76 + 6 * math.cos(a), 52 + 4 * math.sin(a), 4, c[1])
        circle(76, 54, 3, c[1])

    @staticmethod
    def award(circle, poly, rect, line, c):               # 트로피 + 별
        poly([(32, 24), (72, 24), (66, 50), (38, 50)], c[0])
        circle(52, 50, 13, c[0])
        circle(30, 34, 7, None, c[0], 2.6)
        circle(74, 34, 7, None, c[0], 2.6)
        rect(48, 60, 56, 72, c[0])
        rect(38, 72, 66, 80, c[1], 2)
        rect(34, 80, 70, 86, c[1], 2)
        poly(_star(52, 36, 7), c[3])
        for x, y in ((20, 18), (84, 20)):
            poly(_star(x, y, 5), c[2])


_Motifs.client = _Motifs.general          # 고객 감사 — 선물 상자 (그림 색은 성격 색)
_Motifs.sustainable = _Motifs.newcomer    # 지역상생·친환경 — 새싹


def _body(oid: str) -> tuple[str, str]:
    from app.admin.b2b import proposal_outline

    return proposal_outline.BODY.get(oid, proposal_outline.BODY["general"])


def _toc_titles(oid: str) -> list[str]:
    from app.admin.b2b import proposal_outline

    return [t for t, _, _ in (proposal_outline.TOC.get(oid) or proposal_outline.TOC["general"])["chapters"]]
