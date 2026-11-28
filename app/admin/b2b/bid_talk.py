"""공고에 대해 사용자와 논의하기 (2026-11-28 사용자: '프롬프트 기능이 거의 없다 — 공고 분석·핵심 포인트·
제안 내용 검토 등 공고에 대해 논의가 가능했으면, 다양한 단어 파싱이 필요').

- 말의 주제(공고 분석·핵심 포인트·제안 검토·리스크·평가·자격·가격·일정·질의·경쟁·상품)를 여러 표현으로 알아듣는다.
- 주제마다 AI 에게 답 구조를 따로 준다. 근거는 공고 정보·조건·본문, 만든 제안서의 장·[확인 필요], 이전 대화뿐.
- 이어지는 질문('그럼 배송은?', '좀 더 자세히')은 지금 작업 중인 공고로 답한다.
- AI 를 못 쓰면 공고에서 읽은 조건과 확인 포인트로 규칙 답을 만든다.
"""

from __future__ import annotations

import json
import re

# (주제, 화면 이름, 알아들을 표현, AI 에게 줄 답 구조)
TOPICS: list[tuple[str, str, str, str]] = [
    ("analysis", "공고 분석",
     r"분석|살펴|파악|뜯어|읽어\s*(?:줘|봐)|정리(?:해|좀)|요약|개요|어떤\s*(?:공고|사업)|무슨\s*(?:공고|사업)|설명",
     "## 한 줄 요약 / ## 무엇을 사는가(품목·수량·예산) / ## 계약·입찰 방식 / ## 일정 / ## 눈여겨볼 조건 순서로."),
    ("keypoints", "핵심 포인트",
     r"핵심|포인트|요점|관건|승부|중요(?:한|하게)|차별화|강조|어필|셀링|무엇을\s*내세|이길\s*방법",
     "## 핵심 포인트 3~5개 (각각: 왜 중요한지 · 제안서에 어떻게 쓸지) / ## 우리가 강조할 차별화 순서로."),
    ("review", "제안 내용 검토",
     r"검토(?!\s*완료)|피드백|보완|약점|부족|빠진|누락|점검|고칠|개선|첨삭|봐\s*줘|어때|괜찮|평가해\s*줘",
     "## 총평 / ## 잘된 점 / ## 보완할 점(장 이름과 함께, 우선순위 순) / ## 제출 전 채울 [확인 필요] 순서로. "
     "제안서가 없으면 그렇다고 말하고 공고 기준으로 들어가야 할 내용을 제시."),
    ("risk", "리스크·주의점",
     r"리스크|위험|주의|함정|문제(?:점|가|될)|걱정|조심|실격|감점|불리",
     "## 큰 리스크 / ## 실격·감점 조건 / ## 대응 방안 순서로."),
    ("eval", "평가 대응",
     r"평가|배점|심사|정량|정성|점수|채점",
     "## 평가 방식(공고에 있으면 그대로, 없으면 [확인 필요]) / ## 항목별 대응 / ## 증빙 자료 순서로."),
    ("qualify", "참가 자격",
     r"자격|요건|참가\s*(?:조건|가능)|실적\s*(?:요구|필요)|면허|등록\s*(?:업종|필요)|직접\s*생산|소기업|지역\s*제한",
     "## 참가 자격 / ## 우리가 갖췄는지 확인할 서류 / ## 불분명한 점([확인 필요]) 순서로."),
    ("price", "가격 전략",
     r"가격|단가|예가|예정\s*가격|투찰|낙찰\s*(?:률|가)|얼마|견적\s*(?:은|을|얼마)|원가|마진|이윤",
     "## 예산·단가 조건 / ## 가격 구성 시 주의 / ## 투찰 전략(일반 권고임을 밝힘) 순서로."),
    ("schedule", "일정·납기",
     r"일정|마감|납기|언제|기한|며칠|D-?\d|스케줄|배송\s*(?:기한|일정)",
     "## 입찰 일정 / ## 납품·배송 일정 / ## 거꾸로 잡은 준비 일정 순서로."),
    ("questions", "발주기관 질의",
     r"질의|문의(?:할|해야)|물어(?:볼|봐야)|확인(?:할|해야)\s*(?:것|사항|점)|애매|불명확",
     "## 발주기관에 물어볼 질문 목록(번호, 각 질문의 이유) 순서로."),
    ("compete", "경쟁·가능성",
     r"경쟁|낙찰\s*가능|승산|이길|가능성|해볼\s*만|들어가(?:야|도|볼)|참여(?:할|해야)",
     "## 참여 판단(근거와 함께) / ## 경쟁 요인 / ## 이기려면 순서로. 공고에 없는 경쟁 정보는 추측하지 말 것."),
    ("products", "상품 구성",
     r"상품\s*(?:구성|추천|뭐|어떤)|품목\s*(?:구성|추천)|어떤\s*(?:선물|상품|품목)|뭘\s*(?:넣|보내|주)|구성안",
     "## 공고 조건에 맞는 상품 구성 방향 / ## 피해야 할 품목 / ## 공급사에 확인할 점 순서로."),
]
_TOPIC_RX = [(k, n, re.compile(rx), ins) for k, n, rx, ins in TOPICS]

# 논의로 보면 안 되는 지시 — 이것들은 콘솔 도구가 처리
COMMAND_RE = re.compile(
    r"^\s*(?:상품|제품)\s*(?:추가|넣어|등록|삭제|빼|제외)|^\s*채우기|검토\s*완료|제출본\s*(?:초안\s*)?(?:만들|작성|생성)"
    r"|(?:제안서|견적서?|요청서|리포트|보고서)\s*(?:를|을)?\s*(?:다시\s*)?(?:만들|작성|생성|써|뽑|내려)"
    r"|수집|크롤|그림|아이콘|일러스트|도매꾹|도매매|공고\s*(?:목록|리스트)|입찰중\s*공고|작업\s*이어"
    r"|트렌드|동향|통계|분포|비용\s*(?:계산|분석)|(?:매입가|포장|택배|창고|반품|관리비|이윤)\s*\d|후보\s*(?:더|추가)?\s*(?:찾|발굴)|소싱"
    r"|공급\s*(?:사|업체|처)\s*(?:리스트|목록|찾|조사)|리스트\s*업|도매\s*(?:업체|몰)|가져와|동기화|불러와"
)
FOLLOW_RE = re.compile(r"^(?:그럼|그러면|그리고|또|추가로|더|좀\s*더|자세히|구체적으로|예를\s*들면|왜|어째서|그건|그거|이건|이거)")


def topics(text: str) -> list[tuple[str, str, str]]:
    """말에 들어 있는 주제 — [(id, 이름, 답 구조)] (여러 개 가능)."""
    t = text or ""
    found = [(k, n, ins) for k, n, rx, ins in _TOPIC_RX if rx.search(t)]
    if len(found) > 1:                                   # '물어볼 것 정리해줘' — 더 구체적인 주제가 있으면 '분석'은 뺀다
        found = [x for x in found if x[0] != "analysis"]
    return found


def is_talk(text: str, has_bid: bool) -> bool:
    """공고 논의로 볼 말인가 — 도구 지시가 아니고, 주제 표현이 있거나 이어지는 질문이면."""
    t = (text or "").strip()
    if not t or COMMAND_RE.search(t):
        return False
    from app.admin.b2b.bid_qa import COND_RE

    if COND_RE.search(t):                                   # '직원 300명 1인당 3만원 …' 조건 입력은 공고 분석으로
        return False
    if topics(t):
        return True
    return has_bid and bool(FOLLOW_RE.search(t))


SYSTEM = """너는 공공기관 임직원 선물·기념품 입찰을 준비하는 B2B 공급사의 제안 담당 컨설턴트이고, 사용자(제안 담당자)와 공고를 함께 검토하며 논의한다.
한국어로 답한다. 근거는 아래 [공고 정보]·[공고에서 읽은 조건]·[공고 본문 일부]·[만든 제안서]·[이전 대화]·[참고 정보]뿐이다.
- 공고에 없는 숫자(예산·인원·단가·기한·배점)는 지어내지 말고 '[확인 필요]'라고 쓴다.
- 일반적인 입찰 실무 조언은 해도 되지만 '일반 권고'라고 밝힌다.
- 결론부터. 소제목은 '## ', 항목은 '- ', 강조는 **굵게**. 700자~1500자.
- 마지막 줄에 '다음에 같이 볼 것:' 다음에 사용자가 이어서 물어볼 만한 짧은 질문 2~3개를 ' / ' 로 구분해 쓴다.
- 담당자 이름·연락처는 쓰지 않는다.
답 구조: {structure}
JSON 하나만 출력: {{"answer": "마크다운 답변"}}"""


def system_for(tps: list[tuple[str, str, str]]) -> str:
    if not tps:
        st = "질문에 바로 답하고, 근거가 된 공고 내용을 짧게 덧붙인다."
    else:
        st = " 그리고 ".join(f"[{n}] {ins}" for _, n, ins in tps[:3])
    return SYSTEM.format(structure=st)


def proposal_context(w) -> dict | None:
    """작업 중인 제안서 요약 — 장 목록·단계·[확인 필요] 수·양식 (제안 내용 검토용)."""
    ctx = getattr(w, "art_ctx", None) or {}
    if not ctx.get("sections"):
        return None
    return {"제목": ctx.get("title"), "장": [s.get("title") for s in ctx["sections"]],
            "단계": {"none": "상품 고르기 전", "internal": "내부 검토 중", "submitted": "제출본 초안 만듦"}.get(getattr(w, "stage", ""), ""),
            "채운 [확인 필요]": len(getattr(w, "fills", {}) or {}), "고른 상품 수": len(getattr(w, "picked", []) or [])}


def history_text(hist: list[dict]) -> str:
    if not hist:
        return ""
    rows = [f"사용자: {h.get('q', '')[:300]}\n답: {h.get('a', '')[:600]}" for h in hist[-4:]]
    return "[이전 대화]\n" + "\n---\n".join(rows)


def answer(question: str, context: str, tps) -> str | None:
    """주제별 답 구조로 AI 답 (bid_qa.answer 를 같이 쓴다 — AI 를 못 쓰면 None)."""
    from app.admin.b2b import bid_qa

    return bid_qa.answer(question, context, system=system_for(tps))


def split_next(md: str) -> tuple[str, list[str]]:
    """AI 답 마지막 줄 '다음에 같이 볼 것: a / b' → (본문, [a, b])."""
    m = re.search(r"\n?\s*\**다음에\s*같이\s*볼\s*것\**\s*[:：]\s*(.+?)\s*$", md or "", re.S)
    if not m:
        return md, []
    items = [re.sub(r"^[-·\s]+|\**", "", x).strip() for x in re.split(r"\s*/\s*|\n", m.group(1))]
    return md[: m.start()].rstrip(), [x for x in items if 2 <= len(x) <= 60][:3]


FOLLOWUPS = {
    "analysis": ["핵심 포인트는?", "리스크와 주의할 점은?", "참가 자격은?"],
    "keypoints": ["평가 대응 전략은?", "상품 구성은 어떻게?", "발주기관에 물어볼 것은?"],
    "review": ["가장 먼저 고칠 장은?", "[확인 필요] 중 급한 것은?", "핵심 포인트가 잘 드러났나?"],
    "risk": ["실격 조건 다시 정리해줘", "발주기관에 물어볼 것은?", "일정은 맞출 수 있을까?"],
    "eval": ["증빙 자료는 뭐가 필요해?", "핵심 포인트는?", "제안 내용 검토해줘"],
    "qualify": ["리스크와 주의할 점은?", "참여할 만한 공고야?"],
    "price": ["원가 구성에서 주의할 점은?", "리스크와 주의할 점은?"],
    "schedule": ["거꾸로 준비 일정 짜줘", "리스크와 주의할 점은?"],
    "questions": ["핵심 포인트는?", "제안 내용 검토해줘"],
    "compete": ["핵심 포인트는?", "가격 전략은?"],
    "products": ["가격 전략은?", "리스크와 주의할 점은?"],
}


def followups(tps, has_proposal: bool) -> list[str]:
    out: list[str] = []
    for k, _, _ in tps or [("analysis", "", "")]:
        out += FOLLOWUPS.get(k, [])
    if has_proposal and "제안 내용 검토해줘" not in out and not any(k == "review" for k, _, _ in tps or []):
        out.append("제안 내용 검토해줘")
    return list(dict.fromkeys(out))[:4]


# AI 없이 답할 때 주제별 일반 권고 (공고 문장이 없을 때만, '일반 권고'라고 밝힌다)
GENERAL = {
    "qualify": ["나라장터 경쟁입찰 참가자격 등록과 해당 물품 세부품명 등록 여부", "중소기업자간 경쟁제품·직접생산 확인 대상인지",
                "지역 제한·실적 제한이 있는지 (공고문 '입찰참가자격' 항)"],
    "risk": ["납품 기한·지체상금 조항", "규격 불일치 시 반품·재납품 조건", "단가계약이면 계약 기간 중 가격 변동 부담"],
    "eval": ["단가계약·최저가 입찰은 보통 제안서 평가가 없어요 — 공고문에 평가 기준이 있는지 확인", "협상에 의한 계약이면 평가표(배점) 첨부 확인"],
    "price": ["예산 ÷ 수량으로 1개당 상한을 먼저 계산", "배송·포장·부가세 포함 여부 확인", "낙찰 하한율이 있는지 공고문 확인"],
    "schedule": ["입찰 마감 전 질의 기한", "개찰일과 계약 체결 예정일", "첫 납품 요청일"],
    "questions": ["배송지 수와 분할 납품 여부", "로고 인쇄·포장 요구 여부", "견본 제출 필요 여부"],
}


def _found(bid, tps) -> list[str]:
    """공고 요약 문장 중 주제 표현이 들어간 것."""
    txt = " ".join(x for x in (getattr(bid, "summary", "") or "", getattr(bid, "title", "") or "") if x)
    sents = [x.strip() for x in re.split(r"(?<=[.。])\s+|\n+|\s*[·•]\s*", txt) if 6 <= len(x.strip()) <= 200]
    out = []
    for k, _, _ in tps or []:
        rx = next(r for kk, _, r, _ in _TOPIC_RX if kk == k)
        out += [x for x in sents if rx.search(x)]
    return list(dict.fromkeys(out))[:6]


def rule_answer(bid, tps, prop_ctx: dict | None) -> str:
    """AI 없이 — 공고에서 읽은 조건과 제안서 상태로 짧게."""
    lines = []
    if bid is not None:
        lines.append(f"## {bid.title}")
        r = bid.requirement
        facts = [("발주기관", bid.agency), ("마감", bid.deadline), ("예산", f"{bid.budget:,}원" if bid.budget else None)]
        if r:
            facts += [("인원", f"{r.headcount:,}명" if r.headcount else None),
                      ("1인당", f"{r.budget_per_person:,}원" if r.budget_per_person else None),
                      ("품목", ", ".join(f"{c.name} {c.count}종" for c in r.categories) if r.categories else None),
                      ("배송", f"{r.delivery_business_days}영업일" if r.delivery_business_days else None)]
        lines += [f"- **{k}** {v if v else '[확인 필요]'}" for k, v in facts]
    if bid is not None and tps:
        hits = _found(bid, tps)
        name = " · ".join(n for _, n, _ in tps[:2])
        if hits:
            lines += [f"## 공고에서 찾은 {name} 관련 내용"] + [f"- {x}" for x in hits]
        else:
            lines.append(f"## {name}\n- 저장된 공고 요약에는 관련 문구가 없어요 — 공고 원문·제안요청서에서 확인해 주세요 [확인 필요]")
        gen = [g for k, _, _ in tps for g in GENERAL.get(k, [])]
        if gen:
            lines += ["## 확인할 점 (일반 권고)"] + [f"- {g}" for g in dict.fromkeys(gen)]
    if any(k == "review" for k, _, _ in tps or []):
        if prop_ctx:
            lines += ["## 제안서", f"- 장 {len(prop_ctx['장'])}개 · {prop_ctx['단계']} · 채운 [확인 필요] {prop_ctx['채운 [확인 필요]']}개",
                      "- 아래 **내부 검토**에서 [확인 필요]를 채우고 상품을 고르면 검토가 쉬워져요."]
        else:
            lines.append("- 아직 만든 제안서가 없어요. **제안서 만들기**로 내부 검토본을 먼저 만들어 주세요.")
    return "\n".join(lines) or "공고 정보를 찾지 못했어요."


def dumps(d) -> str:
    return json.dumps(d, ensure_ascii=False, default=str)
