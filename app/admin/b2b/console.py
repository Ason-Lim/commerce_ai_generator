"""B2B 프롬프트 콘솔 — 자연어 지시 → 도구 실행 → 결과 블록.

도구: list_bids · collect · trends · import_bids · analyze · discover · cost · rfq · report · proposal · help
(B2B gift-monitor 와 gift_trend_analyzer 기능은 collect · list_bids · trends · analyze 로 통합)
라우팅은 키워드 규칙이 기본 (LLM 불필요). 작업 상태(현재 공고·조건·판정·비용)는 워크스페이스에 유지되어
"견적 요청서 만들어줘", "제안서 작성해줘" 처럼 짧게 이어서 지시할 수 있다.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app.admin.b2b import bid_qa, bid_talk, proposal_ai
from app.admin.b2b import bids as bidstore
from app.admin.b2b import bid_docs, costing, domeggook, evidence, proposal, report, rfq, sourcing, sourcing_chat, suppliers
from app.admin.b2b import proposal_deck, proposal_export, proposal_forms, proposal_occasions, proposal_review, proposal_templates
from app.admin.b2b.gift_monitor import checkpoints, collectors, trends
from app.admin.b2b.models import BidRequirement, Candidate, Evaluation
from app.admin.b2b.request_parser import parse_with_llm
from app.admin.shared.config import data_dir, get_settings

DOCS = data_dir() / "docs"   # 생성한 분석 리포트·견적요청서·제안서 (관리자 로그인 후 /admin/b2b/files/…)


@dataclass
class Workspace:
    id: str
    bid_id: str | None = None
    req: BidRequirement | None = None
    evals: list[Evaluation] = field(default_factory=list)
    transient: list = field(default_factory=list)   # 쿠팡 검색 후보 — DB 에 저장하지 않고 이 작업 공간에만 (2026-11-27)
    cost_inputs: dict = field(default_factory=dict)
    mall_build_total: int | None = None
    admin_rate: float | None = None          # 일반관리비 = 공급가액 × 비율 (2026-11-11)
    target_margin: float | None = None       # 목표 이익률 → 최대 매입가
    cost: costing.CostAnalysis | None = None
    docs: dict = field(default_factory=dict)
    template_id: str | None = None
    form_id: str | None = None         # 2026-11-27 제안서 양식 (발표형·공공 제출형·조달 단가형·요약형)
    # 2026-11-14: 장마다 그림 바꾸기 — {slot(cover·closing·장 id): 자산 id | ""(빼기)}, 항목 아이콘 켜기/끄기
    art_overrides: dict = field(default_factory=dict)
    item_icons: bool = True
    art_ctx: dict | None = None        # 마지막 제안서의 장 목록·품목·제목 (그림 후보 계산용)
    ai_last: dict | None = None        # 마지막 AI 본문 — 그림만 바꿀 때 AI 를 다시 부르지 않는다
    draft_only: bool = False           # 2026-11-27 조건 없는 공고로 만든 제안서 초안 (후보 판정·비용 분석 없음)
    # 2026-11-28 내부 검토 단계: 내부 검토본 → (상품 고르기·직접 넣기·[확인 필요] 채우기) → 검토 완료 → 제출본 초안
    stage: str = "none"                # none | internal(내부 검토 중) | submitted(제출본 초안 만듦)
    manual: list = field(default_factory=list)   # 직접 넣은 공급사·상품 (Candidate, source="manual")
    picked: list = field(default_factory=list)   # 제안서에 쓸 후보 id (비면 자동 선택)
    fills: dict = field(default_factory=dict)    # '[확인 필요: 이름]' → 사람이 입력한 값
    occasion_id: str | None = None     # 2026-11-28 공고 성격(표지·목차) — None 이면 공고 제목·본문으로 자동
    cover_style: str | None = None     # 2026-11-28 표지 디자인 claude | gpt (None 이면 성격별 기본)
    talk: list = field(default_factory=list)      # 2026-11-28 공고 논의 대화 (최근 8개 — 이어지는 질문의 맥락)
    outline: list | None = None                   # 2026-11-28 작성자가 고친 목차 [{title, desc, ids, kind}] (없으면 템플릿 기본 목차)
    # 2026-11-29 소싱 대화 — AI 가 고른 후보 목록(번호 카드) · 소싱 대화 · 마지막 검색 조건(이어서 '더 싼 것'·'다른 거')
    shortlist: list = field(default_factory=list)
    src_talk: list = field(default_factory=list)
    src_query: dict = field(default_factory=dict)
    cost_sheet: dict = field(default_factory=dict)  # 2026-11-29 산출 내역서 (공고마다 단가·관리비·이윤·배송비 → 남는 돈)


ROUTES = [
    # 2026-11-28 내부 검토 단계 명령 — '매입가'가 비용 명령으로, '제출본'이 다른 명령으로 가지 않게 맨 앞에
    ("manual_add", r"^\s*(?:상품|제품)\s*(?:추가|넣어|등록)"),
    ("manual_delete", r"^\s*(?:상품|제품)\s*(?:영구\s*)?삭제"),
    ("manual_remove", r"^\s*(?:상품|제품)\s*(?:빼|제외)"),
    ("resume", r"작업\s*이어|이어서\s*(?:하기|작업)"),
    ("fill", r"^\s*(?:채우기|\[?확인\s*필요\]?\s*채우)"),
    ("pick", r"(?:공급사\s*[·,및와]?\s*)?상품\s*(?:고르|골라|선택)|자동\s*선택"),
    ("submit", r"검토\s*완료|제출본\s*(?:초안\s*)?(?:만들|작성|생성)"),
    ("art", r"그림|아이콘|일러스트"),
    ("proposal", r"제안서"),
    ("rfq", r"견적|RFQ|요청서"),
    ("report", r"리포트|보고서|분석\s*결과\s*(?:열|보)"),
    ("cost", r"비용|원가|마진|매입가|잔여"),
    # 2026-11-04: 도매몰(도매꾹·도매매) 실시간 검색 — '도매꾹에서 홍삼 찾아줘', '건강식품 도매몰 조회'
    ("wholesale", r"도매꾹|도매매|도매\s*몰\s*(?:에서|검색|조회|찾|상품)|도매\s*가\s*(?:검색|조회|찾)"),
    # 2026-11-04: '공급사 리스트업'·'도매업체 조사' — 가진 근거의 공급사 목록 (공고 분석으로 보내지 않는다)
    ("suppliers", r"공급\s*(?:사|업체|처)|도매\s*(?:업체|처|상|몰)?|협력\s*(?:사|업체)|거래처|업체\s*(?:리스트|목록|조사|찾)|리스트\s*업"),
    ("discover", r"후보\s*(?:더|추가)?\s*(?:찾|발굴|탐색)|소싱|탐색"),
    ("trends", r"트렌드|동향|통계|분포"),
    ("collect", r"수집|크롤|나라장터"),
    ("import_bids", r"가져와|동기화|새로\s*고침|불러와|import"),
    ("list_bids", r"공고\s*(?:목록|리스트|보여)|새\s*공고|목록|입찰중|마감\s*임박|모니터"),
    ("help", r"^(?:도움|help|\?|뭐\s*할\s*수)"),
]


class Console:
    def __init__(self):
        evidence.all_candidates()  # 최초 실행 시 번들 적재
        bidstore.ensure_seed()
        self.ws: dict[str, Workspace] = {}

    def workspace(self, wid: str | None) -> Workspace:
        if wid and wid in self.ws:
            return self.ws[wid]
        if wid and (w := self._restore(wid)) is not None:   # 2026-11-28: 서버를 다시 켜도 저장한 작업을 이어서
            self.ws[wid] = w
            return w
        w = Workspace(id=wid or uuid.uuid4().hex[:10])
        self.ws[w.id] = w
        return w

    # ── 진입점 ────────────────────────────────────────────────
    def run(self, wid: str | None, prompt: str, today: date | None = None, template_id: str | None = None,
            form_id: str | None = None, occasion_id: str | None = None) -> dict:
        w = self.workspace(wid)
        p = (prompt or "").strip()
        if template_id:
            w.template_id = template_id
        before = (w.form_id, w.occasion_id)
        if form_id:
            w.form_id = form_id                             # 2026-11-28 제안 특징 — 여러 개면 'unit_price,tg_delivery'
        if occasion_id is not None:                         # '' = 자동 · 'seollal@gpt' · '@gpt'(자동·GPT 디자인)
            w.occasion_id, w.cover_style = proposal_occasions.parse_choice(occasion_id)
        if (oc := proposal_occasions.find_in_text(p)) is not None:
            w.occasion_id = oc.id                           # '추석 표지로 제안서 다시 만들어줘'
        if re.search(r"(?:GPT|지피티|gpt)\s*(?:표지|디자인)|표지\s*(?:를\s*)?(?:GPT|지피티)", p):
            w.cover_style = "gpt"
        elif re.search(r"(?:클로드|Claude|claude)\s*(?:표지|디자인)|표지\s*(?:를\s*)?(?:클로드|Claude)", p):
            w.cover_style = "claude"
        if (named := proposal_templates.find_in_text(p)) is not None:
            w.template_id = named.id
        if re.search(r"제안서", p) and (fm := proposal_forms.find_in_text(p)) is not None:
            w.form_id = fm.id     # '공공 제출형으로 제안서 만들어줘'
        if w.outline and (w.form_id, w.occasion_id) != before:
            w.outline = None      # 특징·템플릿을 바꾸면 목차를 새로 (작성자가 고친 목차는 같은 조건에서만 유지)
        # 2026-11-28 공고 논의 — '핵심 포인트는?', '제안 내용 검토해줘', '리스크는?', '그럼 배송은?' 같은 말은
        # 도구 단어(제안서·분석…)가 있어도 대화로 답한다. 공고번호·제목을 콕 집은 '분석해줘'만 공고 분석 도구로.
        # 2026-11-29 소싱 대화 — '건강식품 공급사 추천해줘' · '3만원대 국산으로' · '1번 넣어줘' · '1번 3번 비교'
        if self.VENDOR_RE.search(p):        # 2026-11-29 선물포장·스티커 등 부자재 업체 목록 (연락처·홈페이지)
            return self._out(w, "vendors", self._vendor_list(p))
        if self.KEYWORD_RE.search(p):       # 2026-11-30 기념품 키워드 학습 (사전·수요·채택·분류·정확도·검색어)
            return self._out(w, "keywords", self._keywords(w, p, today or date.today()))
        if self.GIFTSHOP_RE.search(p):      # 2026-11-30 기업 기념품·판촉물·굿즈 몰 — 업체 목록 · 상품 모으기(DB 저장)
            return self._out(w, "giftshops", self._giftshops(w, p, today or date.today()))
        if self.FRESH_RE_.search(p) and not re.match(r"\s*(?:상품|제품)\s*(?:추가|넣어|등록|삭제|빼|제외)\s*[:：]", p):        # 2026-11-30 과일·농산물 — 도매시장 경락가 + 중도매인·산지 상품 추천
            return self._out(w, "farm_price", self._farm_price(w, p, today or date.today()))
        if self.FEAS_RE.search(p):          # 2026-11-29 제안 타당성 분석 목록 (공고별 예정 단가 vs 회사 기준 산출 단가)
            return self._out(w, "feasibility", self._feasibility(w, p, today or date.today()))
        if (got := self._facts_route(w, p, today or date.today())) is not None:   # 2026-11-29 첨부·산출 내역서·부자재·평가 기준
            return self._out(w, "facts", got)
        if sourcing_chat.is_sourcing(p, bool(w.shortlist)):
            return self._out(w, "source", self._source(w, p, today or date.today()))
        if bid_talk.is_talk(p, bool(w.bid_id)) and not self._tool_analysis(w, p):
            return self._out(w, "ask", self._ask(w, p, today))
        action = next((a for a, rx in ROUTES if re.search(rx, p, re.IGNORECASE)), "analyze")
        # 공고번호가 있거나 숫자 조건이 섞여 있으면 분석 우선 (단, 제안서·견적 지시는 유지)
        if action in ("list_bids", "help") and re.search(r"\d+\s*명|1인당|[A-Za-z가-힣]+-\d{6,}|(?:G2B|legacy|bid)-[\w-]+", p):
            action = "analyze"
        # 2026-11-27 사용자: 공고번호 없이 공고 제목으로 말하거나('한국교직원공제회 기념품 …'), 어느 도구에도 맞지 않는 질문
        # ('… 제안 핵심 포인트는 무언가요?')이 '분석할 공고나 조건을 찾지 못했어요'로 끝났다
        # → 제목 낱말로 공고를 찾고, 질문은 AI 가 공고 정보를 근거로 답한다 (_ask)
        if action == "analyze" and bid_qa.is_question(p):
            return self._out(w, "ask", self._ask(w, p, today))
        if (action in ("analyze", "proposal", "rfq", "report", "cost", "discover") and not self.BID_ID_RE.search(p)
                and (w.req is None or not bid_qa.COND_RE.search(p))):
            hits = bid_qa.match_bids(p, bidstore.list_bids())
            if len(hits) == 1 and hits[0].bid_id != w.bid_id:
                p = f"{hits[0].bid_id} {p}"
            elif len(hits) > 1 and not self._has_target(p):
                return self._out(w, action, self._which_bid(hits, p))
        if action == "analyze" and w.req is None and not self._has_target(p):
            return self._out(w, "ask", self._ask(w, p, today))
        if (action in ("rfq", "proposal", "report", "cost", "discover") and w.req is None and w.bid_id
                and not self._has_target(p)):
            p = f"{w.bid_id} {p}"     # 2026-11-29 사용자 PDF: 현재 작업 공고가 있는데 '제안서 작성해줘'가 공고를 다시 고르라고 함
        named = re.search(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}", p)
        other_bid = bool(named and named.group(0) != w.bid_id and bidstore.get(named.group(0)))   # 다른 공고번호를 말함
        if action in ("rfq", "proposal", "report", "cost", "discover") and (w.req is None or other_bid):
            # 2026-11-25 (지인 의견): 새 대화에서 '제안서 작성해줘'만 누르면 '분석할 공고나 조건을 찾지 못했어요'로 끝났다
            # → 공고번호·조건이 없으면 어느 공고로 만들지 고르게 한다 (공고마다 '…제안서 작성해줘' 버튼)
            if not self._has_target(p):
                return self._out(w, action, self._pick_bid(action, today))
            # 2026-11-27 사용자: 'G2B-… 제안서 만들어 주세요'가 공고 분석에서 멈추고 제안서가 안 나옴 (공고 본문에 인원·예산·품목이 없음)
            # → 제안서는 조건이 비어도 '[확인 필요]'를 채운 초안으로 만들고, 무엇이 비었는지·어떻게 채우는지를 함께 보여 준다
            pre = self._analyze(w, p, today, draft=(action == "proposal"))
            if w.req is None:
                return self._out(w, action, pre)
            if action == "proposal" and w.draft_only:
                return self._out(w, action, [b for b in pre if b.get("type") in ("bid_card", "notice")]
                                 + getattr(self, "_" + action)(w, p, today))
        handler = getattr(self, "_" + action)
        blocks = handler(w, p, today)
        return self._out(w, action, blocks)

    BID_ID_RE = re.compile(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}")
    TARGET_RE = re.compile(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}|\d+\s*명|1인당|\d+\s*(?:만\s*)?원")
    ACTION_WORD = {"proposal": "제안서 작성해줘", "rfq": "견적 요청서 만들어줘", "report": "분석 리포트 보여줘",
                   "cost": "비용 계산해줘", "discover": "후보 더 찾아줘"}  # fmt: skip
    ACTION_NAME = {"proposal": "제안서", "rfq": "견적 요청서", "report": "분석 리포트", "cost": "비용 계산", "discover": "후보 찾기"}

    def _has_target(self, p: str) -> bool:
        return bool(self.TARGET_RE.search(p or ""))

    def _pick_bid(self, action: str, today) -> list[dict]:
        """어느 공고로 할지 — 조건(인원·예산·품목)이 있는 입찰중·마감임박 공고부터 버튼으로."""
        rows = []
        for b in bidstore.list_bids():
            v = b.view(today)
            if v["status"] not in ("입찰중", "마감임박", "마감일 미확인") or b.verification == "legacy_unverified":
                continue
            r = b.requirement
            ready = bool(r and (r.headcount or r.budget_per_person or r.categories))
            rows.append((0 if ready else 1, 0 if v["status"] == "마감임박" else 1, b.bid_id, b.title, ready))
        rows.sort()
        word, name = self.ACTION_WORD[action], self.ACTION_NAME[action]
        ready = [r for r in rows if r[4]][:5]
        # 2026-11-26: 조건이 아직 안 읽힌 입찰중 공고도 버튼으로 — 누르면 공고문을 먼저 분석(조건 읽기)한다
        unread = [r for r in rows if not r[4]][: max(0, 5 - len(ready))]
        md = (f"**{name}**를 만들 공고를 먼저 골라 주세요. 아래 공고 버튼을 누르거나, 공고번호와 함께 "
              f"‘공고번호 {word}’처럼 말하거나, 공고 조건(인원·1인 예산·품목·배송 기한)을 붙여 넣어 주세요.")
        if not ready and not unread:
            md += "\n\n지금은 입찰중 공고가 없어요. 조건을 직접 넣거나 '나라장터 공고 수집해줘'로 새 공고를 받아 주세요."
        elif not ready:
            md += "\n\n입찰중 공고는 있지만 아직 인원·예산·품목 조건을 읽지 않았어요. 공고를 누르면 공고문을 먼저 분석해요."
        items = ([f"{r[2]} {word}" for r in ready] + [f"{r[2]} 분석해줘" for r in unread]
                 + ["입찰중 공고 보여줘"])  # fmt: skip  (2026-11-27 사용자: 예시 조건 버튼 삭제)
        out = [{"type": "text", "md": md}]
        lines = [f"- **{r[2]}** {r[3]}" for r in ready] + [f"- **{r[2]}** {r[3]} — 조건 읽기 전" for r in unread]
        if lines:
            out.append({"type": "text", "md": "\n".join(lines)})
        return out + [{"type": "actions", "items": items}]

    def _which_bid(self, hits: list, p: str) -> list[dict]:
        """제목이 비슷한 공고가 여럿 — 어느 공고인지 고르게 한다 (2026-11-27)."""
        lines = [f"- **{b.bid_id}** {b.title}" for b in hits[:6]]
        return [{"type": "text", "md": "말씀하신 공고와 제목이 비슷한 공고가 여러 건이에요. 어느 공고인지 골라 주세요."},
                {"type": "text", "md": "\n".join(lines)},
                {"type": "actions", "items": [f"{b.bid_id} {p}" for b in hits[:6]]}]

    def _tool_analysis(self, w: Workspace, p: str) -> bool:
        """'G2B-… 분석해줘' · '한국교직원공제회 기념품 분석해줘'(새 공고)처럼 공고를 콕 집은 '분석'만 → 공고 분석 도구."""
        tps = {k for k, _, _ in bid_talk.topics(p)}
        if tps - {"analysis"} or bid_qa.QUESTION_RE.search(p) and not re.search(r"분석", p):
            return False
        if self.BID_ID_RE.search(p) or bid_qa.COND_RE.search(p) or self._named_bid(p):
            return True
        hits = bid_qa.match_bids(p, bidstore.list_bids())
        return len(hits) == 1 and hits[0].bid_id != w.bid_id

    @staticmethod
    def _named_bid(p: str):
        """말 속의 공고 id ('legacy-1', 'IBK서비스-2026008' 등 저장소에 있는 id) — 없으면 None."""
        for tok in re.findall(r"[\w가-힣]+(?:-[\w가-힣]+)+", p or ""):
            if (b := bidstore.get(tok)) is not None:
                return b
        return None

    def _ask(self, w: Workspace, p: str, today) -> list[dict]:
        """공고 논의 (2026-11-27 자유 질문 → 2026-11-28 주제별 논의) — 공고(번호·제목·작업 중인 공고)를 찾아
        AI 가 공고 정보·만든 제안서·이전 대화를 근거로 답한다. 주제(분석·핵심·검토·리스크·평가·자격·가격·일정·질의·경쟁·상품)마다 답 구조가 다르다."""
        bid = None
        if m := self.BID_ID_RE.search(p):
            bid = bidstore.get(m.group(0))
        bid = bid or self._named_bid(p)
        if bid is None:
            hits = bid_qa.match_bids(p, bidstore.list_bids())
            hits = [h for h in hits if h.bid_id != w.bid_id] if len(hits) > 1 and any(h.bid_id == w.bid_id for h in hits) else hits
            if len(hits) > 1 and not w.bid_id:
                return self._which_bid(hits, p)
            bid = hits[0] if len(hits) == 1 else (bidstore.get(w.bid_id) if w.bid_id else None)
        new_bid = bool(bid) and bid.bid_id != w.bid_id
        if new_bid:
            w.talk = []                                   # 다른 공고로 넘어가면 대화 맥락을 새로
        tps = bid_talk.topics(p)
        extra: dict = {}
        if bid and w.req is not None and w.bid_id == bid.bid_id and w.evals:
            dec: dict[str, int] = {}
            for e in w.evals:
                k = str(getattr(getattr(e, "decision", ""), "value", getattr(e, "decision", "")))
                dec[k] = dec.get(k, 0) + 1
            extra["후보 판정"] = dec
        if bid is None and w.req is not None:              # 공고 없이 붙여 넣은 조건으로 작업 중
            extra["붙여 넣은 공고 조건"] = w.req.model_dump(exclude={"provenance"}, exclude_none=True, mode="json")
        elif bid is None:     # 특정 공고가 아닌 일반 질문 — 지금 입찰중인 공고 목록을 참고로 준다
            rows = [b for b in bidstore.list_bids() if b.view(today)["status"] in ("입찰중", "마감임박")][:15]
            extra["입찰중 공고"] = [f"{b.bid_id} · {b.title} · 마감 {b.deadline or '-'}" for b in rows]
        prop_ctx = bid_talk.proposal_context(w) if (not bid or bid.bid_id == w.bid_id) else None
        if prop_ctx:
            extra["만든 제안서"] = prop_ctx
        if bid:
            occ = proposal_occasions.detect(bid.title, bid.summary)
            fm, why = proposal_forms.recommend(occ.id, bid.title, bid.summary)
            extra["추천 양식"] = f"{fm.name} — {why}"
        ctx = bid_qa.build_context(bid, today, extra or None)
        if w.talk:
            ctx += "\n\n" + bid_talk.history_text(w.talk)
        ans = bid_talk.answer(p, ctx, tps)
        out: list[dict] = []
        if bid:
            w.bid_id = bid.bid_id
            if new_bid:
                out.append({"type": "bid_card", **bid.view(today)})
        if bid is None and w.req is None and not ans:
            return [{"type": "text", "md": "어느 공고에 대한 이야기인지 찾지 못했어요. 공고번호나 공고 제목을 함께 말하거나, "
                                            "왼쪽 공고 목록에서 공고를 눌러 주세요. 공고 조건(인원·1인 예산·품목·배송 기한)을 붙여 넣어도 돼요."},
                    *self._help(w, p, today)[1:]]
        label = " · ".join(n for _, n, _ in tps[:3])
        nxt: list[str] = []
        if ans:
            body, nxt = bid_talk.split_next(ans)
            if label:
                out.append({"type": "text", "md": f"**{label}**"})
            out.append({"type": "answer", "md": body})
            out.append({"type": "notice", "tone": "", "md": "AI 답변이에요. 공고에 없는 내용은 [확인 필요]로 두었으니 제출 전에 공고 원문과 대조해 주세요."})
            w.talk = (w.talk + [{"q": p, "a": body}])[-8:]
        else:
            why = f" ({bid_qa.LAST_ERROR})" if bid_qa.LAST_ERROR else ""
            out.append({"type": "notice", "tone": "warn", "md": f"AI 답변을 지금 쓸 수 없어{why} 공고에서 읽은 내용으로 답해요."})
            out.append({"type": "answer", "md": bid_talk.rule_answer(bid, tps, prop_ctx)})
            if bid:
                out.append({"type": "checkpoints", **checkpoints.checkpoints(bid.title, bid.summary)})
        items = list(dict.fromkeys(nxt + bid_talk.followups(tps, prop_ctx is not None)))[:5]
        if bid and not prop_ctx:
            items.append("제안서 작성해줘")
        return out + [{"type": "actions", "items": items}]

    def _out(self, w: Workspace, action: str, blocks: list[dict]) -> dict:
        try:
            proposal_review.save_ws(w)                # 2026-11-28 작업 저장 (공고·조건·고른 상품·채운 값·단계)
        except Exception:  # noqa: BLE001 — 저장 실패가 응답을 막지 않는다
            pass
        return {"workspace_id": w.id, "action": action, "bid_id": w.bid_id, "blocks": blocks}

    def _restore(self, wid: str) -> Workspace | None:
        d = proposal_review.load_ws(wid)
        if not d:
            return None
        w = Workspace(id=wid)
        for k in proposal_review.WS_FIELDS:
            if d.get(k) is not None:
                setattr(w, k, d[k])
        if d.get("req"):
            w.req = BidRequirement(**d["req"])
        ids = set(d.get("manual") or [])
        if ids:
            w.manual = [c for c in evidence.all_candidates() if c.candidate_id in ids]
        if w.req is not None:
            w.evals = self._evaluate(w, w.req, date.today())
            known = {e.candidate.candidate_id for e in w.evals}
            w.picked = [x for x in w.picked if x in known]
            try:
                w.cost = self._calc_cost(w)
            except Exception:  # noqa: BLE001
                w.cost = None
        return w

    def _manual_ids(self, w: Workspace) -> set[str]:
        """'직접 입력' 표시 — 이 작업에서 넣은 것 + 저장소에 저장된 직접 입력 상품."""
        return {c.candidate_id for c in w.manual} | {e.candidate.candidate_id for e in w.evals if e.candidate.source == "manual"}

    def _resume(self, w, p, today):
        if w.req is None:
            return [{"type": "notice", "tone": "warn", "md": "이 작업에는 저장된 공고·조건이 없어요. 공고를 다시 분석해 주세요."}]
        st = {"none": "공급사·상품 고르기 전", "internal": "내부 검토 중", "submitted": "제출본 초안 만듦"}.get(w.stage, w.stage)
        head = [{"type": "text", "md": f"**{w.req.title or w.bid_id or '저장한 작업'}** 작업을 이어서 해요 — {st} · 고른 상품 {len(w.picked)}개 · "
                                       f"직접 넣은 상품 {len(w.manual)}개 · 채운 값 {len(w.fills)}곳."}]
        if w.stage == "none":
            return head + [self._pick_block(w)]
        modes = ("internal", "external") if w.stage == "submitted" else ("internal",)
        return head + self._proposal(w, "그림 반영", today, reuse_ai=True, modes=modes)

    # ── 도구 ──────────────────────────────────────────────────
    def _help(self, w, p, today):
        return [{"type": "text", "md": "이렇게 지시할 수 있어요."},
                {"type": "actions", "items": ["나라장터 공고 수집해줘", "입찰중 공고 보여줘", "입찰 트렌드 분석해줘",
                                              "공고 목록 보여줘", "공급사·상품 추천해줘", "견적 요청서 만들어줘", "제안서 작성해줘"]}]
        # 2026-11-27 사용자: 특정 공고번호·예시 조건 버튼(IBK서비스-2026008, 직원 500명…, 매입가 36000…)은 예시라 삭제

    def _list_bids(self, w, p, today):
        want = "입찰중" if "입찰중" in p else "마감임박" if re.search(r"마감\s*임박", p) else None
        show_legacy = bool(re.search(r"전체|기존|미검증", p))
        rows = []
        hidden = 0
        for b in bidstore.list_bids():
            v = b.view(today)
            if want and v["status"] != want:
                continue
            if b.verification == "legacy_unverified" and not show_legacy:
                hidden += 1
                continue
            rows.append({"bid_id": b.bid_id, "title": b.title, "agency": b.agency, "deadline": b.deadline,
                         "status": v["status"], "bid_type": v["bid_type"], "verification": b.verification,
                         "verification_label": v["verification_label"], "url": b.url,
                         "budget": b.budget or (b.requirement.computed_total() if b.requirement else None),
                         "headcount": v["headcount"], "source": b.source, "tags": b.tags})
        order = {"마감임박": 0, "입찰중": 1, "마감일 미확인": 2, "입찰마감": 3}
        rows.sort(key=lambda r: order.get(r["status"], 9))
        msg = f"{'‘' + want + '’ ' if want else ''}공고 **{len(rows)}건**입니다."
        if hidden:
            msg += f" 미검증 기존 데이터 {hidden}건은 숨겼어요 ('기존 공고 전체 보여줘'로 확인)."
        return [{"type": "text", "md": msg}, {"type": "bid_list", "rows": rows},
                {"type": "actions", "items": [f"{r['bid_id']} 분석해줘" for r in rows[:3]] + ["나라장터 공고 수집해줘"]}]

    def _collect(self, w, p, today):
        m = re.search(r"(\d+)\s*일", p)
        res = collectors.collect_all(days=int(m.group(1)) if m else 14)
        log = [line for r in res["results"] for line in r["log"]]
        blocks = [{"type": "text", "md": f"수집을 마쳤어요. 신규 **{res['new']}건** (조회된 고유 공고 {res['found']}건)."},
                  {"type": "log", "lines": log}]
        return blocks + self._list_bids(w, "입찰중" if res["new"] else p, today)[1:]

    def _trends(self, w, p, today):
        legacy = bool(re.search(r"기존|미검증|전체\s*데이터", p))
        period = trends.parse_period(p, today)
        t = trends.analyze(include_unverified=True, include_legacy=legacy, today=today, period=period)
        t["include_legacy"] = legacy
        span = f"{period['label']} · " if period["key"] != "all" else ""
        return [{"type": "text", "md": f"입찰 트렌드를 집계했어요 ({span}대상 {t['total']}건)."},
                {"type": "trends", **t},
                {"type": "actions", "items": ["입찰중 공고 보여줘", "기존 데이터 포함해서 트렌드 보여줘"]}]

    def _import_bids(self, w, p, today):
        url = get_settings().b2b_bid_source_url
        if not url:
            return [{"type": "notice", "tone": "warn",
                     "md": "B2B_BID_SOURCE_URL 이 설정되지 않았습니다. smallbiz-monitor 의 공고 JSON 주소를 .env 에 넣거나, 위의 '공고 파일 올리기'로 CSV/JSON 을 올려 주세요."}]
        try:
            n = bidstore.fetch_remote(url)
        except Exception as e:
            return [{"type": "notice", "tone": "warn", "md": f"가져오기 실패: {e}"}]
        return [{"type": "text", "md": f"공고 **{n}건**을 가져왔습니다."}] + self._list_bids(w, p, today)

    REQ_ORDER = ("bid_id", "agency", "title", "categories", "headcount", "budget_per_person", "vat_included",
                 "total_budget", "min_online_price", "delivery_business_days", "exchange_business_days", "setup_days",
                 "deadline", "settlement")
    SRC_LABEL = {"bid_notice": "공고 본문", "bid_document": "첨부 문서", "prompt": "입력", "llm": "AI 추출"}

    @classmethod
    def _req_rows(cls, req) -> list[dict]:
        """추출한 조건 — 항목마다 한 줄 (첨부 문서 값이 공고 본문 낱말 추출보다 뒤에 와서 이긴다), 지금 조건에 쓰인 값만,
        단가계약이면 '추정 수량 · 단가(1개)'로 (2026-11-29: '발주기관 의'·'예정 인원 2명'·'False' 가 섞여 보이던 문제)."""
        last: dict[str, object] = {}
        for pv in req.provenance:
            last[pv.field] = pv
        unit = any("단가계약" in n for n in req.notes) or bool(req.item and req.headcount and req.budget_per_person
                                                              and req.total_budget and req.headcount * req.budget_per_person == req.total_budget
                                                              and any(pv.source == "bid_document" for pv in req.provenance))
        rows = []
        for f in sorted(last, key=lambda k: cls.REQ_ORDER.index(k) if k in cls.REQ_ORDER else 99):
            pv = last[f]
            cur = getattr(req, f, None)
            if f == "categories":
                cur = pv.value if req.categories else None
            if cur in (None, "", []):
                continue
            quote, src = pv.quote or "", cls.SRC_LABEL.get(pv.source, pv.source)
            if f != "categories" and str(pv.value) != str(cur):
                quote, src = "나라장터 공고 정보", "공고 정보"       # 낱말 추출 값('의')이 아니라 공고 정보 값이 쓰임
            elif pv.source == "bid_document":
                quote = re.sub(r":\s*\S+$", "", quote)            # 예전 저장본 '…hwp: False' → 파일 이름만
            row = {"field": f, "value": str(cur), "quote": quote, "source": src}
            if f == "vat_included":
                row["value"] = "True" if cur else "False"
            if unit and f == "headcount":
                row.update(label="추정 수량", display=f"{cur:,}개")
            elif unit and f == "budget_per_person":
                row.update(label="단가 (1개)", display=f"{cur:,}원")
            elif unit and f == "total_budget":
                row.update(label="추정가격")
            elif f == "vat_included" and unit:
                row["label"] = "단가 VAT"
            rows.append(row)
        if req.item:
            rows.insert(next((i + 1 for i, r in enumerate(rows) if r["field"] == "categories"), len(rows)),
                        {"field": "item", "label": "공고 품목", "value": req.item, "quote": "공고명·제안요청서",
                         "source": "후보 판정 기준"})
        return rows

    @staticmethod
    def _bid_base(bid) -> BidRequirement:
        """공고에 읽힌 조건이 없으면 공고명·기관·마감만 가진 빈 조건 (조건을 말하면 그 위에 얹는다).
        2026-11-30: 첨부를 읽어 둔 공고는 분석할 때마다 지금 규칙으로 다시 읽는다 — 저장된 조건이 옛 규칙으로 읽힌 값
        (공영홈쇼핑: 소요예산 80,000천원을 1인 예산 80,000원으로, 상담원 2명을 인원으로, 계약 종료일을 마감일로)으로 남아 있었다."""
        dl = None
        try:
            dl = date.fromisoformat((bid.deadline or "")[:10])
        except ValueError:
            pass
        if bid.attachments:
            try:
                old = bid.requirement.model_dump(mode="json") if bid.requirement else None
                bidstore.reparse(bid)
                if bid.requirement is not None and bid.requirement.deadline is None and dl:
                    bid.requirement.deadline = dl                 # 입찰 마감일 (공고 정보)
                if bid.requirement is not None and bid.requirement.model_dump(mode="json") != old:
                    bidstore.save(bid)
            except Exception:  # noqa: BLE001 — 다시 읽기에 실패하면 저장된 조건 그대로
                pass
        if bid.requirement:
            return bid.requirement
        return BidRequirement(bid_id=bid.bid_id, title=bid.title, agency=bid.agency, deadline=dl)

    def _analyze(self, w, p, today, draft: bool = False):
        m = re.search(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}", p)
        base, bid = None, None
        w.draft_only = False
        docs_read: list[dict] = []
        if m and (bid := bidstore.get(m.group(0))):
            if bid.documents and not bid.attachments:     # 2026-11-29 분석할 때 나라장터 첨부(제안요청서·규격서)를 먼저 읽는다
                bid, docs_read = self._read_docs(bid)
            base, w.bid_id = self._bid_base(bid), bid.bid_id
        elif w.req and not m:
            base = w.req  # 이어서 조건 수정 ("배송 3영업일로 바꿔")
        elif not m and w.bid_id and (bid := bidstore.get(w.bid_id)):
            base = self._bid_base(bid)   # 2026-11-27: 조건 없던 공고 다음에 '300명 1인 3만원 생활용품 1종'만 말해도 그 공고에 얹음
        req = parse_with_llm(p, base)
        pre: list[dict] = []
        if bid:
            v = bid.view(today)
            pre.append({"type": "bid_card", **v})
            if not v["trusted"]:
                pre.append({"type": "notice", "tone": "warn",
                            "md": f"이 공고는 **{v['verification_label']}** 상태입니다. 아래 결과는 원문과 대조하기 전 참고용이에요."
                                  + (" 기존 smallbiz-monitor 시드 데이터라 실제 공고인지부터 확인이 필요합니다." if bid.verification == "legacy_unverified" else "")})
            ok = [g for g in docs_read if g.get("ok") and not g.get("skipped")]
            if ok:
                pre.append({"type": "notice", "tone": "info", "md": f"나라장터 첨부 {len(ok)}개를 읽었어요: " + ", ".join(g["name"] for g in ok)})
            for g in [g for g in docs_read if not g.get("ok")]:
                pre.append({"type": "notice", "tone": "warn", "md": f"{g['name']} — {g.get('error')}"})
            if bid.documents or bid.attachments:
                pre.append(self._facts_block(bid))
            pre.append(self._conditions_block(bid, req))       # 2026-11-29 (GPT 검토) 공고 확인 사항 / 확인 필요 / 일반 안내
        if not (req.headcount or req.budget_per_person or req.categories):
            if bid:
                how = (f"조건을 채우는 방법 — ① 이 대화에 조건을 말하기: 예) **{bid.bid_id} 300명 1인당 3만원 생활용품 1종 5영업일 배송** "
                       "② 선물 입찰 모니터에서 이 공고에 제안요청서(HWPX·PDF·DOCX)를 첨부하면 조건을 다시 읽어요.")
                if draft:
                    # 제안서 요청 — 빈 조건으로 초안을 만든다 (후보 판정·비용 분석 없이, 비어 있는 칸은 [확인 필요])
                    w.req, w.bid_id, w.draft_only = req, bid.bid_id, True
                    w.transient, w.evals = [], []
                    try:
                        w.cost = self._calc_cost(w)
                    except Exception:  # noqa: BLE001 — 조건이 없어 비용 분석은 못 함
                        w.cost = None
                    return pre + [{"type": "notice", "tone": "warn",
                                   "md": "공고 본문에 **인원·1인 예산·품목 구성**이 없어 후보 판정·비용 분석 없이 **제안서 초안**을 만들었어요. "
                                         "비어 있는 칸은 [확인 필요]로 두었어요.\n\n" + how}]
                return pre + [{"type": "notice", "tone": "warn",
                               "md": "공고 본문에 인원·1인 예산·품목 구성이 없어 후보 판정과 비용 분석은 하지 않았어요.\n\n" + how},
                              {"type": "actions", "items": [f"{bid.bid_id} 제안서 초안 만들어줘", "공급사·상품 추천해줘",
                                                            "입찰중 공고 보여줘"]}]   # 2026-11-27: 예시 조건 버튼 삭제 (누르면 가짜 조건이 들어감)
            return [{"type": "text", "md": "분석할 공고나 조건을 찾지 못했어요. 공고번호를 말하거나 공고 조건(인원·1인 예산·품목·배송 기한)을 붙여 넣어 주세요."},
                    *self._help(w, p, today)[1:]]
        unread_price = []
        if bid:
            unread_price = (bid_docs.facts(bid).get("price_docs_unread") or {}).get("value") or []
        if not req.item:                         # 2026-11-29 공고명 괄호 안 품목 ('…단가계약(천일염 3종 세트)')
            req.item = bid_docs.item_from_title(req.title)
        w.req = req
        w.bid_id = req.bid_id or w.bid_id
        w.transient = []
        w.evals = self._evaluate(w, req, today)
        cov = sourcing.coverage(req, w.evals)
        discovered = 0
        item_hits = sum(1 for e in w.evals if e.decision != "EXCLUDED")
        item_short = bool(req.item) and item_hits < 3     # 공고 품목(천일염 등)에 맞는 후보가 모자라면 그 품목으로 검색
        if any(c["gap"] for c in cov) or item_short:  # 도매몰·근거 묶음에 맞는 후보가 모자라면 쿠팡·네이버 검색으로 (2026-11-27)
            found = sourcing.discover(req, [c["category"] for c in cov if c["gap"]] or [c["category"] for c in cov] or None)
            discovered = len(found)
            w.transient = [c for c in found if sourcing.is_transient(c)]
            w.evals = self._evaluate(w, req, today)
            cov = sourcing.coverage(req, w.evals)
        w.cost = self._calc_cost(w)
        # 2026-11-23 (지인 의견): 후보 판정 표 위에도 그 공고의 상태·예산·마감 (공고번호 없이 조건만 넣었으면 없음)
        bid_head = None
        if bid:
            bv = bid.view(today)
            bid_head = {"bid_id": bid.bid_id, "title": bid.title, "status": bv["status"], "deadline": bid.deadline,
                        "budget": bid.budget or (req.computed_total() if req else None)}
        blocks = pre + [
            {"type": "text", "md": f"**{req.title or req.bid_id or '입력 조건'}** 조건을 추출하고 후보 {len(w.evals)}개를 판정했어요."
                                   + (f" 도매몰·근거 묶음에 맞는 후보가 모자라 쿠팡·네이버 검색으로 {discovered}개를 더 찾았어요"
                                      " (공개 판매가 관측 — 견적 아님, 쿠팡 결과는 저장하지 않음)." if discovered else "")},
            {"type": "requirement", "rows": self._req_rows(req), "missing": self._missing_labels(req, bid),
             "total": req.computed_total()},
            *([{"type": "notice", "tone": "info",
                "md": f"공고 품목 **{req.item}** 로 후보를 골랐어요 — 이름에 "
                      f"{'·'.join(bid_docs.item_keywords(req.item)[:4])} 이(가) 없는 상품 "
                      f"{sum(1 for e in w.evals if any(c.key == 'item' and c.status == 'FAIL' for c in e.checks))}개는 "
                      "'공고 품목과 다른 상품'으로 제외했어요 (제외 숨김을 끄면 보여요)."
                      + ("" if item_hits or discovered else
                         f" 저장된 상품·마켓 검색에서 **{req.item}** 후보를 찾지 못했어요 — '도매꾹에서 {bid_docs.item_keywords(req.item)[0]} 찾아줘' "
                         "또는 '공급사·상품 추천해줘'로 더 찾아보세요.")}] if req.item else []),
            {"type": "coverage", "rows": cov},
            *([{"type": "notice", "tone": "warn",
                "md": "공고에서 **품목 구성**(카테고리·종수)을 찾지 못해 모든 후보를 '확인 필요'로 두었고, 제안서 가격 근거표에는 "
                      "후보를 넣지 않습니다. 예: '생활용품 2종'처럼 품목을 말해 주거나 제안요청서를 첨부해 주세요."}]
              if not req.categories else []),
            dict(self._cand_block(w.evals), bid=bid_head),
            *([{"type": "notice", "tone": "warn",
                "md": "발주처 산출내역 문서(" + ", ".join(unread_price) + ")를 아직 못 읽어 아래 비용 분석은 **예정가격 구성(관리비·이윤·배송비)을 모르는 채** 한 것이에요 — "
                      "'첨부 다시 읽기' 또는 '첨부 직접 올리기'로 읽히면 반영돼요."}] if unread_price else []),
            self._cost_block(w.cost),
            {"type": "actions", "items": ["핵심 포인트는?", "리스크와 주의할 점은?", "공급사·상품 추천해줘", "제안서 작성해줘",
                                          "견적 요청서 만들어줘", "분석 리포트 열어줘"]},     # 2026-11-28 분석 뒤 바로 논의로
            # 2026-11-28: 예시 비용 명령 버튼(매입가 36000 …) 삭제 — 누르면 가짜 숫자가 들어간다
        ]
        return blocks

    def _suppliers(self, w, p, today):
        m = re.search(r"(?:G2B|legacy|bid)-[\w-]+|[A-Za-z가-힣]+-\d{6,8}", p)
        bid = bidstore.get(m.group(0)) if m else (bidstore.get(w.bid_id) if w.bid_id else None)
        cat = suppliers.category_from(p)
        if not cat and w.req and w.req.categories:
            cat = w.req.categories[0].name
        if not cat and bid:
            cat = suppliers.category_from(f"{bid.title} {bid.summary or ''}")
        rows = suppliers.supplier_rows(evidence.all_candidates(), cat)
        if cat and not rows:                      # 그 카테고리에 공급사가 없으면 전체를 보여 주되 그렇다고 말한다
            note_all = f"**{cat}** 공급사는 아직 근거 저장소에 없어요. 전체 공급사를 보여 드려요."
            rows, shown = suppliers.supplier_rows(evidence.all_candidates()), "전체"
        else:
            note_all, shown = None, cat or "전체"
        partners = suppliers.partner_rows()
        head = (f"**{bid.title}** 기준 " if bid else "") + f"{shown} 공급사 {len(rows)}곳 · 협력 후보 쇼핑몰 {len(partners)}곳이에요."
        blocks = [{"type": "text", "md": head}]
        if note_all:
            blocks.append({"type": "notice", "tone": "warn", "md": note_all})
        blocks.append({"type": "suppliers", "category": shown, "rows": rows, "partners": partners})
        blocks.append({"type": "notice", "md": "가진 근거(공급사 근거 저장소 · 협력 후보 허락 기록부)에서만 모았어요. 새 업체를 인터넷에서 찾아 지어내지 않았고, "
                                               "견적·공급 확인 전에는 모두 '확인 필요'예요."})
        actions = ["건강기능식품 공급사 보여줘", "식품 공급사 보여줘", f"도매꾹에서 {cat or '건강기능식품'} 찾아줘"]
        if w.req:
            actions = ["후보 더 찾아줘", "견적 요청서 만들어줘"] + actions
        blocks.append({"type": "actions", "items": actions})
        return blocks

    # 도매몰 검색어: 지시문에서 도구·동사 낱말을 걷어 낸 나머지.  없으면 카테고리 대표 검색어.
    WHOLESALE_QUERIES = {"건강기능식품": ["홍삼", "프로바이오틱스", "비타민"], "식품": ["선물세트", "견과류"],
                         "생활용품": ["타월 선물세트", "핸드크림"]}
    _TOOL_WORDS = re.compile(r"(?:도매꾹|도매매|도매몰|도매가|도매|위탁|검색|조회|찾아줘|찾아주세요|찾아봐|찾기|찾아|보여줘|보여주세요|"
                             r"해줘|해주세요|알려줘|알려주세요|공급사|공급업체|공급처|업체|판매자|상품|목록|리스트|모두|전부|둘|다|좀|"
                             r"쿠팡|네이버|제안|제안해|추천|추천해|주세요|과|와|및|적정|적당한|알맞은)")
    _GENERIC = re.compile(r"건강\s*기능\s*식품|건강\s*식품|건기식|식품|생활\s*용품|먹거리")
    _PARTICLE = re.compile(r"(?:에서|으로|에게|로|을|를|은|는|이|가|의|도)$")

    @classmethod
    def wholesale_keyword(cls, p: str) -> str:
        """'도매꾹에서 홍삼 찾아줘' → '홍삼'.  도구·동사 낱말과 조사를 걷어 내고, 카테고리 이름만 남으면 ''."""
        out = []
        for tok in re.sub(r"[.,!?~]", " ", p or "").split():
            t = cls._PARTICLE.sub("", tok) if len(tok) > 2 else tok
            t = re.sub(r"^(?:도매꾹|도매매|도매몰)(?:에서)?", "", t)
            if not t or cls._TOOL_WORDS.fullmatch(t) or cls._TOOL_WORDS.fullmatch(tok):
                continue
            out.append(t)
        kw = " ".join(out).strip()
        return "" if cls._GENERIC.fullmatch(kw.replace(" ", "")) or cls._GENERIC.fullmatch(kw) else kw

    def _wholesale(self, w, p, today):
        if not domeggook.api_key():
            return [{"type": "notice", "tone": "warn",
                     "md": "도매꾹 API 키가 설정되지 않았어요. .env 에 DOMEGGOOK_API_KEY 를 넣고 서버를 다시 시작해 주세요."}]
        both = bool(re.search(r"모두|둘\s*다|전부", p))
        markets = ["dome", "supply"] if both else (["supply"] if re.search(r"도매매|위탁", p) else ["dome"])
        cat = suppliers.category_from(p)
        kw = self.wholesale_keyword(p)               # 카테고리 이름만 남으면 '' → 대표 검색어로
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        item_q = bid_docs.search_words(bid.title if bid else (w.req.title if w.req else None))   # 2026-11-29 공고 품목 먼저
        queries = [kw] if kw else (item_q or self.WHOLESALE_QUERIES.get(cat or "건강기능식품", []))
        rows, errors, seen = [], [], set()
        for q in queries[:3]:
            for m in markets:
                try:
                    got = domeggook.search(q, m, size=10)
                except Exception as e:  # noqa: BLE001 — 한 검색이 실패해도 나머지는 보여 준다
                    errors.append(f"'{q}' {'도매꾹' if m == 'dome' else '도매매'} 검색 실패: {str(e)[:100]}")
                    continue
                for o in got:
                    c = domeggook.to_candidate(o, today)
                    if c.candidate_id in seen:
                        continue
                    seen.add(c.candidate_id)
                    evidence.upsert_candidate(c)
                    kind, label = suppliers.sale_type(c.price_kind, c.min_order_qty)
                    rows.append({"query": q, "mall": "도매꾹" if m == "dome" else "도매매", "name": o["title"],
                                 "seller": o["seller"], "price": o["price"], "moq": o["moq"], "sale_kind": kind,
                                 "sale_label": label, "business_only": o["business_only"], "ship": c.notes[-1],
                                 "url": o.get("url"), "thumb": o.get("thumb"), "category": c.category})
        sellers = len({r["seller"] for r in rows})
        where = " · ".join("도매꾹(도매)" if m == "dome" else "도매매(위탁)" for m in markets)
        blocks = [{"type": "text", "md": f"{where}에서 **{' · '.join(queries[:3])}** 검색 — 상품 {len(rows)}개 · 판매자 {sellers}곳이에요."}]
        for e in errors:
            blocks.append({"type": "notice", "tone": "warn", "md": e})
        blocks.append({"type": "wholesale", "rows": rows})
        blocks.append({"type": "notice", "md": "도매몰 단가는 **견적이 아니에요**. 근거 저장소에 '보류(HOLD)'로 넣었고, 판매자의 사업자 정보·"
                                               "건강기능식품 판매업 신고·공급 가능 수량은 따로 확인해야 해요. 도매꾹은 최소구매수량 이상일 때의 단가예요."})
        nxt = ["도매매에서 위탁 상품도 찾아줘" if markets == ["dome"] else "도매꾹에서 도매 상품 찾아줘",
               f"{cat or '건강기능식품'} 공급사 보여줘"]
        if w.req:
            nxt.append("견적 요청서 만들어줘")
        blocks.append({"type": "actions", "items": nxt})
        return blocks

    @staticmethod
    def _evaluate(w, req, today):
        """저장된 후보(근거 묶음·도매몰·네이버) + 이번 작업 공간의 쿠팡 후보(저장 안 함) + 직접 넣은 상품(2026-11-28)."""
        base = evidence.all_candidates()
        ids = {c.candidate_id for c in base}
        extra = [c for c in list(w.transient) + list(getattr(w, "manual", [])) if c.candidate_id not in ids]
        return evidence.evaluate_all(req, base + extra, today=today)

    def _discover(self, w, p, today):
        cats = [c for c in ("식품", "건강기능식품", "생활용품") if c in p] or None
        found = sourcing.discover(w.req, cats)
        n = len(found)
        keep = {c.candidate_id: c for c in w.transient + [c for c in found if sourcing.is_transient(c)]}
        w.transient = list(keep.values())
        w.evals = self._evaluate(w, w.req, today)
        return [{"type": "text", "md": f"마켓 검색으로 후보 {n}개를 추가/갱신했어요. 모두 공개 판매가 관측이므로 보류(HOLD)에서 시작합니다."},
                {"type": "coverage", "rows": sourcing.coverage(w.req, w.evals)}, self._cand_block(w.evals)]

    def _cost(self, w, p, today):
        t = p.replace(",", "")
        # 2026-11-11: 물류창고·택배·교환반품 예비·일반관리비·목표 이익률. 금액 뒤 '(가정)'·'(견적)'·'(계약)' 또는 문장에 '가정'이 있으면 그 근거로
        whole = None
        keymap = {"supply": r"(?:매입가|매입|공급가|상품비)", "packaging": r"포장", "warehouse": r"(?:물류\s*창고|창고)",
                  "shipping": r"(?:택배|배송)", "return_reserve": r"(?:교환|반품)(?:\s*예비(?:비)?)?",
                  "ops_cs": r"(?:운영|CS)", "admin_overhead": r"(?:일반\s*)?관리비", "other": r"기타"}
        for k, rx in keymap.items():
            if m := re.search(rx + r"(?:비)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(만)?\s*원?(?![\d.]*\s*%)\s*(?:\((가정|견적|계약)\))?", t):
                amt = int(float(m.group(1)) * (10000 if m.group(2) else 1))
                basis = m.group(3) or whole
                w.cost_inputs[k] = {"amount": amt, "basis": basis} if basis else amt
        if m := re.search(r"관리비\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%", t):
            w.admin_rate = float(m.group(1)) / 100
            w.cost_inputs.pop("admin_overhead", None)
        if m := re.search(r"(?:이윤|이익|마진)(?:률|율)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%", t):
            w.target_margin = float(m.group(1)) / 100
        if m := re.search(r"구축(?:비)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(만)?\s*원?", t):
            w.mall_build_total = int(float(m.group(1)) * (10000 if m.group(2) else 1))
        # 2026-11-29 회사 기준: 상담원 1인 1일 100,000원 · 사무실 한 곳 물류비 1회 100,000원 · 사람마다 택배 3,500원 (VAT 별도)
        from app.admin.b2b import cost_sheet as cs_

        tmp: dict = {}
        self.staff_delivery_from_text(p, tmp)
        n_ = (w.req.headcount if w.req else None) or None
        st, dv = tmp.get("staff") or {}, tmp.get("delivery") or {}
        if st.get("count") and st.get("days") and n_:
            total = st["count"] * st["days"] * (st.get("daily") or cs_.STAFF_DAILY)
            w.cost_inputs["ops_cs"] = {"amount": round(total / n_), "basis": f"상담원 {st['count']}명×{st['days']}일 {total:,}원÷{n_:,}"}
        if dv.get("mode") == "each":
            w.cost_inputs["shipping"] = {"amount": dv.get("parcel") or cs_.PARCEL_FEE, "basis": "회사 기준 · 사람마다 택배"}
        elif dv.get("mode") == "office" and n_:
            trips = dv.get("trips") or 1
            w.cost_inputs["shipping"] = {"amount": round((dv.get("office_fee") or cs_.OFFICE_FEE) * trips / n_),
                                         "basis": f"회사 기준 · 사무실 {trips}회÷{n_:,}"}
        w.cost = self._calc_cost(w)
        return [{"type": "text", "md": "비용 구조를 회사 기준(관리비 = 구매비용 × 10%, 이윤 = (구매비용 + 관리비) × 5%)으로 다시 계산했어요. "
                                       "'관리비 8%'·'이윤 3%'처럼 말하면 이 작업에서만 비율을 바꿔요. 입력하지 않은 항목은 '미확인'으로 남겨 이익을 확정하지 않습니다. "
                                       "'(가정)'으로 넣은 값이 있으면 이익은 추정이에요."},
                self._cost_block(w.cost)]

    def _rfq(self, w, p, today):
        from app.admin.b2b import giftshops as G

        evs = [e for e in w.evals if not e.candidate.is_sample]
        if w.picked:                                  # 2026-11-30 제안서에 넣은(고른) 상품만 — 고른 게 없으면 전체
            evs = [e for e in evs if e.candidate.candidate_id in set(w.picked)] or evs
        drafts = rfq.drafts(w.req, evs)
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        prof = proposal.load_profile()
        val = lambda k: (prof.get(k) if isinstance(prof.get(k), str) and not str(prof.get(k)).startswith("[") else None)  # noqa: E731
        company = {"name": val("company_name"), "contact_name": val("contact_name"), "phone": val("contact_phone"), "email": val("contact_email")}
        occ = []
        if bid and (bid.attachments or bid.summary):
            occ = [r["label"] for r in ((bid_docs.facts(bid).get("price_table") or {}).get("value") or {}).get("rows") or []]
        by_sup = {}
        for e in evs:
            by_sup.setdefault(e.candidate.supplier, []).append(e.candidate)
        for d in drafts:                              # 기념품몰은 연락처와 굿즈용 요청서(수량 구간·로고 인쇄·개별 포장·개별 배송)
            if G.shop_of(d["supplier"]):
                d["contact"] = G.contact_lines(d["supplier"])
                d["text"] = G.quote_text(d["supplier"], [{"name": c.name, "price": c.observed_price, "moq": c.min_order_qty, "url": c.url}
                                                         for c in by_sup.get(d["supplier"], [])],
                                         bid_title=bid.title if bid else None, headcount=w.req.headcount if w.req else None,
                                         occasions=occ, company=company, today=today)
        return [{"type": "text", "md": f"공급사별 견적 요청 초안 **{len(drafts)}건**입니다" + (" (제안서에 넣은 상품 기준)" if w.picked else "")
                 + ". 자동 발송하지 않아요 — 검토 후 직접 보내세요."},
                {"type": "rfq", "drafts": drafts}]

    def _report(self, w, p, today):
        html_ = report.render(w.req, w.evals, sourcing.coverage(w.req, w.evals), w.cost,
                              rfq.drafts(w.req, [e for e in w.evals if not e.candidate.is_sample]), today)
        name = self._save(w, "report", html_, "html")
        return [{"type": "text", "md": "분석 리포트를 만들었어요."},
                {"type": "docs", "items": [{"label": "분석 리포트 (HTML)", "href": f"/admin/b2b/files/{name}"}]}]

    # ── 공고 사실 · 첨부 · 산출 내역서 · 부자재 업체 (2026-11-29 한전KDN 천일염 공고 피드백) ─────────────
    DOCS_RE = re.compile(r"첨부|규격서|제안\s*요청서|과업\s*지시서|공고\s*(?:파일|문서|원문)\S*\s*(?:보|확인|읽|열|목록|찾)")
    COST_RE = re.compile(r"산출\s*내역|원가\s*(?:계산|표|산출)|얼마\s*(?:가\s*)?남|남는\s*(?:돈|금액)|투찰\s*단가|단가\s*산출|"
                         r"이윤\s*(?:계산|얼마)|관리비\s*(?:계산|얼마)|상담원\s*\d|인건비|물류비|택배비|사무실\s*(?:한\s*곳|배송)|"
                         r"(?:개별|사람마다|각자)\s*택배")
    PACK_RE = re.compile(r"(?:포장|스티커|쇼핑\s*백|케이스|부자재|인쇄)\S*\s*(?:제작\s*)?(?:업체|공급사|회사)?\S*\s*(?:찾|검색|알아|추천|보여)")
    EVAL_RE = re.compile(r"(?:제안서\s*)?평가\s*(?:기준|항목|표|방법)|심사\s*기준|배점")

    VENDOR_RE = re.compile(r"(?:포장|보자기|스티커|라벨|쇼핑\s*백|박스|케이스|부자재|인쇄|택배|물류)\S*\s*(?:\S+\s*)?(?:제작\s*)?(?:업체|거래처|회사)\S*\s*"
                           r"(?:리스트|목록|명단|연락처|정보|뽑|정리|알려|보여)")

    def _vendor_list(self, p: str) -> list[dict]:
        from app.admin.b2b import pack_vendors

        kinds = pack_vendors.kinds_in(p) or None
        rows = pack_vendors.vendors(kinds)
        m = pack_vendors.meta()
        label = "·".join(pack_vendors.KIND_LABEL[k] for k in kinds) if kinds else "부자재·포장"
        return [{"type": "text", "md": f"**{label}** 업체 {len(rows)}곳이에요 (확인일 {m['checked']}). 공개 홈페이지·서비스 페이지에서 확인한 "
                                       "연락처만 적었고, 못 찾은 값은 '확인 필요'로 두었어요. 단가·최소 수량·제작 기간은 견적으로 받아 산출 내역서에 넣어 주세요."},
                {"type": "vendors", "rows": rows, "kinds": kinds or [], "note": m["note"],
                 "csv": "/admin/b2b/api/pack-vendors.csv" + (f"?kinds={','.join(kinds)}" if kinds else "")},
                {"type": "actions", "items": ["산출 내역서 보여줘", "선물포장 업체 리스트", "스티커 제작 업체 리스트", "쇼핑백 업체 리스트"]}]

    KEYWORD_RE = re.compile(r"(?:기념품|선물|상품)?\s*키워드\s*(?:사전|보여|목록|학습|수요|갱신|추가|정확도|제안|순위)|^\s*(?:키워드|제외어)\s*추가\s*[:：]|"
                            r"^\s*라벨\s*[:：]|^\s*기념품\s*아님\s*[:：]")

    def _keywords(self, w: Workspace, p: str, today: date) -> list[dict]:
        from app.admin.b2b import gift_keywords as K

        d = K.dictionary()
        groups = list(d["groups"])
        out: list[dict] = []
        if m := re.match(r"\s*키워드\s*추가\s*[:：]\s*(.+?)\s*[>→]\s*(\S+)", p):
            try:
                K.add_keyword(m.group(1), m.group(2))
                out.append({"type": "text", "md": f"'{m.group(1)}'을(를) **{m.group(2)}** 키워드로 넣었어요. 다음 검색부터 써요."})
            except ValueError as e:
                return [{"type": "notice", "tone": "warn", "md": str(e)}]
        elif m := re.match(r"\s*제외어\s*추가\s*[:：]\s*(.+)", p):
            for x in re.split(r"[,·\s]+", m.group(1)):
                if x:
                    K.add_exclude(x)
            out.append({"type": "text", "md": f"제외어로 넣었어요: {m.group(1)} — 이 말이 든 상품은 후보에서 빠져요."})
        elif m := re.match(r"\s*라벨\s*[:：]\s*(.+?)\s*[=→>]\s*(\S+)", p):
            K.add_label(m.group(1), m.group(2) if m.group(2) in groups else None, True)
            out.append({"type": "text", "md": f"정답으로 기록했어요: {m.group(1)} = {m.group(2)}"})
        elif m := re.match(r"\s*기념품\s*아님\s*[:：]\s*(.+)", p):
            K.add_label(m.group(1), None, False)
            out.append({"type": "text", "md": f"정답으로 기록했어요: {m.group(1)} — 기념품 아님"})
        if re.search(r"갱신|수요", p) and not out:
            try:
                r = K.refresh_demand(today)
                out.append({"type": "text", "md": f"네이버 데이터랩 쇼핑인사이트로 상품군 {r['groups']}개 키워드 수요를 새로 받았어요 (요청 {r['calls']}번). "
                                                  "최근 8주와 지난해 설날·근로자의날·추석 전 4주 클릭 추이예요 (상품군 안에서만 견주는 상대값)."})
                for e_ in r.get("errors") or []:
                    out.append({"type": "notice", "tone": "warn", "md": f"못 받은 상품군 — {e_}"})
            except Exception as e:  # noqa: BLE001
                out.append({"type": "notice", "tone": "warn", "md": f"수요를 못 받았어요 ({type(e).__name__}: {str(e)[:80]})"})
        if re.search(r"정확도", p):
            a = K.accuracy()
            out.append({"type": "text", "md": "정답을 단 상품이 아직 없어요 — 상품을 '넣기'하면 자동으로 쌓이고, '라벨: 상품명 = 주방용품', '기념품 아님: 상품명'으로 직접 달 수 있어요."
                        if not a["n"] else f"정답 {a['n']}개 기준 — 기념품 여부 맞음 **{a['gift_acc']:.0%}**"
                        + (f", 상품군 맞음 **{a['group_acc']:.0%}** ({a['group_n']}개)" if a.get("group_acc") is not None else "")
                        + ("".join(f"\n- 틀림: {x['name'][:40]} — 정답 {x['label']}, 분류 {x['pred'] or '없음'}" for x in a["wrong"]))})
        if re.search(r"제안", p):
            sg = K.suggestions()
            lines = [f"- **{g}**: {', '.join(ws)}" for g, ws in sg["add"].items() if ws]
            out.append({"type": "text", "md": ("**키워드 추가 제안** (모아 둔 후보 이름에서 2번 이상 나온, 사전에 없는 낱말 — 승인한 것만 넣어요)\n" + "\n".join(lines)
                                               if lines else "추가할 키워드 후보가 아직 없어요 (후보 상품을 더 모으면 생겨요).")
                        + (f"\n\n**제외어 제안** (기념품이 아니라 뺀 상품 이름에 자주 나온 말): {', '.join(sg['exclude'])}" if sg["exclude"] else "")
                        + "\n\n넣으려면 '키워드 추가: 낱말 > 상품군', '제외어 추가: 낱말'."})
        occ = K.occasion_from(w.req, p + " " + ((w.req.title or "") if w.req else ""))
        dm = K.demand()
        rows = []
        for g in groups:
            rk = K.ranked(g, occ)
            rows.append({"group": g, "updated": (dm.get(g) or {}).get("updated"),
                         "items": [{k: r.get(k) for k in ("kw", "syn", "sub", "demand", "recent", "season", "adopted", "query", "custom")} for r in rk]})
        out.append({"type": "gift_keywords", "rows": rows, "occasion": occ, "exclude": d["exclude"], "modifiers": d.get("modifiers") or {},
                    "queries": K.queries(groups, occ)})
        out.append({"type": "actions", "items": ["키워드 수요 갱신", "키워드 추가 제안", "키워드 정확도", "기념품몰 상품 모아줘"]})
        return out

    GIFTSHOP_RE = re.compile(r"기념품\s*몰|기프트\s*몰|판촉물\s*(?:몰|업체)|굿즈\s*(?:몰|제작\s*업체)|시너지\s*기프트|기프트\s*한국|올가\s*코리아|"
                             r"신시어리|위펀|네오\s*기프트")

    def _giftshops(self, w: Workspace, p: str, today: date) -> list[dict]:
        """업체 목록(연락처·모으는 방식) + '모아줘'면 검색어(말한 품목 또는 공고 상품군)로 상품을 모아 DB 에 저장."""
        from app.admin.b2b import giftshops as G

        self._ensure_req(w, today)
        rows = [{**{k: s_.get(k) for k in ("id", "name", "company", "url", "kind", "phone", "email", "biz_no", "address", "quote_url")},
                 "collect": {"search": "검색 결과로 모음", "catalog": "카탈로그로 모음"}.get(s_["collect"] or "", s_.get("why_not") or "모으지 않음")}
                for s_ in G.SHOPS]
        out: list[dict] = []
        if re.search(r"모아|수집|가져와|저장|긁어|크롤", p):
            kws = [k for k in sourcing_chat.keywords(re.sub(self.GIFTSHOP_RE, " ", p)) if not re.search(r"모아|수집|상품|저장|가져", k)]
            queries = [" ".join(kws[:2])] if kws else (sourcing_chat.group_queries(w.req) or ["기념품 선물세트"])
            b = w.req.budget_per_person if w.req else None
            try:
                res = G.collect(queries, int(b * 0.2) if b else None, b, today=today)
            except Exception as e:  # noqa: BLE001
                return [{"type": "notice", "tone": "warn", "md": f"기념품몰 상품을 모으지 못했어요 ({type(e).__name__})."}]
            shops_ = ", ".join(f"{k} {v}개" for k, v in res["by_shop"].items()) or "없음"
            out.append({"type": "text", "md": f"기념품몰에서 상품 **{res['count']}개**를 모아 후보 DB 에 저장했어요 ({shops_}). "
                                              f"검색어: {', '.join(queries)}" + (f" · 가격 {int(b * 0.2):,}~{b:,}원" if b else "")
                                              + ". 이제 '공급사·상품 추천해줘'에 함께 나와요."})
            for n in res["notes"]:
                out.append({"type": "notice", "tone": "warn", "md": n})
            items = sorted(res["candidates"], key=lambda c: (c.supplier, c.observed_price or 0))
            out.append({"type": "gift_items", "rows": [{"name": c.name, "shop": c.supplier, "price": c.observed_price, "moq": c.min_order_qty,
                                                         "notes": c.notes[1:], "url": c.url, "id": c.candidate_id} for c in items[:60]],
                        "total": len(items)})
        else:
            out.append({"type": "text", "md": f"기업 기념품·판촉물·굿즈 몰 {len(G.SHOPS)}곳이에요. 공개된 사업자 정보로 연락처를 적었고, robots.txt 가 허용하는 곳만 상품을 모아요. "
                                              "'기념품몰 상품 모아줘'(공고 상품군으로) 또는 '텀블러 기념품몰에서 모아줘'처럼 말해 주세요."})
        out.append({"type": "giftshops", "rows": rows})
        out.append({"type": "actions", "items": ["기념품몰 상품 모아줘", "공급사·상품 추천해줘", "견적 요청서 만들어줘"]})
        return out

    FRESH_RE_ = re.compile(r"도매\s*(?:가격|가|시세)|경락|중도매|가락\s*시장|"
                           r"(?:과일|농산물|청과|신선\s*식품|사과|샤인\s*머스[캣켓]|감귤|한라봉|레드향|천혜향|단감|곶감|키위)"
                           r"\S{0,6}\s*(?:\S+\s*){0,3}?(?:상품|추천|분석|시세|가격)(?!\s*\d)")

    def _farm_price(self, w: Workspace, p: str, today: date) -> list[dict]:
        """과일·농산물 — ① 도매시장(서울가락) 경락가로 품목별 kg당 시세·선물 기준 원물가 ② 중도매인·산지 표기 상품 후보.
        경락가는 중도매인이 사는 값(우리 매입가 아님) · 상품은 공개 판매가(견적 아님). 후보는 '1번 넣어줘'로 제안서에 넣는다."""
        from app.admin.b2b import wholesale as W

        req = w.req
        b = req.budget_per_person if req else None
        vat_in = req.vat_included if req else None
        ex = (round(b / 1.1) if vat_in else b) if b else None
        inc = (b if vat_in else round(b * 1.1)) if b else None
        out: list[dict] = []
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        groups = re.findall(r"[①-⑧]\s*([가-힣]+)", (bid.summary if bid else "") or "")
        if groups:
            fresh = next((g for g in groups if "신선" in g), None)
            out.append({"type": "text", "md": f"이 공고는 한 품목 선물세트가 아니라 **{len(dict.fromkeys(groups))}개 상품군**"
                        f"({', '.join(dict.fromkeys(groups))})에서 고르는 통합구매예요. 과일·농산물은 "
                        f"**{fresh or '신선식품'}** 상품군 몫이에요 — 공고가 정한 최소 품목 수를 채우는 후보로 봐 주세요."})
        try:
            bd = W.board(p, ex, today=today)
        except W.WholesaleError as e:
            bd = None
            out.append({"type": "notice", "tone": "warn", "md": f"도매시장 경락가를 못 받았어요: {e}"})
        except Exception as e:  # noqa: BLE001 — 네트워크
            bd = None
            out.append({"type": "notice", "tone": "warn", "md": f"도매시장 경락가를 못 받았어요 ({type(e).__name__}). 잠시 뒤 다시 해 주세요."})
        if bd:
            from app.admin.b2b import wholesalers as WS

            out.append({"type": "farm_price", **bd, "budget": b, "vat": "포함" if vat_in else "별도" if vat_in is False else "미확인",
                        "shops_meta": WS.meta(), "has_ws": bool(w.id)})
        # 상품 후보: 품목을 말했으면 그 품목, 아니면 오늘 거래가 있고 회사 기준에 들어오는 품목 위주 6개
        named = W.pick_items(p)
        if named is W.GIFT_ITEMS and bd:
            order = [r["item"] for r in bd["rows"] if r["summary"]]
            fits = [n for n in order if any(r["item"] == n and (r["gift"] or {}).get("fit") for r in bd["rows"])]
            pick = (fits + [n for n in order if n not in fits])[:6]
            named = [s for s in W.GIFT_ITEMS if s["name"] in pick]
        prods = W.products(named, inc)
        sm = {r["item"]: r for r in (bd or {}).get("rows", [])}
        chosen = set(w.picked)
        w.shortlist, cards = [], []
        for k, g in enumerate(prods, 1):
            f = W.fit_product(g["price"], ex)
            ref = (sm.get(g["item"]) or {}).get("gift") or {}
            why = (f"{g['item']} · {g['channel']} · 공개가 {g['price']:,}원 + 택배 {W.PARCEL:,}원 → 회사 기준 단가 {f['unit']:,}원"
                   + (f" (공급가액 {ex:,}원 {'안' if f['fit'] else '초과'})" if ex else ""))
            if ref.get("raw_hi"):
                why += (f" · 경락 원물가(상위 10%, {ref['kg']:g}kg) {ref['raw_hi']:,}원"
                        f" → 중도매 매입 예상 {ref['buy']:,}원(+{ref['margin']:.0%})")
            check = "판매자 표기만 보고 고른 것 — 사업자·중도매인 허가, 등급·중량·선물 포장, 계약 기간 중 공급(제철 대체)을 견적으로 확인"
            tags = [g["channel"], "회사 기준 적합" if f["fit"] else "회사 기준 초과" if f["fit"] is False else "예산 미확인"]
            c = g["cand"]
            w.shortlist.append({"n": k, "cand": c.model_dump(mode="json"), "why": why, "check": check, "tags": tags, "decision": "HOLD"})
            cards.append(sourcing_chat.card(k, c, why, check, tags, "HOLD", c.candidate_id in chosen))
        if c_ := [c for c in (g["cand"] for g in prods) if sourcing.is_transient(c)]:
            keep = {c.candidate_id: c for c in w.transient}
            keep.update({c.candidate_id: c for c in c_})
            w.transient = list(keep.values())
        if cards:
            n_w = sum(g["channel"] == "도매시장 유통 표기" for g in prods)
            n_f = sum(g["channel"] == "산지 직송 표기" for g in prods)
            out.append({"type": "text", "md": f"**과일·농산물 상품 후보 {len(cards)}개** — 도매시장(가락·중도매인·청과) 표기 {n_w}개, 산지 직송 표기 {n_f}개, "
                                              f"나머지는 일반 판매예요. 예산(VAT 포함 {inc:,}원) 안의 것만 모았어요." if inc else
                                              f"**과일·농산물 상품 후보 {len(cards)}개** (예산을 몰라 가격으로 거르지 않았어요)."})
            out.append({"type": "sourcing", "rows": cards, "picked": len(w.picked), "has_req": w.req is not None})
        else:
            out.append({"type": "notice", "tone": "warn", "md": "도매꾹·온라인 판매처에서 조건에 맞는 과일 선물세트를 찾지 못했어요 (키가 없거나 검색 실패일 수 있어요)."})
        out.append({"type": "notice", "md": "경락가는 도매시장 낙찰가(중도매인이 사는 값)라 우리 매입가가 아니에요 — 중도매인·산지 견적으로 확정해 주세요. "
                                           f"중도매인 연락처는 서울시농수산식품공사 '가락몰 시설정보'(상호·위치·연락처·취급부류) 공공데이터로 받을 수 있어요: {W.GARAK_SHOPS}"})
        acts = ["1번 넣어줘", "사과 도매가격 보여줘", "샤인머스캣 중도매인 상품", "한라봉 도매가격", "산출 내역서 보여줘"]
        return out + [{"type": "actions", "items": acts}]

    def farm_rfq(self, wid: str | None, shop_ids: list[str], items: list[dict], show_target: bool = False,
                 today: date | None = None) -> list[dict]:
        """2026-11-30 고른 중도매인·청과 점포마다 과일 선물세트 견적 요청서 (발송하지 않음 — 복사·내려받기)."""
        from app.admin.b2b import wholesalers as WS

        w = self.workspace(wid)
        today = today or date.today()
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        prof = proposal.load_profile()
        val = lambda k: (prof.get(k) if isinstance(prof.get(k), str) and not str(prof.get(k)).startswith("[") else None)  # noqa: E731
        company = {"name": val("company_name"), "contact_name": val("contact_name"), "phone": val("contact_phone"),
                   "email": val("contact_email")}
        occasions = []
        if bid:
            f = bid_docs.facts(bid) if (bid.attachments or bid.summary) else {}
            pt = (f.get("price_table") or {}).get("value") or {}
            occasions = [r["label"] for r in pt.get("rows") or []]
        items = [x for x in items if (x.get("item") or "").strip()][:12]
        if not shop_ids or not items:
            return [{"type": "notice", "tone": "warn", "md": "중도매인(점포)과 품목을 하나 이상 골라 주세요."}]
        out = []
        for sid in shop_ids[:10]:
            shop = WS.get(sid)
            if not shop:
                continue
            q = WS.quote_request(shop, items, bid={"title": bid.title} if bid else None, company=company,
                                 headcount=w.req.headcount if w.req else None, occasions=occasions,
                                 deadline=bid.deadline if bid else None, show_target=show_target, today=today)
            out.append({"type": "farm_rfq", **q})
        if not out:
            return [{"type": "notice", "tone": "warn", "md": "고른 점포를 목록에서 찾지 못했어요. 목록을 다시 열어 주세요."}]
        todo = out[0].get("todo") or []
        head = {"type": "text", "md": f"**견적 요청서 {len(out)}통**을 만들었어요 (발송하지 않음 — 복사하거나 내려받아 보내 주세요)."
                + (" 우리 회사명·담당자·연락처가 비어 있어요 — b2b/data/company_profile.json 을 채우면 자동으로 들어가요." if todo else "")}
        return [head, *out]

    FEAS_RE = re.compile(r"타당성|적합성\s*(?:분석|목록|검토)|입찰\s*(?:가능성|해도\s*될|적합)|공고\s*별\s*(?:수익|남는|이익|마진)")

    @staticmethod
    def _missing_labels(req, bid) -> list[str]:
        """누락 조건 — 첨부를 모두 읽고도 없으면 '공고에 없음', 덜 읽었으면 '아직 찾지 못함' (GPT 검토 11-29)."""
        miss = req.missing()
        if not bid or not miss:
            return miss
        read = {str(a.get("name")) for a in bid.attachments}
        unread = [d for d in bid.documents if d.get("name") not in read
                  and not any(x.startswith(str(d.get("name")) + " › ") for x in read)]
        tag = "공고에 없음" if bid.documents and not unread else f"아직 찾지 못함 · 첨부 {len(unread)}개 안 읽음" if unread else "아직 찾지 못함"
        return [f"{m} ({tag})" for m in miss]

    FRESH_RE = re.compile(r"신선|과일|농산|정육|축산|수산|한우|육류|채소|청과")
    GENERIC_DROP = {"choice": re.compile(r"선택형|1인\s*1선택|선택\s*쏠림|교환처"),
                    "fresh": re.compile(r"신선|보냉|냉장|냉동|해동|변질|방치|온도")}

    def _conditions_block(self, bid, req) -> dict:
        """공고 조건을 세 칸으로 — ① 공고에서 확인된 사항(원문 출처) ② 확인이 필요한 사항(문서 간 불일치·못 읽은 문서·못 찾은 값)
        ③ 유형별 일반 안내(공고 조건 아님 — 이 공고와 맞지 않는 항목은 뺀다). '공고에 없음'과 '아직 찾지 못함'을 나눈다."""
        f = bid_docs.facts(bid) if (bid.attachments or bid.summary) else {}
        v = lambda k: (f.get(k) or {}).get("value")  # noqa: E731
        src = lambda k: (f.get(k) or {}).get("source") or ""  # noqa: E731
        won_ = lambda n: f"{n:,}원"  # noqa: E731
        conf: list[dict] = []

        def add(label, value, key):
            if value not in (None, "", []):
                conf.append({"label": label, "value": value if isinstance(value, str) else ", ".join(map(str, value)), "source": src(key)})

        add("계약 방법", v("contract_method"), "contract_method")
        add("낙찰 방식", v("award_rule") or v("award_method"), "award_rule" if v("award_rule") else "award_method")
        add("계약 구분", v("contract_type"), "contract_type")
        add("투찰 방식", v("bid_format"), "bid_format")
        if v("unit_price"):
            add("추정(예정) 단가", f"{won_(v('unit_price'))} (VAT {v('unit_vat') or '기준 미확인'})", "unit_price")
        pt = v("price_table")
        if pt and not v("unit_price"):
            add("항목별 예정단가", " · ".join(f"{r['label']} {r['qty'] or '-'}×{(r['unit'] or 0):,}" for r in pt["rows"][:6])
                + (f" (VAT {pt['vat']})" if pt.get("vat") else ""), "price_table")
        add("추정 수량", f"{v('quantity'):,}개" if v("quantity") else None, "quantity")
        if v("est_price"):
            add("추정가격", f"{won_(v('est_price'))} (VAT {v('est_vat') or '기준 미확인'})", "est_price")
        if v("budget"):
            add("배정예산", f"{won_(v('budget'))}" + (f" (VAT {v('budget_vat')})" if v("budget_vat") else ""), "budget")
        add("공급가격에 포함", v("inclusions"), "inclusions")
        for label, key in (("계약 기간", "period"), ("발주 방식", "order_way"), ("배송지", "delivery_place"), ("소비기한", "shelf_life"),
                           ("품질 보증", "warranty"), ("하자보증금율", "defect_rate"), ("견본품", "sample"), ("제출 서류", "documents_required")):
            add(label, v(key), key)
        for q in v("qualifications") or []:
            add("참가 자격", q, "qualifications")
        seen_specs: list[str] = []
        for sp in v("specs") or []:            # 평가표·규격서에 같은 규격이 다른 말로 두 번 나오는 것 하나로
            core = re.sub(r"\([^)]*\)|여부|이상|[\s:·]|원산지|제품구성", "", sp)
            if any(core in o or o in core for o in seen_specs):
                continue
            seen_specs.append(core)
            add("규격", sp, "specs")
        if v("evaluation"):
            add("제안서 평가", f"{len(v('evaluation'))}항목 — {v('evaluation_method') or ''}".strip(" —"), "evaluation")

        check: list[str] = []
        tk, cm = v("title_kind"), v("contract_method")
        if tk and cm and re.match(r"제한|지명|수의", cm) and cm[:2] not in tk:
            check.append(f"공고명은 '[{tk}]'인데 제안요청서 계약 방법은 **{cm}** — 참가 자격 제한 확인")
        if v("bid_format_vat") == "포함" and v("unit_vat") == "별도" and v("unit_price"):
            q = v("quantity")
            check.append(f"단가는 VAT 별도({won_(v('unit_price'))})인데 투찰은 **VAT 포함 총액** — 투찰 금액 = 단가 × 수량 × 1.1"
                         + (f" (예정 상한 {won_(round(v('unit_price') * q * 1.1))})" if q else ""))
        if v("est_price") and v("budget") and v("budget_vat") != "포함" and abs(v("budget") - v("est_price")) > 10:
            check.append(f"추정가격 {won_(v('est_price'))}과 배정예산 {won_(v('budget'))}이 달라요 — VAT 포함 여부 확인")
        bd = (bid.deadline or "")[:10]
        if req and req.deadline and bd and req.deadline.isoformat() != bd:
            check.append(f"입찰 마감이 공고 정보 {bd}와 본문 {req.deadline.isoformat()}로 달라요 — 공고 정보 기준으로 보고, 본문 날짜는 계약·납품 기한일 수 있어요")
        for d in v("price_docs_unread") or []:
            check.append(f"산출내역 문서를 아직 못 읽었어요: {d} — 가격 분석의 미확인 근거")
        from app.admin.b2b import cost_sheet as cs_

        dg = cs_.delivery_guess(f)
        if dg.get("split"):                               # 2026-11-30 사용자: 배송 횟수는 정하지 않고 입찰 리스크로
            q = v("quantity") or (req.headcount if req else None)
            lo = round(dg["office_fee"] / q) if q else None
            hi_trips = -(-q // dg["min_order"]) if q and dg.get("min_order") else None
            hi = round(dg["office_fee"] * hi_trips / q) if hi_trips else None
            check.append("**입찰 리스크** — 분할 발주라 배송 횟수가 정해지지 않았어요. 사무실 한 곳 1회 100,000원 기준 물류비 1개당 "
                         + (f"{lo:,}원(1회)" if lo else "?") + (f" ~ {hi:,}원({hi_trips}회 · 최소 발주 {dg['min_order']}개씩)" if hi else "")
                         + " — 산출 내역서에서는 미확인으로 둬요.")
        read = {str(a.get("name")) for a in bid.attachments}
        unread = [d.get("name") for d in bid.documents if d.get("name") not in read
                  and not any(x.startswith(str(d.get("name")) + " › ") for x in read)]
        all_read = bool(bid.documents) and not unread
        def gone(what):
            return f"{what} — " + ("**공고에 없음** (첨부를 모두 읽었어요)" if all_read
                                   else f"아직 찾지 못함 (첨부 {len(unread)}개 안 읽음)" if unread else "아직 찾지 못함 (첨부 없음 — 제안요청서를 올려 주세요)")
        if not (v("unit_price") or pt or (req and req.budget_per_person)):
            check.append(gone("단가·1인 예산"))
        if not (v("quantity") or (req and req.headcount)):
            check.append(gone("수량·인원"))
        if not (v("delivery_place") or (req and req.delivery_business_days)):
            check.append(gone("납품 기한·장소"))
        if not v("evaluation"):
            check.append(gone("제안서 평가 기준"))

        cp = checkpoints.checkpoints(bid.title, bid.summary)
        drop = []
        if v("contract_type") == "단가계약" or (req and req.item):
            drop.append(self.GENERIC_DROP["choice"])           # 한 품목 단가계약 — 선택형·1인 1선택 안내는 맞지 않음
        if not self.FRESH_RE.search(" ".join([cp["bid_type"], (req.item if req else "") or "", bid.title or ""])):
            drop.append(self.GENERIC_DROP["fresh"])            # 신선식품이 아니면 보냉·방치 안내는 뺀다
        keep = lambda xs: [x for x in xs if not any(rx.search(x) for rx in drop)]  # noqa: E731
        general = {"bid_type": cp["bid_type"], "company_type": cp["company_type"], "requirements": keep(cp["requirements"]),
                   "strategies": keep(cp["strategies"]), "risks": keep(cp["risks"])}
        return {"type": "conditions", "confirmed": conf, "check": check, "general": general,
                "docs": {"total": len(bid.documents), "unread": unread}}

    @staticmethod
    def _saved_sheets() -> dict[str, dict]:
        """공고번호 → 가장 최근에 저장한 산출 내역서 (작업 파일에서)."""
        import json

        out: dict[str, tuple[float, dict]] = {}
        for f in proposal_review.ws_dir().glob("*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            bid_id, sheet = d.get("bid_id"), d.get("cost_sheet")
            if bid_id and sheet and (bid_id not in out or f.stat().st_mtime > out[bid_id][0]):
                out[bid_id] = (f.stat().st_mtime, sheet)
        return {k: v[1] for k, v in out.items()}

    def _feasibility(self, w: Workspace, p: str, today) -> list[dict]:
        """제안 타당성 분석 목록 — 입찰중 공고마다 예정 단가(VAT 기준) · 회사 기준 산출 단가(구매비용 + 관리비 10% + 이윤 5%,
        VAT 포함 공고면 VAT 붙여서) · 적합/초과 · 1개당 남는 돈 · 적합하려면 매입가 상한. 관리비·이윤은 내부 분석용."""
        from app.admin.b2b import cost_sheet

        show_all = bool(re.search(r"전체|마감|지난", p))
        saved = self._saved_sheets()
        rows = []
        for b in bidstore.list_bids():
            v = b.view(today)
            if b.verification == "legacy_unverified" or (not show_all and v["status"] not in ("입찰중", "마감임박")):
                continue
            f = bid_docs.facts(b) if (b.attachments or b.summary) else {}
            sheet = cost_sheet.merge(saved.get(b.bid_id), cost_sheet.template(f))
            req = b.requirement
            if not sheet.get("ceiling_unit") and req and req.budget_per_person:
                sheet["ceiling_unit"] = req.budget_per_person
                sheet["ceiling_vat"] = "포함" if req.vat_included else "별도" if req.vat_included is False else None
                sheet["quantity"] = sheet.get("quantity") or req.headcount
            r = cost_sheet.compute(sheet)
            unread = (f.get("price_docs_unread") or {}).get("value") or []
            if not r.get("ceiling_ex_vat"):
                verdict, why = "판단 불가", "예정 단가 미확인 — 공고 분석·첨부 읽기 필요"
            elif r.get("fit"):
                verdict = "적합" if r["fit"]["ok"] else "초과"
                why = f"우리 단가 {r['fit']['ours']:,}원 vs 예정 {r['fit']['ceiling']:,}원 (VAT {r['fit']['vat']})"
            elif r.get("ship_range"):                     # 2026-11-30 분할 발주 — 물류비 미정 (입찰 리스크)
                verdict = "확인 필요"
                parts = [f"{v['trips']}회면 {'적합' if v['ok'] else '초과'}(여유 {v['room']:,}원)" for v in r["ship_range"].values()
                         if v.get("ok") is not None]
                why = "물류비 미정(분할 발주 · 입찰 리스크) — " + " · ".join(parts)
            elif r.get("max_product") is not None:
                verdict = "확인 필요"
                why = f"상품 매입가 {max(r['max_product'], 0):,}원(VAT 별도) 이하면 적합"
            elif r.get("max_product_range"):
                verdict = "확인 필요"
                mr = r["max_product_range"]
                why = ("물류비 미정(분할 발주 · 입찰 리스크) — 상품 매입가 " + " ~ ".join(f"{max(v, 0):,}원" for v in mr.values())
                       + " 이하면 적합 (배송 횟수에 따라)")
            else:
                verdict = "확인 필요"
                why = "부대비용(" + ", ".join(m for m in r["missing"] if "상품" not in m)[:60] + ") 미입력"
            if sheet.get("ceiling_vat") is None and r.get("ceiling_ex_vat"):
                why += " · VAT 기준 미확인(별도로 봄)"
            if unread:
                why += " · 산출내역 문서 못 읽음"
            rows.append({"bid_id": b.bid_id, "title": b.title, "status": v["status"], "deadline": b.deadline,
                         "ceiling": sheet.get("ceiling_unit"), "ceiling_vat": sheet.get("ceiling_vat"),
                         "quantity": sheet.get("quantity"), "ours": (r.get("fit") or {}).get("ours"),
                         "room": (r.get("fit") or {}).get("room"), "keep_unit": r.get("keep_unit"),
                         "keep_total": (r.get("scenarios") or [{}])[0].get("keep"),
                         "max_product": r.get("max_product"), "missing": len(r["missing"]),
                         "saved": b.bid_id in saved, "verdict": verdict, "why": why, "risks": r.get("risks") or []})
        order = {"적합": 0, "확인 필요": 1, "초과": 2, "판단 불가": 3}
        rows.sort(key=lambda r: (order.get(r["verdict"], 9), str(r["deadline"] or "")))
        n = {k: sum(r["verdict"] == k for r in rows) for k in order}
        md = (f"제안 타당성 분석 — 공고 **{len(rows)}건**: 적합 {n['적합']} · 확인 필요 {n['확인 필요']} · 초과 {n['초과']} · 판단 불가 {n['판단 불가']}.\n\n"
              "기준(회사·내부용): 구매비용 + 관리비(구매비용 × 10%) + 이윤((구매비용 + 관리비) × 5%) ≤ 예정 단가. "
              "VAT 포함 공고는 우리 단가에 VAT 10%를 붙여 견줘요. 이 비율은 제안서에는 넣지 않아요.")
        acts = [f"{r['bid_id']} 산출 내역서 보여줘" for r in rows if r["verdict"] != "판단 불가"][:3] + \
               [f"{r['bid_id']} 분석해줘" for r in rows if r["verdict"] == "판단 불가"][:2]
        return [{"type": "text", "md": md}, {"type": "feasibility", "rows": rows}, {"type": "actions", "items": acts}]

    def _facts_route(self, w: Workspace, p: str, today) -> list[dict] | None:
        """첨부·산출 내역서·부자재 업체·평가 기준 — 공고가 있을 때만 (없으면 None → 다른 도구로)."""
        m = self.BID_ID_RE.search(p)
        bid = (bidstore.get(m.group(0)) if m else None) or (bidstore.get(w.bid_id) if w.bid_id else None)
        if bid is None:
            return None
        if self.COST_RE.search(p):
            return self._cost_sheet(w, bid, today, p=p)
        if self.PACK_RE.search(p):
            return self._pack_search(w, bid, p, today)
        if self.DOCS_RE.search(p):
            return self._docs(w, bid, today, read=True)
        if self.EVAL_RE.search(p):
            return self._docs(w, bid, today, read=True, focus="evaluation")
        return None

    def _read_docs(self, bid) -> tuple[object, list[dict]]:
        """아직 안 읽은 나라장터 첨부를 읽는다 (내려받기 실패는 결과에 남기고 넘어간다)."""
        if not bid.documents:
            return bid, []
        try:
            got = bid_docs.read_documents(bid.bid_id)
        except Exception as e:  # noqa: BLE001
            got = [{"name": "첨부", "ok": False, "error": f"{type(e).__name__}: {str(e)[:120]}"}]
        return bidstore.get(bid.bid_id) or bid, got

    def _facts_block(self, bid) -> dict:
        f = bid_docs.facts(bid)
        read = {str(a.get("name")) for a in bid.attachments}
        docs = [{"name": d.get("name"), "url": d.get("url"),
                 "read": d.get("name") in read or any(x.startswith(str(d.get("name")) + " › ") for x in read)}
                for d in bid.documents]
        extra = [{"name": a.get("name"), "url": None, "read": True, "chars": a.get("chars")} for a in bid.attachments
                 if not any(str(a.get("name")) == d["name"] or str(a.get("name")).startswith(str(d["name"]) + " › ") for d in docs)]
        return {"type": "bid_facts", "bid_id": bid.bid_id, "facts": bid_docs.facts_view(f), "docs": docs + extra}

    def _docs(self, w: Workspace, bid, today, read: bool = True, focus: str | None = None) -> list[dict]:
        w.bid_id = bid.bid_id
        got = []
        if read:
            bid, got = self._read_docs(bid)
        out = []
        ok = [g for g in got if g.get("ok") and not g.get("skipped")]
        bad = [g for g in got if not g.get("ok")]
        if ok:
            out.append({"type": "notice", "tone": "info", "md": f"나라장터 첨부 {len(ok)}개를 읽었어요: " + ", ".join(g["name"] for g in ok)})
        for g in bad:
            out.append({"type": "notice", "tone": "warn", "md": f"{g['name']} — {g.get('error')}. 아래 '첨부 직접 올리기'로 올려 주세요."})
        if not bid.documents and not bid.attachments:
            out.append({"type": "notice", "tone": "warn", "md": "이 공고에는 나라장터 첨부 링크가 없어요. 제안요청서·규격서·산출내역서를 아래에서 직접 올려 주세요 (HWP·HWPX·PDF·DOCX·XLSX·ZIP)."})
        blk = self._facts_block(bid)
        blk["focus"] = focus
        out.append(blk)
        if bid.requirement and (w.req is None or w.req.bid_id == bid.bid_id):
            w.req = bid.requirement                   # 첨부에서 읽은 단가·수량·VAT 기준으로 조건 갱신
        out.append({"type": "actions", "items": ["산출 내역서 보여줘", "포장·스티커 업체 찾아줘", "공급사·상품 추천해줘", "제안서 작성해줘"]})
        return out

    @staticmethod
    def staff_delivery_from_text(p: str, sheet: dict) -> list[str]:
        """'상담원 2명 20일' · '일당 12만원' · '사무실 한 곳 3회' · '사람마다 택배' · '택배비 4000원' → 산출 내역서 설정. 반환: 바꾼 것."""
        t = (p or "").replace(",", "")
        done = []
        st = dict(sheet.get("staff") or {})
        if m := re.search(r"상담(?:원|사)?\s*(\d+)\s*명", t):
            st["count"] = int(m.group(1))
            done.append(f"상담원 {st['count']}명")
        if m := re.search(r"(\d+)\s*일\s*(?:간|동안|투입|근무)?(?!\s*(?:이내|전|후|까지))", t) if re.search(r"상담", t) else None:
            st["days"] = int(m.group(1))
            done.append(f"{st['days']}일")
        if m := re.search(r"(?:일당|인건비|1인\s*1일)\D{0,6}(\d+(?:\.\d+)?)\s*(만)?\s*원", t):
            st["daily"] = int(float(m.group(1)) * (10000 if m.group(2) else 1))
            done.append(f"1인 1일 {st['daily']:,}원")
        if st:
            sheet["staff"] = st
        dv = dict(sheet.get("delivery") or {})
        if re.search(r"(?:개별|사람마다|각자|1인\s*1)\s*(?:택배|배송|발송)", t):
            dv.update(mode="each")
            done.append("사람마다 택배")
        elif re.search(r"사무실|한\s*곳|일괄\s*(?:배송|납품)", t):
            dv.update(mode="office")
            if m := re.search(r"(\d+)\s*(?:회|번|차)", t):
                dv["trips"] = int(m.group(1))
            done.append(f"사무실 한 곳 배송 {dv.get('trips') or 1}회")
        if m := re.search(r"택배(?:비)?\s*(?:1건|건당)?\D{0,4}(\d{3,6})\s*원", t):
            dv["parcel"] = int(m.group(1))
            done.append(f"택배 1건 {dv['parcel']:,}원")
        if m := re.search(r"물류비\D{0,6}(\d+(?:\.\d+)?)\s*(만)?\s*원", t):
            dv["office_fee"] = int(float(m.group(1)) * (10000 if m.group(2) else 1))
            done.append(f"사무실 1회 물류비 {dv['office_fee']:,}원")
        if dv:
            sheet["delivery"] = dv
        return done

    def _cost_sheet(self, w: Workspace, bid, today, sheet: dict | None = None, p: str = "") -> list[dict]:
        from app.admin.b2b import cost_sheet

        w.bid_id = bid.bid_id
        if not bid.attachments and bid.documents:
            bid, _ = self._read_docs(bid)
        f = bid_docs.facts(bid)
        prod = None
        evs = self._prop_evals(w) if w.req is not None and w.picked else []
        if evs:
            c = evs[0].candidate
            p_ = c.unit_price_quote or c.observed_price
            if p_:
                prod = {"name": f"{c.supplier} · {c.name}", "amount": round(p_ / 1.1) if c.price_kind in ("public_retail",) else p_,
                        "basis": "견적" if c.unit_price_quote else "가정"}
        fresh = cost_sheet.template(f, prod)
        if sheet is not None:
            w.cost_sheet = cost_sheet.clean(sheet)
        else:
            w.cost_sheet = cost_sheet.merge(w.cost_sheet or None, fresh)
        changed = self.staff_delivery_from_text(p, w.cost_sheet) if p else []
        res = cost_sheet.compute(w.cost_sheet)
        intro = ("공고·첨부에서 읽은 예정(추정) 단가와 포함 비용으로 산출 내역서를 만들었어요. 금액을 넣으면 바로 다시 계산해요 — "
                 "비어 있는 칸은 0원이 아니라 '미확인'이라 남는 돈을 확정하지 않아요.")
        if changed:
            intro = "산출 내역서에 반영했어요: " + " · ".join(changed) + ". " + intro
        return [{"type": "text", "md": intro}, {"type": "cost_sheet", "bid_id": bid.bid_id, **res,
                                                 "facts": {k: v["value"] for k, v in bid_docs.facts_view(f).items()
                                                           if k in ("item", "unit_price", "unit_vat", "quantity", "est_price", "budget",
                                                                    "budget_vat", "order_way", "inclusions", "contract_type")}},
                {"type": "actions", "items": ["포장·스티커 업체 찾아줘", "공급사·상품 추천해줘", "첨부 보여줘"]}]

    def cost_sheet_save(self, wid: str, sheet: dict, today: date | None = None) -> list[dict]:
        w = self.workspace(wid)
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        if bid is None:
            return [{"type": "notice", "tone": "warn", "md": "공고를 먼저 골라 주세요."}]
        out = self._cost_sheet(w, bid, today or date.today(), sheet=sheet)
        try:
            proposal_review.save_ws(w)
        except Exception:  # noqa: BLE001
            pass
        return out

    def cost_sheet_line(self, wid: str, key: str, amount: int, note: str = "", today: date | None = None) -> list[dict]:
        """부자재 검색 결과의 가격을 산출 내역서 한 줄에 (근거 '가정' — 견적 받기 전)."""
        w = self.workspace(wid)
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        if bid is None:
            return [{"type": "notice", "tone": "warn", "md": "공고를 먼저 골라 주세요."}]
        if not w.cost_sheet:
            self._cost_sheet(w, bid, today or date.today())
        sheet = dict(w.cost_sheet)
        sheet["lines"] = [dict(ln, amount=amount, basis="가정", note=note[:120]) if ln["key"] == key else ln for ln in sheet["lines"]]
        return self.cost_sheet_save(wid, sheet, today)

    def _pack_search(self, w: Workspace, bid, p: str, today) -> list[dict]:
        """공고가 '공급가격에 포함'이라 한 부자재(케이스·선물포장·쇼핑백·로고 스티커) 업체 후보 — 도매몰·온라인 판매처."""
        from app.admin.b2b import cost_sheet

        f = bid_docs.facts(bid)
        incl = (f.get("inclusions") or {}).get("value") or []
        keys = [k for rx, k, _ in cost_sheet.INCLUSION_KEYS if k not in ("ship", "mall") and (re.search(rx, p) or any(re.search(rx, x) for x in incl))]
        asked = [k for rx, k, _ in cost_sheet.INCLUSION_KEYS if k not in ("ship", "mall") and re.search(rx, p)]
        if re.search(r"부자재|포장(?!지)", p):                 # '포장·스티커 업체' — 공고가 포함하라는 부자재 모두
            asked = list(dict.fromkeys(keys + asked))
        keys = asked or keys or ["wrap", "bag", "sticker"]
        groups, errors = [], []
        for k in keys[:4]:
            label = next(lb for _, kk, lb in cost_sheet.INCLUSION_KEYS if kk == k)
            rows = []
            for q in cost_sheet.SEARCH.get(k, [])[:1]:
                try:
                    if domeggook.api_key():
                        for o in domeggook.search(q, "dome", size=6):
                            rows.append({"query": q, "mall": "도매꾹", "name": o["title"], "seller": o["seller"], "price": o["price"],
                                         "moq": o["moq"], "url": o.get("url"), "thumb": o.get("thumb")})
                    from app.admin.shared.markets.registry import MarketRegistry

                    for o in MarketRegistry().search(q, limit=4):
                        if o.is_sample:
                            continue
                        rows.append({"query": q, "mall": o.mall_label or o.mall, "name": o.title, "seller": o.mall_label or o.mall,
                                     "price": o.total_price or o.price, "moq": None, "url": o.url, "thumb": getattr(o, "image_url", None)})
                except Exception as e:  # noqa: BLE001
                    errors.append(f"'{q}' 검색 실패: {str(e)[:80]}")
            groups.append({"key": k, "label": label, "queries": cost_sheet.SEARCH.get(k, []), "rows": rows[:8]})
        out = [{"type": "text", "md": "공고에서 공급가격에 포함된다고 한 부자재 업체 후보예요: " + ", ".join(g["label"] for g in groups)
                + ". 가격은 견적이 아니에요 — 로고 인쇄·최소 제작 수량·제작 기간을 업체에 확인하고 산출 내역서에 넣어 주세요."},
               {"type": "pack_search", "groups": groups, "inclusions": incl}]
        from app.admin.b2b import pack_vendors

        vrows = pack_vendors.vendors(keys)
        if vrows:
            out.append({"type": "vendors", "rows": vrows, "kinds": keys, "note": pack_vendors.meta()["note"],
                        "csv": "/admin/b2b/api/pack-vendors.csv?kinds=" + ",".join(keys)})
        out += [{"type": "notice", "tone": "warn", "md": e} for e in errors]
        if not any(g["rows"] for g in groups):
            out.append({"type": "notice", "tone": "warn", "md": "검색 결과가 없어요 (도매꾹 API 키나 온라인 판매처 검색이 꺼져 있을 수 있어요). "
                                                               "검색어 링크로 직접 찾아본 뒤 산출 내역서에 금액을 넣어 주세요."})
        out.append({"type": "actions", "items": ["산출 내역서 보여줘", "도매꾹에서 쇼핑백 인쇄 찾아줘", "도매꾹에서 로고 스티커 인쇄 찾아줘"]})
        return out

    # ── 소싱 대화 (2026-11-29) ───────────────────────────────────
    def _source(self, w: Workspace, p: str, today) -> list[dict]:
        """AI 와 대화하며 공급사·상품 찾기 → 번호로 제안서에 넣기·빼기·비교·자세히."""
        pre: list[dict] = []
        m = self.BID_ID_RE.search(p)
        bid = (bidstore.get(m.group(0)) if m else None) or self._named_bid(p)
        if bid and bid.bid_id != w.bid_id:                 # 다른 공고 — 그 공고로 새로 (고른 상품·후보 목록도 새로)
            w.req, w.picked, w.shortlist, w.src_talk, w.src_query, w.stage = None, [], [], [], {}, "none"
            w.bid_id = bid.bid_id
            pre.append({"type": "bid_card", **bid.view(today)})
        self._ensure_req(w, today)
        cmd = sourcing_chat.command(p) if w.shortlist else None
        if cmd == "chosen" or (cmd is None and sourcing_chat.CHOSEN_RE.search(p)):
            return pre + self._src_chosen(w, today)
        if cmd:
            return pre + self._src_cmd(w, p, cmd, today)
        return pre + self._src_find(w, p, today)

    def _ensure_req(self, w: Workspace, today) -> None:
        """공고는 골랐는데 조건(인원·예산·품목)을 못 읽었어도 상품을 넣을 수 있게 — 빈 조건 초안으로 시작한다."""
        if w.req is None and w.bid_id and bidstore.get(w.bid_id):
            try:
                self._analyze(w, w.bid_id, today, draft=True)
            except Exception:  # noqa: BLE001 — 조건 읽기 실패가 소싱 대화를 막지 않는다
                pass

    def _src_find(self, w: Workspace, p: str, today) -> list[dict]:
        S = sourcing_chat
        req = w.req
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        prev = w.src_query or {}
        refine = bool(S.REFINE_RE.search(p)) and bool(prev)
        budget = req.budget_per_person if req else None
        lo, hi, plabel = S.price_range(p, budget)
        if refine and not re.search(r"\\d\\s*(?:만\\s*)?원", p):
            lo, hi, plabel = prev.get("lo"), prev.get("hi"), prev.get("plabel") or ""
            if re.search(r"더\\s*(?:싼|저렴)|가성비", p):
                base = hi or prev.get("top") or budget
                lo, hi = None, int(base * 0.8) if base else None
                plabel = f"{hi:,}원 이하" if hi else "더 저렴한 쪽"
            elif re.search(r"더\\s*(?:비싼|고급|좋은)|고급|프리미엄", p):
                base = hi or prev.get("top") or budget
                lo, hi = (int(base), None) if base else (None, None)
                plabel = f"{lo:,}원 이상" if lo else "더 고급스러운 쪽"
        kws = S.keywords(p)
        if not kws and (refine or not p.strip() or S.command(p) is None):
            kws = list(prev.get("kws") or [])
        want = list(dict.fromkeys((prev.get("prefs") or [] if refine else []) + S.prefs(p)))
        bid_text = f"{bid.title} {bid.summary or ''}" if bid else ""
        category = (suppliers.category_from(p) or (req.categories[0].name if req and req.categories else None)
                    or (prev.get("category") if refine else None) or suppliers.category_from(bid_text))
        pool, notes = S.gather(kws, category, stored=evidence.all_candidates(), extra=list(w.transient) + list(w.manual),
                               search=True, today=today, req=req)
        keep = {c.candidate_id: c for c in w.transient}
        keep.update({c.candidate_id: c for c in pool if sourcing.is_transient(c)})
        w.transient = list(keep.values())
        dec: dict[str, str] = {}
        if req is not None and pool:
            dec = {e.candidate.candidate_id: str(getattr(e.decision, "value", e.decision)) for e in evidence.evaluate_all(req, pool, today=today)}
        ranked = []
        for c in pool:
            d = dec.get(c.candidate_id)
            s, tags = S.score(c, kws, lo, hi, headcount=req.headcount if req else None, decision=d, want=want)
            ranked.append((c, s, tags, d))
        ranked.sort(key=lambda r: -r[1])
        inband = [r for r in ranked if "가격대 벗어남" not in r[2]]     # 2026-11-30 가격대를 크게 벗어난 상품은 추천에서 뺀다
        if inband and len(inband) < len(ranked):
            notes.append(f"가격대({plabel or '예산'})를 크게 벗어난 {len(ranked) - len(inband)}개는 추천에서 뺐어요.")
            ranked = inband
        if not kws and S.group_queries(req):           # 통합구매: 상품군이 고르게 섞이도록 상품군마다 돌아가며
            from app.admin.b2b.evidence import group_of

            by: dict[str, list] = {}
            for r in ranked:
                by.setdefault(group_of(r[0].name, r[0].category) or "기타", []).append(r)
            mixed = []
            while any(by.values()):
                for g in list(by):
                    if by[g]:
                        mixed.append(by[g].pop(0))
            ranked = mixed
        if not refine:
            w.src_talk = w.src_talk[-4:]
        w.src_query = {"kws": kws, "lo": lo, "hi": hi, "plabel": plabel, "category": category, "prefs": want,
                       "top": max((S.unit_price(c) or 0 for c, *_ in ranked[:10]), default=0) or None}
        what = " ".join(kws) or ("상품군별 선물 (" + "·".join(c.name for c in req.categories) + ")" if S.group_queries(req) else None) \
            or (sourcing.title_query(req) if req else None) or category or "공고 품목"
        if not ranked:
            return [{"type": "text", "md": f"**{what}**{f' · {plabel}' if plabel else ''} 로 찾은 후보가 없어요. "
                                           "다른 낱말(예: '홍삼 선물세트', '수건 세트', '견과류')이나 가격대로 다시 말해 주세요."},
                    *[{"type": "notice", "tone": "warn", "md": n} for n in notes],
                    {"type": "actions", "items": ["홍삼 선물세트 추천해줘", "생활용품 공급사 추천해줘", "넣은 상품 보기"]}]
        extra = {"가격대": plabel or "말 없음", "선호": ", ".join(want) or "말 없음",
                 "이미 제안서에 넣은 상품": [f"{e.candidate.supplier} · {e.candidate.name}" for e in w.evals
                                     if e.candidate.candidate_id in set(w.picked)][:8] or "없음"}
        if req is not None:
            extra["공고에서 읽은 조건"] = req.model_dump(include={"title", "headcount", "budget_per_person", "categories", "delivery_days",
                                                         "min_online_price"}, exclude_none=True, mode="json")
        ctx = bid_qa.build_context(bid, today, extra)
        hist = bid_talk.history_text(w.src_talk)
        res = S.ai_pick(p, ctx, ranked, hist)
        used_ai = res is not None
        res = res or S.rule_pick(ranked)
        chosen = set(w.picked)
        w.shortlist, cards = [], []
        for k, pk in enumerate(res["picks"], 1):
            c, _, tags, d = ranked[pk["i"]]
            w.shortlist.append({"n": k, "cand": c.model_dump(mode="json"), "why": pk["why"], "check": pk["check"], "tags": tags, "decision": d})
            cards.append(S.card(k, c, pk["why"], pk["check"], tags, d, c.candidate_id in chosen))
        names = ", ".join(f"{x['n']}. {x['cand']['name'][:30]}" for x in w.shortlist)
        w.src_talk = (w.src_talk + [{"q": p, "a": (res.get("summary") or "") + " 추천: " + names}])[-6:]
        src = sorted({S.source_of(c) for c, *_ in ranked})
        head = (f"**{what}**{f' · {plabel}' if plabel else ''}{' · ' + '·'.join(want) if want else ''} — 후보 {len(ranked)}개"
                f"({'·'.join(src)})에서 **{len(cards)}개**를 골랐어요" + (" (AI 추천)." if used_ai else " (규칙 점수 순)."))
        out = [{"type": "text", "md": head}]
        if used_ai and res.get("summary"):
            out.append({"type": "answer", "md": res["summary"]})
        elif not used_ai:
            why = f" ({S.LAST_ERROR})" if S.LAST_ERROR else ""
            out.append({"type": "notice", "tone": "warn", "md": f"AI 추천을 지금 쓸 수 없어{why} 가격대·근거 종류·최소구매로 점수를 매겨 골랐어요."})
        out.append({"type": "sourcing", "rows": cards, "picked": len(w.picked), "has_req": w.req is not None})
        for n in notes:
            out.append({"type": "notice", "tone": "warn", "md": n})
        out.append({"type": "notice", "md": "모은 후보(근거 저장소·직접 넣은 상품·도매꾹·온라인 판매처) 안에서만 골랐어요 — 공급사·가격을 지어내지 않아요. "
                                           "온라인 판매가·도매가는 **견적이 아니에요**. 넣은 상품은 공급사 견적·확약 전까지 제안서에 '[확인 필요]'로 표시돼요."})
        nxt = [x for x in res.get("next") or [] if not (len(cards) < 2 and "비교" in x)]
        nxt += ["1번 넣어줘"] + (["1번 2번 비교해줘"] if len(cards) >= 2 else []) + ["더 저렴한 것도 찾아줘", "넣은 상품 보기"]
        if w.picked:
            nxt.append("제안서 작성해줘" if w.stage == "none" else "제안서 다시 만들어줘")
        return out + [{"type": "actions", "items": list(dict.fromkeys(nxt))[:6]}]

    def _src_rows(self, w: Workspace, nums: list[int]) -> tuple[list[dict], list[int]]:
        by = {r["n"]: r for r in w.shortlist}
        return [by[n] for n in nums if n in by], [n for n in nums if n not in by]

    def _src_cmd(self, w: Workspace, p: str, cmd: str, today) -> list[dict]:
        S = sourcing_chat
        nums = S.numbers(p) or ([r["n"] for r in w.shortlist] if S.ALL_RE.search(p) else [])
        rows, miss = self._src_rows(w, nums)
        warn = [{"type": "notice", "tone": "warn", "md": f"{', '.join(map(str, miss))}번은 지금 후보 목록에 없어요 (1~{len(w.shortlist)}번)."}] if miss else []
        if not rows:
            return warn + [{"type": "sourcing", "rows": self._src_cards(w), "picked": len(w.picked), "has_req": w.req is not None}]
        if cmd == "compare" and len(rows) < 2:
            cmd = "detail"                                 # 비교할 둘째 후보가 목록에 없으면 있는 것만 자세히
        if cmd == "detail":
            out = []
            for r in rows:
                c = Candidate(**r["cand"])
                ev = next(iter(evidence.evaluate_all(w.req, [c], today=today)), None) if w.req else None
                card = S.card(r["n"], c, r.get("why", ""), r.get("check", ""), r.get("tags", []), r.get("decision"), c.candidate_id in w.picked)
                card["notes"] = c.notes
                if ev:
                    card["checks"] = [{"label": x.label, "status": str(getattr(x.status, "value", x.status)), "note": x.note or (x.question or "")}
                                      for x in ev.checks]
                out.append({"type": "sourcing", "rows": [card], "detail": True, "picked": len(w.picked), "has_req": w.req is not None})
            return warn + out + [{"type": "actions", "items": [f"{rows[0]['n']}번 넣어줘", "넣은 상품 보기", "다른 상품도 찾아줘"]}]
        if cmd == "compare":
            cards = [S.card(r["n"], Candidate(**r["cand"]), r.get("why", ""), r.get("check", ""), r.get("tags", []), r.get("decision"),
                            r["cand"]["candidate_id"] in w.picked) for r in rows]
            return warn + [{"type": "text", "md": f"{' · '.join(str(r['n']) + '번' for r in rows)} 비교예요. 가격은 견적이 아니라 관측가·도매가예요."},
                           {"type": "sourcing", "rows": cards, "compare": True, "picked": len(w.picked), "has_req": w.req is not None},
                           {"type": "actions", "items": [f"{rows[0]['n']}번 넣어줘", f"{rows[1]['n']}번 넣어줘", "넣은 상품 보기"]}]
        if w.req is None:
            return warn + [{"type": "notice", "tone": "warn", "md": "제안서에 넣으려면 먼저 **공고**를 골라 주세요 — 왼쪽 공고 목록을 누르거나 "
                                                                   "'G2B-… 공급사 추천해줘'처럼 공고번호와 함께 말해 주세요."},
                           {"type": "actions", "items": ["입찰중 공고 보여줘"]}]
        cands = [Candidate(**r["cand"]) for r in rows]
        notes = []
        if cmd == "add":
            for c in cands:
                if sourcing.is_transient(c):
                    if all(x.candidate_id != c.candidate_id for x in w.transient):
                        w.transient.append(c)
                else:
                    evidence.upsert_candidate(c)
            w.evals = self._evaluate(w, w.req, today)
            by = {e.candidate.candidate_id: e for e in w.evals}
            added, bad = [], []
            for c in cands:
                if c.candidate_id not in by:
                    continue
                if c.candidate_id not in w.picked:
                    w.picked.append(c.candidate_id)
                    try:                                   # 2026-11-30 ⑤ 고른 상품 = 기념품 정답 (상품군은 지금 분류)
                        from app.admin.b2b import gift_keywords as K
                        from app.admin.b2b.evidence import group_of

                        K.add_label(c.name, group_of(c.name, c.category), True)
                    except Exception:  # noqa: BLE001
                        pass
                added.append(c)
                e = by[c.candidate_id]
                if str(getattr(e.decision, "value", e.decision)) == "EXCLUDED":
                    bad.append(f"{c.name[:24]} ({', '.join(x.label for x in e.failed[:2])})")
            notes.append(f"{', '.join(c.name[:24] for c in added)} — 제안서에 넣을 상품으로 골랐어요 (지금 {len(w.picked)}개)."
                         + (" 이제부터 고른 상품만 제안서에 들어가요." if len(w.picked) == len(added) else ""))
            if bad:
                notes.append("공고 조건에서 탈락한 상품은 상품 구성안 표에 들어가지 않아요: " + "; ".join(bad))
        else:
            ids = {c.candidate_id for c in cands}
            gone = [c for c in cands if c.candidate_id in w.picked]
            w.picked = [x for x in w.picked if x not in ids]
            if gone:
                notes.append(f"{', '.join(c.name[:24] for c in gone)} — 제안서에서 뺐어요 (지금 {len(w.picked)}개"
                             + (", 비면 자동 선택)." if not w.picked else ")."))
            if len(gone) < len(cands):
                notes.append(", ".join(f"{r['n']}번" for r in rows if r["cand"]["candidate_id"] not in {c.candidate_id for c in gone})
                             + "은 제안서에 넣지 않은 상품이에요.")
            if not gone:
                return warn + [{"type": "notice", "tone": "warn", "md": " ".join(notes)}, *self._src_chosen(w, today)]
        note = " ".join(notes)
        if w.stage != "none":                              # 이미 만든 제안서가 있으면 내부 검토본을 바로 다시
            return warn + self._after_review_change(w, today, note)
        w.cost = self._calc_cost(w)
        return warn + [{"type": "notice", "tone": "info", "md": note}, *self._src_chosen(w, today, head=False)]

    def _src_cards(self, w: Workspace) -> list[dict]:
        return [sourcing_chat.card(r["n"], Candidate(**r["cand"]), r.get("why", ""), r.get("check", ""), r.get("tags", []),
                                   r.get("decision"), r["cand"]["candidate_id"] in w.picked) for r in w.shortlist]

    def _src_chosen(self, w: Workspace, today, head: bool = True) -> list[dict]:
        if w.req is not None and w.picked and not w.evals:
            w.evals = self._evaluate(w, w.req, today)
        by = {e.candidate.candidate_id: e for e in w.evals}
        nmap = {r["cand"]["candidate_id"]: r for r in w.shortlist}
        cards = []
        for i, cid in enumerate(w.picked, 1):
            e = by.get(cid)
            if not e:
                continue
            r = nmap.get(cid, {})
            cards.append(sourcing_chat.card(r.get("n") or 0, e.candidate, r.get("why", ""), r.get("check", ""), r.get("tags", []),
                                            str(getattr(e.decision, "value", e.decision)), True))
        out = []
        if head:
            out.append({"type": "text", "md": f"제안서에 넣을 상품 **{len(cards)}개**예요." if cards else
                        "아직 고른 상품이 없어요 (자동 선택). '건강식품 공급사 추천해줘'처럼 말하면 AI 가 후보를 골라 드려요."})
        if cards:
            out.append({"type": "sourcing", "rows": cards, "chosen_view": True, "picked": len(w.picked), "has_req": w.req is not None})
        items = ["제안서 작성해줘" if w.stage == "none" else "제안서 다시 만들어줘", "다른 상품도 찾아줘", "목록에서 상품 고르기"]
        return out + [{"type": "actions", "items": items if cards else ["건강식품 공급사 추천해줘", "생활용품 공급사 추천해줘"]}]


    # ── 장마다 본문: 미리보기 · AI 로 다른 본문 · 올린 본문 (2026-11-29) ─────────────
    def _chapter_prop(self, w: Workspace | None, chapter: dict, mode: str, occasion: str | None, form: str | None, today):
        """이 장 하나만 넣은 제안서 (표지·목차·이 장·마무리). 작업 중인 공고가 있으면 그 공고로, 없으면 예시 기관으로."""
        from app.admin.b2b import proposal_outline

        ch = {**chapter, "body": mode}
        ol = proposal_outline.clean_outline([ch]) or []
        if w is not None and w.req is not None:
            bid = bidstore.get(w.bid_id) if w.bid_id else None
            occ = self._occasion(w, bid)
            texts = (w.req.title, bid.title if bid else None, bid.summary if bid else None)
            fm = proposal_forms.resolve(w.form_id, occ.id, *texts)
            tpl = (proposal_templates.for_occasion(occ.id) if w.template_id in (None, "", "auto")
                   else proposal_templates.get(w.template_id))
            prop = proposal.build(w.req, self._prop_evals(w), profile=proposal.load_profile(), cost=w.cost, mode="internal",
                                  today=today, ai=(w.ai_last or {}).get("body") if w.ai_last else None, form=fm.id,
                                  occasion=occ.id, cover_style=w.cover_style, outline=ol, chosen=bool(w.picked))
            return proposal_review.apply_fills(prop, w.fills), tpl, occ.id
        occ_id, style = proposal_occasions.parse_choice(occasion or "")
        occ_id = occ_id or "general"
        fm = proposal_forms.resolve(form or "auto", occ_id).id
        tpl = proposal_templates.for_occasion(occ_id)
        return proposal_deck.sample(mode="internal", form=fm, occasion=occ_id, cover_style=style, outline=ol), tpl, occ_id

    def chapter_preview(self, wid: str | None, chapter: dict, mode: str, occasion: str | None = None,
                        form: str | None = None, today: date | None = None) -> tuple[str, int]:
        """(이 장 하나만 넣은 슬라이드 HTML, 이 장이 시작하는 쪽 번호)."""
        today = today or date.today()
        w = self.workspace(wid) if wid else None
        prop, tpl, _ = self._chapter_prop(w, chapter, mode, occasion, form, today)
        try:
            market = trends.analyze(today=today)
        except Exception:  # noqa: BLE001
            market = None
        first = next((s.id for s in prop.sections if not s.internal_only), "")
        start = next((n for n, sl in enumerate(proposal_deck.plan(prop, market), 1)
                      if sl.sid == first or (sl.kind == "tg" and sl.sid in ("", first))), 3)
        return proposal_deck.render(prop, tpl, market), start

    def chapter_regen(self, wid: str | None, chapter: dict, request: str = "", occasion: str | None = None,
                      form: str | None = None, today: date | None = None) -> dict:
        """AI 로 이 장의 다른 본문 — 고친 장(body='ai', ai=[요소])을 돌려준다. AI 를 못 쓰면 error."""
        from app.admin.b2b import proposal_chapter_body as CB

        today = today or date.today()
        w = self.workspace(wid) if wid else None
        prop, _, occ_id = self._chapter_prop(w, chapter, "claude", occasion, form, today)
        sec = next((s for s in prop.sections if not s.internal_only and re.sub(r"^\d+\.\s*", "", s.title) == chapter.get("title")), None)
        cur = list(sec.elements) if sec else []
        if w is not None and w.req is not None:
            bid = bidstore.get(w.bid_id) if w.bid_id else None
            extra = {"공고에서 읽은 조건": w.req.model_dump(exclude={"provenance"}, exclude_none=True, mode="json"),
                     "제안서에 넣은 상품": [f"{e.candidate.supplier} · {e.candidate.name}" for e in self._prop_evals(w)][:10] or "자동 선택",
                     "채운 값": w.fills or "없음"}
            ctx = bid_qa.build_context(bid, today, extra)
        else:
            ctx = ("[공고·작업 정보]\n예시 기관 미리보기 (실제 공고 아님) — 예시공사, 임직원 1,200명, 1인 50,000원, "
                   f"템플릿 {proposal_occasions.get(occ_id).name if proposal_occasions.get(occ_id) else occ_id}")
        els, note = CB.regenerate(chapter, ctx, cur, request)
        if not els:
            return {"ok": False, "error": CB.LAST_ERROR or "AI 본문을 만들지 못했어요"}
        out = {**chapter, "body": "ai", "ai": [e.model_dump() for e in els], "ai_note": note}
        return {"ok": True, "chapter": out, "note": note}

    # ── 그림 바꾸기 (2026-11-14) ─────────────────────────────────
    SLOT_WORDS = [("cover", r"표지|커버"), ("closing", r"마무리|감사|마지막\s*장|끝\s*장"), ("summary", r"요약"),
                  ("understanding", r"이해"), ("strategy", r"전략"), ("evaluation", r"평가"), ("compliance", r"요구\s*사항|대응표"),
                  ("products", r"상품|품목"), ("mall", r"폐쇄몰|쇼핑몰"), ("delivery", r"배송"), ("operations", r"운영"),
                  ("schedule", r"일정"), ("price", r"가격|단가"), ("risk", r"리스크|위험"), ("company", r"회사\s*소개|회사"),
                  ("questions", r"질문|확인\s*사항")]

    @staticmethod
    def _slot_label(sid: str, title: str = "") -> str:
        from app.admin.b2b import design_assets

        if sid in design_assets.SLOT_NAMES:
            return design_assets.SLOT_NAMES[sid]
        m = re.match(r"^(\d+)\.\s*(.+)$", title)
        return f"{int(m.group(1))}장 {m.group(2)}" if m else title or sid

    def _slot(self, w: Workspace, p: str) -> str | None:
        secs = (w.art_ctx or {}).get("sections") or []
        if m := re.search(r"@([a-z_]+)", p):
            return m.group(1)
        if m := re.search(r"(\d+)\s*장", p):
            n = int(m.group(1))
            hit = next((x["id"] for x in secs if re.match(rf"^0*{n}\.", x["title"])), None)
            if hit:
                return hit
        have = {x["id"] for x in secs} | {"cover", "closing"}
        for sid, rx in self.SLOT_WORDS:
            if sid in have and re.search(rx, p):
                return sid
        return None

    def _art_block(self, w: Workspace, only: str | None = None) -> dict:
        from app.admin.b2b import design_assets as A

        ctx = w.art_ctx or {}
        secs = [x for x in ctx.get("sections") or [] if not x["id"].startswith("appendix")]
        art = A.plan(secs, ctx.get("categories"), ctx.get("title", ""), w.art_overrides, w.item_icons)

        def view(a):
            return {"id": str(a.get("hash", ""))[:8], "thumb": f"/admin/b2b/assets/{a['pack']}/{a['file']}",
                    "tags": (a.get("tags") or [])[:4]} if a else None
        slots = [("cover", "")] + [(x["id"], x["title"]) for x in secs] + [("closing", "")]
        rows = []
        for sid, title in slots:
            if only and sid != only:
                continue
            cur = art.get(sid) if sid in ("cover", "closing") else art["sections"].get(sid)
            label = self._slot_label(sid, title)
            rows.append({"slot": sid, "label": label, "cmd": label.split(" ")[0] if re.match(r"^\d+장", label) else label,
                         "current": view(cur), "picked": sid in w.art_overrides,
                         "cands": [view(a) for a in A.candidates(sid, ctx.get("categories"), 8)]})
        return {"type": "art", "slots": rows, "item_icons": w.item_icons}

    def _art(self, w, p, today):
        from app.admin.b2b import design_assets as A

        if not A.assets():
            return [{"type": "notice", "tone": "warn", "md": "학습한 그림 자료가 없어요. scripts/learn_ppt_assets.py 로 먼저 자료를 학습시켜 주세요."}]
        if not w.art_ctx:
            return [{"type": "text", "md": "먼저 제안서를 만들어 주세요. 그 다음 '그림 후보 보여줘', '3장 그림 바꿔줘'처럼 장마다 그림을 바꿀 수 있어요."},
                    {"type": "actions", "items": ["제안서 만들어줘"]}]
        change = bool(re.search(r"바꿔|바꾸|변경|교체|다음|다른|빼|없애|지워|넣어|켜|꺼|끄|원래|초기화|자동|[0-9a-f]{6,}|\d+\s*번", p))
        msg = ""
        if re.search(r"항목\s*아이콘|작은\s*아이콘|카드\s*아이콘", p):
            w.item_icons = not re.search(r"빼|없애|꺼|끄|지워", p)
            msg = "카드·단계 항목의 작은 아이콘을 " + ("넣었어요." if w.item_icons else "뺐어요.")
            slot = None
        elif re.search(r"원래|초기화|자동", p):
            w.art_overrides.clear()
            msg = "그림을 모두 자동 선택으로 되돌렸어요."
            slot = None
        else:
            slot = self._slot(w, p)
            if slot is None or not change:
                return [{"type": "text", "md": ("장마다 지금 들어간 그림과 후보예요. 후보를 누르면 그 그림으로 제안서를 다시 만들어요 (AI 본문은 그대로)."
                                                 if slot is None else "이 장의 그림 후보예요.")},
                        self._art_block(w, slot)]
            label = self._slot_label(slot, next((x["title"] for x in w.art_ctx["sections"] if x["id"] == slot), ""))
            cands = A.candidates(slot, w.art_ctx.get("categories"), 8)
            ids = [str(a.get("hash", "")) for a in cands]
            if re.search(r"빼|없애|지워", p):
                w.art_overrides[slot] = ""
                msg = f"**{label}** 그림을 뺐어요."
            elif (m := re.search(r"(?<![0-9a-zA-Z])((?=[0-9a-f]*[a-f])[0-9a-f]{6,16})(?![0-9a-zA-Z])", p)) and A.by_id(m.group(1)):
                w.art_overrides[slot] = m.group(1)
                msg = f"**{label}** 그림을 골라 주신 것({m.group(1)[:8]})으로 바꿨어요."
            elif (m := re.search(r"(\d+)\s*번", p)) and 1 <= int(m.group(1)) <= len(ids):
                w.art_overrides[slot] = ids[int(m.group(1)) - 1]
                msg = f"**{label}** 그림을 후보 {m.group(1)}번으로 바꿨어요."
            elif ids:
                blk = self._art_block(w, slot)
                cur = ((blk["slots"] or [{}])[0].get("current") or {}).get("id", "")
                pos = next((i for i, x in enumerate(ids) if cur and x.startswith(cur)), -1)
                w.art_overrides[slot] = ids[(pos + 1) % len(ids)]
                msg = f"**{label}** 그림을 다음 후보({(pos + 1) % len(ids) + 1}/{len(ids)})로 바꿨어요."
            else:
                return [{"type": "notice", "tone": "warn", "md": f"**{label}**에 어울리는 그림 후보가 없어요."}]
        blocks = self._proposal(w, "그림 반영", today, reuse_ai=True)
        return [{"type": "text", "md": msg}, self._art_block(w, slot)] + blocks

    def _proposal(self, w, p, today, reuse_ai: bool = False, modes: tuple | None = None):
        """제안서 — 템플릿을 입혀 HTML 슬라이드 · PPTX · PDF(슬라이드·A4) · Word · HWPX · 인쇄용 HTML.

        2026-11-28: 먼저 내부 검토본만 만든다. 제출본 초안은 '검토 완료'(_submit) 때 만든다.
        modes 를 안 주면 작업 단계대로 (제출본을 이미 만들었으면 둘 다 다시)."""
        if modes is None:   # '제안서 만들기'는 항상 내부 검토본부터, 그림만 바꿀 때는 지금 단계 그대로
            modes = ("internal", "external") if (w.stage == "submitted" and "그림 반영" in p) else ("internal",)
        evs = self._prop_evals(w)
        pf = proposal.load_profile()
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        occ = self._occasion(w, bid)
        texts = (w.req.title if w.req else None, bid.title if bid else None, bid.summary if bid else None)
        form = proposal_forms.resolve(w.form_id, occ.id, *texts)     # '자동 추천'이면 공고 종류·성격으로
        form_why = proposal_forms.recommend(occ.id, *texts)[1] if w.form_id in (None, "", "auto") else ""
        tpl = (proposal_templates.for_occasion(occ.id) if w.template_id in (None, "", "auto")      # 2026-11-28 템플릿에 맞춘 색
               else proposal_templates.get(w.template_id))
        src_status = None
        if bid and bid.verification not in bidstore.TRUSTED:
            src_status = bidstore.VERIFICATION_LABEL.get(bid.verification, bid.verification)
        try:
            market = trends.analyze(today=today)
        except Exception:  # noqa: BLE001 — 동향 집계 실패는 제안서를 막지 않는다
            market = None
        items, errors, todo, prop = [], [], 0, None
        pdf_jobs, pdf_fallback, pdf_meta = [], {}, []
        # 2026-11-12: AI 본문 — 1차 Claude Sonnet 작성, 2차 GPT-6.1 Sol 검증 ('템플릿만'이라고 하면 끈다)
        ai = None
        if reuse_ai:
            ai = w.ai_last                # 그림만 바꿀 때는 AI 를 다시 부르지 않는다
        elif "템플릿만" not in p and proposal_ai.enabled():
            try:
                ai = proposal_ai.run(w.req, evs, pf, w.cost)
            except Exception as e:  # noqa: BLE001 — AI 가 안 되면 템플릿 제안서로
                errors.append(f"AI 본문을 만들지 못해 템플릿 문장으로 만들었어요 ({type(e).__name__}).")
        if not reuse_ai:
            w.ai_last = ai
        review_prop = None
        for mode, label in (("internal", "내부 검토본"), ("external", "제출본 초안")):
            if mode not in modes:
                continue
            prop = proposal.build(w.req, evs, profile=pf, cost=w.cost, mode=mode, today=today, chosen=bool(w.picked),
                                  polish="다듬" in p or "polish" in p, source_status=src_status,
                                  ai=ai["body"] if ai else None,
                                  form=form.id + "".join("," + x for x in (w.form_id or "").split(",") if x.startswith("body:")),
                                  occasion=occ.id, cover_style=w.cover_style,
                                  outline=w.outline)
            prop = proposal_review.apply_fills(prop, w.fills)     # 검토에서 채운 [확인 필요] 값
            if mode == "internal":
                review_prop = prop
            todo = prop.todo_count
            prop.facts = {**(prop.facts or {}), "art": {"overrides": dict(w.art_overrides), "item_icons": w.item_icons}}
            w.art_ctx = {"sections": [{"id": x.id, "title": x.title} for x in prop.sections],
                         "categories": [c.get("name") for c in (prop.facts.get("categories") or []) if c.get("name")],
                         "title": prop.title}
            base = f"{w.id}_proposal_{mode}"
            deck = proposal_deck.render(prop, tpl, market)
            doc = proposal.to_html(prop)
            slides = self._save(w, f"proposal_{mode}_slides", deck, "html")
            a4 = self._save(w, f"proposal_{mode}", doc, "html")
            files = [("slides", "HTML 슬라이드", slides, "발표용 · 반응형")]
            for fmt, fn, ext in (("pptx", lambda q: proposal_export.to_pptx(prop, q, tpl, market), "pptx"),
                                 ("docx", lambda q: proposal.to_docx(prop, q), "docx"),
                                 ("hwpx", lambda q: proposal_export.to_hwpx(prop, q), "hwpx")):
                name = f"{base}.{ext}"
                try:
                    fn(DOCS / name)
                    files.append((fmt, {"pptx": "PowerPoint", "docx": "Word", "hwpx": "한글 HWPX"}[fmt], name,
                                  {"pptx": "편집 가능 · 표·차트", "docx": "문서형", "hwpx": "문서형 · 공공 제출"}[fmt]))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{label} {fmt.upper()} 생성 실패: {e}")
            pdf_s, pdf_a = DOCS / f"{base}_slides.pdf", DOCS / f"{base}_a4.pdf"
            pdf_jobs += [(deck, pdf_s, "slides"), (doc, pdf_a, "a4")]
            pdf_fallback[pdf_s] = DOCS / f"{base}.pptx"
            pdf_fallback[pdf_a] = DOCS / f"{base}.docx"
            files.append(("a4html", "인쇄용 HTML", a4, "A4 문서형"))
            pdf_meta.append((mode, label, pdf_s, pdf_a, files))
        made = proposal_export.to_pdfs(pdf_jobs, {k: v for k, v in pdf_fallback.items() if v.exists()})
        for mode, label, pdf_s, pdf_a, files in pdf_meta:
            for path, lbl, note in ((pdf_s, "PDF 슬라이드", "16:9 발표본"), (pdf_a, "PDF 문서", "A4 제출본")):
                if path in made:
                    files.insert(1 if lbl == "PDF 슬라이드" else len(files), ("pdf", lbl, path.name, note))
            for fmt, lbl, name, note in files:
                view = fmt in ("slides", "a4html", "pdf")
                items.append({"label": f"제안서 {label} ({lbl})", "href": f"/admin/b2b/files/{name}",
                              "mode": mode, "group": label, "fmt": lbl, "note": note,
                              "dl": f"/admin/b2b/files/{name}?dl=1" if view else None})
        if not made:
            errors.append(proposal_export.PDF_HELP)
        outline = [s.title for s in prop.sections] if prop else []
        if "external" in modes:
            w.stage = "submitted"
            head = (f"검토를 마친 내용으로 **제출본 초안**을 만들었어요 (**{form.name}** 양식 · **{tpl.name}** 색). "
                    f"제출본에 남은 **[확인 필요]** {todo}곳은 제출 전에 채워 주세요.")
        else:
            w.stage = "internal"
            ver = proposal_occasions.template_label(occ.id, w.cover_style)
            head = (f"**내부 검토본**을 만들었어요 (**{ver}** 템플릿{' — 공고 성격 자동 판별' if not w.occasion_id else ''} · "
                    f"**{form.name}** 양식{f' — 자동 추천: {form_why}' if form_why else ''} · **{tpl.name}** 색). 아래 **내부 검토**에서 공급사·상품을 고르거나 "
                    f"직접 넣고, **[확인 필요]** {todo}곳을 채운 뒤 **검토 완료**를 누르면 제출본 초안을 만들어요.")
        blocks = [{"type": "text", "md": head},
                  {"type": "outline", "items": outline},
                  *([{"type": "notice", "tone": "warn" if ai["flagged"] else "info",
                      "md": f"본문은 **{ai['writer']}** 가 쓰고 **{ai['verifier']}** 가 문장별로 검증했어요"
                            + ("" if ai["verified"] else " (검증 AI 응답 없음 — 자동 검사만 했어요)")
                            + f". 검토 의견이 붙은 문장 **{ai['flagged']}곳**은 [확인 필요]로 표시했어요 — 사람이 확인한 뒤 제출하세요."}]
                    if ai else []),
                  {"type": "docs", "items": items, "template": proposal_templates.public(tpl),
                   "form": proposal_forms.public(form), "stage": w.stage,
                   "occasion": {"id": occ.id, "name": occ.name, "auto": not w.occasion_id,
                                "label": proposal_occasions.template_label(occ.id, w.cover_style),
                                "style": proposal_occasions.pick_style(occ.id, w.cover_style)}}]
        if review_prop is not None:
            blocks.append(self._review_block(w, review_prop))
        for e in errors:
            blocks.append({"type": "notice", "tone": "warn", "md": e})
        blocks.append({"type": "notice", "tone": "info",
                       "md": "회사명·실적·플랫폼 등은 b2b/data/company_profile.json 을 채우면 자동 반영됩니다. 제출본 초안에는 원가·마진·매입가·내부 판정이 들어가지 않아요. "
                             "양식(자동 추천·발표형·공공 제출형·조달 단가형·요약형·trendguide 6종)과 템플릿·색은 입력창 아래 선택 상자에서 바꾸거나 "
                             "'공공 제출형으로 제안서 다시 만들어줘'·'공공 네이비로 제안서 다시 만들어줘'처럼 말하면 됩니다."})
        if prop and prop.facts is not None:                # 2026-11-17: 상품 이미지 안내
            have = len(prop.facts.get("product_images") or {})
            blocks.append({"type": "notice", "tone": "info",
                           "md": f"상품 구성안 슬라이드에 상품 이미지 카드를 넣었어요 (제출본 이미지 {have}개). 공급사가 준 이미지를 "
                                 "**data/admin/proposal_assets/_products/** 에 '상품명.jpg' 또는 '후보ID.jpg' 로 넣으면 제출본에도 들어가요. "
                                 "판매처(쿠팡·도매몰) 이미지는 사용 허락 확인 전이라 내부 검토본에만 넣어요."})
        if "그림 반영" not in p:
            try:
                from app.admin.b2b import design_assets

                if design_assets.assets():
                    blocks.append({"type": "actions", "items": ["그림 후보 보여줘", "표지 그림 바꿔줘", "항목 아이콘 빼줘"]})
            except Exception:  # noqa: BLE001
                pass
        return blocks

    # ── 내부 검토 단계 (2026-11-28) ─────────────────────────────
    def _occasion(self, w: Workspace, bid=None):
        """공고 성격 — 사람이 고른 것, 없으면 공고 제목·본문으로 판별 (2026-11-28)."""
        if (o := proposal_occasions.get(w.occasion_id)) is not None:
            return o
        bid = bid if bid is not None else (bidstore.get(w.bid_id) if w.bid_id else None)
        return proposal_occasions.detect(w.req.title if w.req else None, bid.title if bid else None,
                                         bid.summary if bid else None)

    def _prop_evals(self, w: Workspace) -> list:
        return proposal_review.picked_evals(w.evals, w.picked, {c.candidate_id for c in w.manual})

    def _review_block(self, w: Workspace, prop) -> dict:
        todos = proposal_review.todos(prop)
        for t in todos:
            t["value"] = w.fills.get(t["key"], "")
        for k, v in w.fills.items():                       # 이미 채운 값도 보이게 (고칠 수 있게)
            if v and not any(t["key"] == k for t in todos):
                todos.append({"key": k, "count": 0, "value": v})
        return {"type": "review", "stage": w.stage, "categories": [c.name for c in (w.req.categories if w.req else [])],
                "rows": proposal_review.picker_rows(w.evals, w.picked, self._manual_ids(w)),
                "auto": not w.picked, "todos": todos, **self._outline_info(w, prop)}

    def _outline_info(self, w: Workspace, prop=None) -> dict:
        """2026-11-28 '목차 편집' — 지금 목차 · 고쳤는지 · 넣을 수 있는 장 목록."""
        from app.admin.b2b import proposal_chapters, proposal_outline

        bid = bidstore.get(w.bid_id) if w.bid_id else None
        occ = self._occasion(w, bid) if (w.req or bid) else proposal_occasions.get(w.occasion_id or "general")
        cur = (prop.facts or {}).get("outline") if prop is not None and prop.facts else None
        if not cur:
            texts = (w.req.title if w.req else None, bid.title if bid else None, bid.summary if bid else None)
            fid = proposal_forms.resolve(w.form_id, occ.id, *texts).id
            cur = w.outline or proposal_outline.default_outline(occ.id, proposal_outline.features_of(fid),
                                                                proposal_outline.body_mode_of(w.form_id))
        base = {"summary": "제안 요약", "understanding": "사업 이해", "compliance": "요구사항 대응표", "products": "상품 구성안",
                "mall": "폐쇄몰 구축·운영", "delivery": "배송·교환·CS", "price": "가격 제안", "risk": "품질·리스크 관리",
                "company": "제안사 소개", "occasion": f"{occ.name} 선물 콘셉트"}
        lib = [{"id": k, "title": v} for k, v in base.items()] + [{"id": k, "title": v[0]} for k, v in proposal_chapters.CHAPTERS.items()]
        return {"outline": cur, "outline_edited": bool(w.outline), "outline_lib": lib, "occasion_name": occ.name}

    def _need_req(self, w: Workspace) -> list[dict] | None:
        if w.req is None:
            return [{"type": "text", "md": "먼저 공고를 분석하거나 조건을 넣어 주세요. 공고번호·공고 제목을 말하거나 아래 버튼을 눌러 주세요."},
                    {"type": "actions", "items": ["입찰중 공고 보여줘"]}]
        return None

    def _after_review_change(self, w: Workspace, today, note: str) -> list[dict]:
        """검토 내용이 바뀌면: 이미 만든 제안서가 있으면 내부 검토본을 다시(AI 본문 재사용), 없으면 고르기 화면."""
        w.cost = self._calc_cost(w)
        if w.stage == "none":
            return [{"type": "notice", "tone": "info", "md": note}, self._pick_block(w)]
        if w.stage == "submitted":
            note += " 제출본 초안은 검토 완료를 다시 누르면 바뀐 내용으로 만들어요."
        blocks = self._proposal(w, "그림 반영", today, reuse_ai=True, modes=("internal",))
        return [{"type": "notice", "tone": "info", "md": note}] + blocks

    def _pick_block(self, w: Workspace) -> dict:
        return {"type": "review", "stage": w.stage, "categories": [c.name for c in w.req.categories],
                "rows": proposal_review.picker_rows(w.evals, w.picked, self._manual_ids(w)),
                "auto": not w.picked, "todos": [{"key": k, "count": 0, "value": v} for k, v in w.fills.items()],
                **self._outline_info(w)}

    def _pick(self, w, p, today):
        if (need := self._need_req(w)) is not None:
            return need
        if re.search(r"자동\s*선택", p):
            w.picked = []
            return self._after_review_change(w, today, "상품을 자동 선택으로 되돌렸어요 (조건을 통과한 후보를 품목별로 자동으로 넣어요).")
        return [{"type": "text", "md": "제안서에 넣을 **공급사·상품**을 골라 주세요. 체크한 상품만 제안서에 들어가고, 아무것도 안 고르면 자동 선택이에요. "
                                       "목록에 없는 상품은 아래 **직접 추가**로 넣을 수 있어요."}, self._pick_block(w)]

    def _manual_add(self, w, p, today):
        if (need := self._need_req(w)) is not None:
            return need
        try:
            c = proposal_review.manual_candidate(proposal_review.parse_manual(p, w.req), today)
        except ValueError as e:
            return [{"type": "notice", "tone": "warn", "md": str(e)}]
        return self.review(w.id, add=c.model_dump(), today=today, _blocks_only=True)

    def _manual_remove(self, w, p, today):
        if (need := self._need_req(w)) is not None:
            return need
        q = re.sub(r"^\s*(?:상품|제품)\s*(?:영구\s*)?(?:빼|제외|삭제)\w*\s*[:：]?\s*", "", p).strip()
        hit = [c for c in w.manual if q and (q == c.candidate_id or q in c.name)]
        hit_ids = {c.candidate_id for c in hit}
        if not hit_ids and q:                              # 고른 후보에서 빼기
            hit_ids = {e.candidate.candidate_id for e in w.evals if e.candidate.candidate_id in w.picked and q in e.candidate.name}
        if not hit_ids:
            return [{"type": "notice", "tone": "warn", "md": f"'{q}' 상품을 직접 넣은 상품이나 고른 상품에서 찾지 못했어요."}]
        return self.review(w.id, remove=list(hit_ids), today=today, _blocks_only=True)

    def _manual_delete(self, w, p, today):
        """저장한 직접 입력 상품을 저장소에서 지운다 (다른 작업에서도 사라짐). 근거 묶음·수집 후보는 지우지 않는다."""
        q = re.sub(r"^\s*(?:상품|제품)\s*(?:영구\s*)?삭제\w*\s*[:：]?\s*", "", p).strip()
        hit = [e.candidate for e in w.evals if e.candidate.source == "manual" and q and (q == e.candidate.candidate_id or q in e.candidate.name)]
        if not hit:
            return [{"type": "notice", "tone": "warn", "md": f"'{q}' — 저장된 직접 입력 상품에서 찾지 못했어요. (근거 묶음·수집한 후보는 지우지 않아요)"}]
        if len(hit) > 1:
            return [{"type": "notice", "tone": "warn", "md": "여러 상품이 맞아요. 더 정확한 상품명으로 다시 말해 주세요: "
                                                              + ", ".join(f"{c.supplier} · {c.name}" for c in hit[:6])}]
        return self.review(w.id, remove=[hit[0].candidate_id], delete=True, today=today, _blocks_only=True)

    def _fill(self, w, p, today):
        if (need := self._need_req(w)) is not None:
            return need
        body = re.sub(r"^\s*(?:채우기|\[?확인\s*필요\]?\s*채우\w*)\s*[:：]?\s*", "", p)
        fills = {}
        for seg in re.split(r"\s*[;\n]\s*", body):
            m = re.match(r"\s*\[?(?:확인\s*필요\s*[:：]\s*)?([^=\]]+?)\]?\s*=\s*(.+)$", seg)
            if m:
                fills[m.group(1).strip()] = m.group(2).strip()
        if not fills:
            return [{"type": "notice", "tone": "warn", "md": "예) 채우기: 담당자 = 홍길동; 배점 = 20점  — '[확인 필요: 이름]'의 이름 = 넣을 값"}]
        return self.review(w.id, fills=fills, today=today, _blocks_only=True)

    def _submit(self, w, p, today):
        if (need := self._need_req(w)) is not None:
            return need
        if w.stage == "none":
            return [{"type": "notice", "tone": "warn", "md": "아직 내부 검토본이 없어요. **제안서 만들기**로 내부 검토본을 먼저 만들고 검토해 주세요."},
                    {"type": "actions", "items": ["제안서 작성해줘"]}]
        return self._proposal(w, p, today, reuse_ai=True, modes=("internal", "external"))

    def review(self, wid: str | None, *, picked: list[str] | None = None, fills: dict | None = None, add: dict | None = None,
               remove: list[str] | None = None, submit: bool = False, build: bool = False, delete: bool = False,
               outline: list | None = None, reset_outline: bool = False,
               today: date | None = None, _blocks_only: bool = False):
        """검토 화면에서 한 번에 반영 — 고른 상품·직접 추가·빼기·[확인 필요] 값 → 내부 검토본 다시 (submit 이면 제출본 초안까지)."""
        today = today or date.today()
        w = self.workspace(wid)
        if (need := self._need_req(w)) is not None:
            return need if _blocks_only else self._out(w, "review", need)
        notes = []
        if add:
            c = proposal_review.Candidate(**add) if isinstance(add, dict) and "candidate_id" in add else \
                proposal_review.manual_candidate(add, today)
            w.manual = [x for x in w.manual if x.candidate_id != c.candidate_id] + [c]
            evidence.upsert_candidate(c)        # 2026-11-28: 상품 후보 저장소에 저장 (다른 공고 작업·공급사 리스트업에도 나옴)
            if w.picked and c.candidate_id not in w.picked:
                w.picked.append(c.candidate_id)
            w.evals = self._evaluate(w, w.req, today)
            ev = next((e for e in w.evals if e.candidate.candidate_id == c.candidate_id), None)
            d = {"ELIGIBLE": "적격", "HOLD": "보류(확인 필요 항목 있음)", "EXCLUDED": "제외"}.get(ev.decision if ev else "", "-")
            notes.append(f"**{c.supplier} · {c.name}** 을(를) 직접 넣고 상품 후보 자료로 저장했어요 (다른 공고 작업·'공급사 리스트업'에도 나옴) — 공고 조건 판정: {d}"
                         + (" (제외된 상품은 제안서에 들어가지 않아요: " + ", ".join(x.label for x in ev.failed) + ")"
                            if ev and ev.decision == "EXCLUDED" else ""))
        if remove:
            rm = set(remove)
            w.manual = [x for x in w.manual if x.candidate_id not in rm]
            w.picked = [x for x in w.picked if x not in rm]
            gone = [x for x in rm if evidence.delete_candidate(x)] if delete else []
            w.evals = self._evaluate(w, w.req, today)
            notes.append(f"저장된 직접 입력 상품 {len(gone)}개를 저장소에서 지웠어요." if delete
                         else f"상품 {len(rm)}개를 이 제안서에서 뺐어요 (저장된 상품 자료는 그대로).")
        if picked is not None:
            known = {e.candidate.candidate_id for e in w.evals}
            new = [x for x in dict.fromkeys(picked) if x in known]
            if add and w.picked and w.picked[-1] not in new:    # 방금 직접 넣은 상품은 고른 목록에 남긴다
                new.append(w.picked[-1])
            if new != w.picked:
                notes.append(f"공급사·상품 {len(new)}개를 골랐어요." if new else "상품을 자동 선택으로 두었어요.")
            w.picked = new
        if fills is not None:
            for k, v in fills.items():
                if v and str(v).strip():
                    w.fills[k.strip()] = str(v).strip()
                else:
                    w.fills.pop(k.strip(), None)
            notes.append(f"[확인 필요] {sum(1 for v in fills.values() if v and str(v).strip())}곳을 채웠어요.")
        if reset_outline:
            w.outline = None
            notes.append("목차를 템플릿 기본 목차로 되돌렸어요.")
        elif outline is not None:
            from app.admin.b2b import proposal_outline

            w.outline = proposal_outline.clean_outline(outline)
            notes.append(f"목차를 고쳤어요 (장 {len(w.outline or [])}개)." if w.outline else "목차가 비어 기본 목차로 둡니다.")
        if submit:
            w.cost = self._calc_cost(w)
            blocks = ([{"type": "notice", "tone": "info", "md": " ".join(notes)}] if notes else []) + \
                self._proposal(w, "검토 완료", today, reuse_ai=True, modes=("internal", "external"))
        elif build and w.stage == "none":                # 고른 상품으로 첫 내부 검토본 (AI 본문은 이때 처음 쓴다)
            w.cost = self._calc_cost(w)
            blocks = ([{"type": "notice", "tone": "info", "md": " ".join(notes)}] if notes else []) + \
                self._proposal(w, "제안서 작성", today, modes=("internal",))
        else:
            blocks = self._after_review_change(w, today, " ".join(notes) or "검토 내용을 반영했어요.")
        return blocks if _blocks_only else self._out(w, "submit" if submit else "review", blocks)

    # ── 보조 ──────────────────────────────────────────────────
    def _calc_cost(self, w: Workspace) -> costing.CostAnalysis:
        # 가정 시나리오는 단위가 분명한 공개 판매가만 사용 (단위 미확인·공급표 가격 제외)
        floor = w.req.min_online_price or 0
        proxies = [e.candidate for e in w.evals if e.decision == "HOLD" and e.candidate.observed_price
                   and e.candidate.observed_price >= floor and not e.candidate.is_sample
                   and e.candidate.price_kind in ("public_retail", "public_option_unconfirmed")][:4]
        inputs = dict(w.cost_inputs or {})
        if "shipping" not in inputs and self._individual_ship(w):     # 2026-11-30 회사 기준: 사람마다 받으면 택배 1건 3,500원 (VAT 별도)
            from app.admin.b2b import cost_sheet as cs_
            inputs["shipping"] = {"amount": cs_.PARCEL_FEE, "basis": "회사 기준"}
        return costing.analyze(w.req, inputs, proxies, w.mall_build_total, admin_rate=w.admin_rate,
                               target_margin_rate=w.target_margin)

    @staticmethod
    def _individual_ship(w: Workspace) -> bool:
        bid = bidstore.get(w.bid_id) if w.bid_id else None
        text = f"{(bid.summary if bid else '') or ''} {' '.join(w.req.notes or []) if w.req else ''}"
        return bool(re.search(r"개별\s*(?:배송|택배|발송|가호)|자택\s*배송|배송지\s*별|주소지로\s*개별", text))

    @staticmethod
    def _cand_block(evals: list[Evaluation]) -> dict:
        rows = []
        for e in evals:
            c = e.candidate
            rows.append({"decision": e.decision, "name": c.name, "supplier": c.supplier, "category": c.category,
                         "option": c.option, "price": c.observed_price, "price_kind": c.price_kind, "url": c.url,
                         "sale_kind": suppliers.sale_type(c.price_kind)[0],
                         "sale_label": suppliers.sale_type(c.price_kind, c.min_order_qty)[1], "moq": c.min_order_qty,
                         "is_sample": c.is_sample, "notes": c.notes,
                         "rankability": c.rankability, "evidence_coverage": c.evidence_coverage,
                         "missing_terms": c.missing_terms,
                         "failed": [x.label for x in e.failed], "unknown": [x.label for x in e.unknown],
                         "checks": [{"label": x.label, "status": x.status, "expected": str(x.expected or ""),
                                     "actual": str(x.actual or ""), "note": x.note} for x in e.checks]})
        return {"type": "candidates", "rows": rows}

    @staticmethod
    def _cost_block(cost: costing.CostAnalysis | None) -> dict:
        if not cost:
            return {"type": "notice", "md": "비용 분석 없음"}
        return {"type": "cost", "budget": cost.budget_per_person, "lines": [l.model_dump() for l in cost.lines],
                "known_total": cost.known_total, "unknown": cost.unknown, "residual": cost.residual,
                "net_budget": cost.net_budget, "margin_rate": cost.margin_rate, "total_profit": cost.total_profit,
                "status": cost.status, "assumed": cost.assumed, "target_margin_rate": cost.target_margin_rate,
                "max_supply_for_target": cost.max_supply_for_target,
                "scenarios": cost.scenarios, "notes": cost.notes, "vat_included": cost.vat_included, "per": cost.per,
                "direct": cost.direct, "admin": cost.admin, "profit": cost.profit, "unit_price": cost.unit_price,
                "admin_rate": cost.admin_rate, "profit_rate": cost.profit_rate, "fit": cost.fit}

    @staticmethod
    def _save(w: Workspace, kind: str, content: str, ext: str) -> str:
        DOCS.mkdir(parents=True, exist_ok=True)
        name = f"{w.id}_{kind}.{ext}"
        Path(DOCS / name).write_text(content, encoding="utf-8")
        w.docs[kind] = name
        return name
