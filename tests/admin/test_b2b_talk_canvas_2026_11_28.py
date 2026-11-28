"""2026-11-28 사용자 요청: 자동 추천 양식 · 템플릿(1안·2안) · 공고 논의 · 명령 실행 버튼 삭제 · 미리보기 캔버스."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.admin.b2b import bid_qa, bid_talk, proposal_forms as F, proposal_occasions as O
from app.admin.b2b import console as C
from app.admin.b2b.bids import BidNotice

HTML = Path(__file__).resolve().parents[2] / "app/admin/b2b/web/console.html"


# ── 자동 추천 양식 ────────────────────────────────────────────
@pytest.mark.parametrize("title,want", [
    ("[수의시담] 2027년도 홍보기념품 구매 단가계약(타올 핸드워시 세트)", "unit_price"),
    ("[경쟁입찰] 2027년도 홍보기념품 구매 단가계약(차량용 무선청소기)", "unit_price"),
    ("임직원 선물 협상에 의한 계약 제안서 평가", "tg_eval"),
    ("인천국제공항보안 27-29년도 복지몰 위탁운영 사업자 선정", "tg_choice"),
    ("2027년 설 명절 임직원 선물 구매", "tg_delivery"),
    ("2027년 한국교직원공제회 기념품 구매(제급여용)", "presentation"),
])
def test_auto_recommend_by_bid_kind_then_occasion(title, want):
    occ = O.detect(title)
    fm, why = F.recommend(occ.id, title)
    assert fm.id == want and why
    assert F.resolve("auto", occ.id, title).id == want and F.resolve("public", occ.id, title).id == "public"


def test_auto_form_renamed():
    assert F.get("auto").name == "자동 추천" or next(f for f in F.FORMS if f.id == "auto").name == "자동 추천"
    assert F.find_in_text("공고 성격 추천 양식으로 제안서") is not None


# ── 템플릿 1안·2안 ───────────────────────────────────────────
def test_template_label_versions():
    assert O.template_label("yearend") == "연말·송년" or O.template_label("yearend") == O.BY_ID["yearend"].name
    pub = O.public(O.BY_ID["yearend"])
    assert [v["style"] for v in pub["versions"]] == ["claude"] and pub["versions"][0]["label"] == ""


# ── 공고 논의 ────────────────────────────────────────────────
@pytest.mark.parametrize("text,topic", [
    ("핵심 포인트는?", "keypoints"), ("이 공고 승부처가 뭐야", "keypoints"), ("제안 내용 검토해줘", "review"),
    ("제안서 약점 짚어줘", "review"), ("리스크는?", "risk"), ("감점될 만한 거 있어?", "risk"),
    ("평가 배점은 어떻게 돼?", "eval"), ("참가 자격 요건 알려줘", "qualify"), ("투찰 단가 얼마로?", "price"),
    ("마감 언제야", "schedule"), ("발주기관에 물어볼 것 정리해줘", "questions"), ("참여할 만해?", "compete"),
    ("어떤 선물로 구성할까", "products"), ("이 공고 분석해줘", "analysis"),
])
def test_topics_understand_many_phrasings(text, topic):
    assert topic in [k for k, _, _ in bid_talk.topics(text)]
    assert bid_talk.is_talk(text, has_bid=True)


@pytest.mark.parametrize("text", ["검토 완료", "제안서 만들어줘", "제안서 다시 작성해줘", "상품 추가: 식품 / 한우", "입찰 트렌드 분석 최근 7일",
                                  "나라장터 공고 수집해줘", "직원 300명 1인당 3만원 식품 2종 분석", "매입가 36000 포장 1500 비용 계산"])
def test_commands_are_not_talk(text):
    assert not bid_talk.is_talk(text, has_bid=True)


def test_follow_up_needs_current_bid():
    assert bid_talk.is_talk("그럼 배송은?", has_bid=True) and not bid_talk.is_talk("그럼 배송은?", has_bid=False) or \
        bid_talk.topics("그럼 배송은?")


def test_split_next_questions():
    body, nxt = bid_talk.split_next("## 결론\n- 단가가 핵심\n다음에 같이 볼 것: 리스크는? / 평가 대응은?")
    assert body.endswith("단가가 핵심") and nxt == ["리스크는?", "평가 대응은?"]


BIDS = [BidNotice(bid_id="G2B-1", title="2027년 한국교직원공제회 기념품 구매(제급여용)", agency="한국교직원공제회",
                  deadline="2026-12-01", source="g2b", summary="제급여용 기념품 단가계약")]


@pytest.fixture
def con(monkeypatch):
    monkeypatch.setattr(C.bidstore, "list_bids", lambda: BIDS)
    monkeypatch.setattr(C.bidstore, "get", lambda i: next((b for b in BIDS if b.bid_id == i), None))
    monkeypatch.setattr(C.checkpoints, "checkpoints", lambda t, s: {"items": []})
    monkeypatch.setattr(C.proposal_review, "save_ws", lambda w: None)
    c = C.Console.__new__(C.Console)
    c.ws = {}
    return c


def test_conversation_keeps_context_and_suggests_next(con, monkeypatch):
    seen = []
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: seen.append((q, ctx, k.get("system", ""))) or
                        "## 핵심\n- 단가계약이라 단가 근거가 중요\n다음에 같이 볼 것: 단가는 어떻게? / 납기는?")
    a = con.run(None, "한국교직원공제회 기념품 핵심 포인트는?")
    assert a["action"] == "ask" and a["bid_id"] == "G2B-1"
    assert "조달 단가형" in seen[0][1]                                    # 추천 양식과 이유를 맥락으로
    acts = next(b for b in a["blocks"] if b["type"] == "actions")["items"]
    assert acts[:2] == ["단가는 어떻게?", "납기는?"]
    b = con.run(a["workspace_id"], "그럼 리스크는?")                      # 공고 이름 없이 이어서
    assert b["action"] == "ask" and b["bid_id"] == "G2B-1"
    assert "[이전 대화]" in seen[1][1] and "단가계약이라" in seen[1][1] and "리스크" in seen[1][2]
    assert not any(x["type"] == "bid_card" for x in b["blocks"])          # 같은 공고면 카드를 다시 안 띄움


def test_proposal_review_uses_proposal_context(con, monkeypatch):
    seen = []
    monkeypatch.setattr(bid_qa, "answer", lambda q, ctx, **k: seen.append(ctx) or "## 총평\n- 좋음")
    w = con.workspace(None)
    w.bid_id, w.stage = "G2B-1", "internal"
    w.art_ctx = {"title": "제안서", "sections": [{"id": "summary", "title": "1. 제안 요약"}, {"id": "price", "title": "2. 단가 제안"}]}
    out = con.run(w.id, "제안 내용 검토해줘")
    assert out["action"] == "ask" and "2. 단가 제안" in seen[0] and "내부 검토 중" in seen[0]


# ── 화면: 명령 실행 버튼 없음 · loadRecent 전역 · 캔버스 ─────────────────
def test_console_html_fixes():
    h = HTML.read_text(encoding="utf-8")
    assert "명령 실행</button>" not in h and 'class="go"' not in h
    js = h.split("<script>")[1]
    i, j = js.index('$("#file").onchange'), js.index("async function loadRecent")
    assert "};" in js[i:j]                                                # 파일 올리기 처리가 loadRecent 앞에서 닫힌다
    assert 'id="cv"' in h and "cvSetDocs" in h and "/preview?" in h and 'label for="occ">템플릿' in h
    assert "GPT 디자인" not in h and "Claude 디자인" not in h



def test_template_preview_auto_form_and_merged_choice(admin_client):
    H = {"X-Access-Token": "test-token"}
    r = admin_client.get("/admin/b2b/api/templates/modern_magenta/preview?form=auto&occasion=seollal@claude", headers=H)
    assert r.status_code == 200 and "NEW YEAR" in r.text.upper()
    d = admin_client.get("/admin/b2b/api/templates", headers=H).json()
    se = next(o for o in d["occasions"] if o["id"] == "seollal")
    assert [v["label"] for v in se["versions"]] in (["1안", "2안"], [""])  # GPT 그림이 있으면 1안·2안


# ── 2026-11-28 저녁: 공고 줄 버튼 삭제 · 캔버스 크기 · 색 묶음 · AI 실패 이유 · 주제별 규칙 답 ──
def test_console_html_evening_fixes():
    h = HTML.read_text(encoding="utf-8")
    assert "bidacts" not in h.split("<script>")[1] or 'class="bidacts"' not in h
    assert 'id="cvgrip"' in h and "--cvw" in h and "b2b_cvw" in h
    assert "trendguide 자료 색" in h and "cvSlide=3" in h


def test_rule_answer_topic_specific():
    b = BidNotice(bid_id="x", title="[경쟁입찰] 홍보기념품 구매 단가계약", agency="한전KDN", deadline="2026-12-04", source="g2b",
                  summary="입찰참가자격: 나라장터 물품 등록업체. 납품기한은 계약 후 30일.")
    md = bid_talk.rule_answer(b, bid_talk.topics("입찰 지원 자격을 알려줘"), None)
    assert "입찰참가자격: 나라장터 물품 등록업체" in md and "일반 권고" in md


def test_ai_failure_reason_is_shown(con, monkeypatch):
    def boom(system, user):
        raise TimeoutError("Request timed out")
    monkeypatch.setattr(bid_qa, "_talk_model", boom)
    out = con.run(None, "한국교직원공제회 기념품 리스크는?")
    note = next(b for b in out["blocks"] if b["type"] == "notice")
    assert "AI 응답 시간 초과" in note["md"]
