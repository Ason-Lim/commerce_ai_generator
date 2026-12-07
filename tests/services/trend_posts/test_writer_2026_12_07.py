"""2026-12-07 사용자: 트렌드 글을 데이터 나열보다 사람 글로 (writer.py) + 해각포 글 오류 3가지.

AI 는 가짜(fake)만 쓴다 — 테스트에서 외부 AI 를 부르지 않는다.
"""
from __future__ import annotations

import json

from app.services.trend_posts import frame, render, report as rpt, writer
from app.services.trend_posts.model import Post

from .helpers import T0, item, report, search_result, service

GOOD = {"question": "처음 사 본다면 무엇부터 확인할까?",
        "title": "대방어가 궁금해졌다면, 가격보다 먼저 볼 것",
        "intro": ["대방어는 겨울에 많이 찾는 큰 방어예요. 상품마다 손질 상태와 양이 달라요.",
                  "요즘 대방어를 찾는 분이 늘었어요. 블로그에서는 제철 이야기가 보이지만 확인되지는 않았어요.",
                  "처음 사신다면 같은 양으로 맞춰 견줘 보세요. 상품명에 양이 없으면 판매 페이지에서 확인하세요."],
        "checks": ["손질 상태 — 필렛인지 통째인지 상품 설명에서 확인하세요.", "양 — 같은 중량으로 맞춰 견줘 보세요."]}


def _draft(tmp_path, ask=None):
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(report(item()), "대방어", find_products=lambda kw: search_result(), write=ask)
    return svc, post


# ── 오류 3가지 ─────────────────────────────────────────
def test_top_rank_move_is_not_called_flat():
    assert "올랐어요" in frame.rank_sentence("11월 22일", 4, "12월 7일", 1)
    assert frame.rank_direction(2, 1) == "up" and frame.rank_direction(98, 97) == "flat" and frame.rank_direction(20, 12) == "flat"


def test_gift_weight_after_the_number_is_not_the_product_weight():
    t = "구룡포 해각포 선주직송 홍게다리 마요네즈12g 증정"
    assert frame.amounts(t) == [] and frame.grams_total(t) is None and frame.per_100g(t, 19800) is None
    assert frame.accessory_amounts(t) == ["12g 증정"]


def test_signals_line_explains_why_not_moved():
    s = frame.signals_line({"parts": {"유튜브 영상 증가": True, "블로그 글 증가": False}})
    assert "블로그 글은 전부터 있던 만큼이라 최근에 더 늘지는 않았어요" in s and "확인했지만 늘지 않음" not in s


def test_amount_fact_does_not_merge_different_products():
    from app.services.trend_posts.model import PostProduct

    ps = [PostProduct(title=t, url="https://link.coupang.com/a/x") for t in
          ("해각포 1팩 홍게", "구룡포 해각포 홍게 다리", "해각포 손질", "해각포 마요네즈12g 증정")]
    line = rpt.amount_fact(ps)
    assert line.startswith("이번에 찾은 상품 4개 중 1개만") and "12g" not in line


# ── 사람 글 ─────────────────────────────────────────────
def test_ai_writes_title_intro_checks_and_keeps_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "no_examples")      # 본보기 없음 → 사실 목록만 보냄
    sent = []
    _, post = _draft(tmp_path, lambda text: sent.append(json.loads(text)) or GOOD)
    assert post.writer and post.writer["by"] == "ai" and post.writer["question"] == GOOD["question"]
    assert post.title == "[광고] " + GOOD["title"] and post.intro == GOOD["intro"]
    assert post.criteria[:2] == GOOD["checks"]
    assert post.writer["rules"]["title"].startswith("[광고]") and post.writer["rules"]["criteria"]
    facts = sent[0]
    assert facts["주제"] == "대방어" and facts["상품"] and "검색 관심 (숫자는 본문에 쓰지 말 것)" in facts
    html = render.post_page(post, T0)
    assert GOOD["intro"][0] in html and html.index(GOOD["intro"][0]) < html.index("id=products") < html.index("데이터로 본 변화")
    assert "<ul class=sum>" not in html           # 숫자 요약 3줄은 맨 위에 두지 않음


def test_made_up_numbers_or_prices_fall_back_to_rules(tmp_path):
    for bad in ({**GOOD, "intro": ["대방어 3만원대 상품이 인기예요. 지금이 가장 좋은 때예요.", *GOOD["intro"][1:]]},   # 지어낸 숫자
                {**GOOD, "title": "대방어 최저가 비교"},                                                # 정책(최저가)
                {**GOOD, "intro": ["짧음"]},                                                            # 형식
                "not json"):
        _, post = _draft(tmp_path / str(abs(hash(str(bad)))), lambda text, b=bad: b)
        assert post.writer is None and not post.intro


def test_ai_error_keeps_rules_draft(tmp_path):
    def boom(text):
        raise RuntimeError("down")
    _, post = _draft(tmp_path, boom)
    assert post.writer is None and post.title.startswith("[광고]")


def test_rewrite_and_back_to_rules(tmp_path):
    svc, post = _draft(tmp_path)
    assert post.writer is None
    ai = svc.rewrite(post.id, lambda text: GOOD)
    assert ai.intro == GOOD["intro"] and ai.history[-1].action == "rewrite"
    back = svc.use_rules(post.id)
    assert back.writer is None and back.title == post.title and back.criteria == post.criteria and not back.intro


def test_hand_written_post_is_not_rewritten(tmp_path):
    svc, post = _draft(tmp_path)
    svc.update(post.id, {"intro": ["사람이 다듬은 도입 문단이에요. 대방어는 겨울에 많이 찾는 생선이에요."]})
    try:
        svc.rewrite(post.id, lambda text: GOOD)
        raise AssertionError("should refuse")
    except Exception as exc:  # PostError
        assert "다듬은 글" in str(exc)


def test_writer_off_without_key():
    assert writer.ask_from_env({"TREND_WRITER": "off", "ANTHROPIC_API_KEY": "x"}) is None
    assert writer.ask_from_env({}) is None
    assert Post.model_fields.get("writer") is not None


# ── 본보기 (파라타·해각포 → 계속 늘림) ───────────────────────
RICH = {**GOOD, "lead": ["처음 사는 분이 볼 두 가지를 이번 상품에 맞춰 정리했어요.",
                         "검색량·순위 변화는 아래 '데이터로 본 변화'에 있어요."],
        "checks": ["손질 상태 — 1번은 필렛, 2번은 통째로 적혀 있어요.", "양 — 같은 중량으로 맞춰 견줘 보세요."],
        "guide": {"heading": "처음이라면 이렇게 골라 보세요",
                  "items": ["한두 번 먹어 보려면 — 작은 구성부터 보세요.", "여럿이 먹을 거라면 — 큰 구성을 보되 냉동실 자리를 생각하세요."]}}


def test_examples_are_saved_picked_and_shown_to_ai(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "ex")
    svc, post = _draft(tmp_path, lambda text: GOOD)
    try:
        writer.save_example(svc.rewrite(post.id, lambda text: GOOD).model_copy(update={"intro": []}))
        raise AssertionError("intro 없는 글은 거절")
    except ValueError:
        pass
    ai = svc.get(post.id)
    writer.save_example(ai.model_copy(update={"topic": "파라타", "id": "2026-12-02-파라타"}), "상황별 고르는 법")
    assert [e["topic"] for e in writer.examples()] == ["파라타"]
    assert writer.pick_examples(ai.model_copy(update={"topic": "파라타"})) == []     # 같은 주제는 보여 주지 않음
    sent = []
    svc.use_rules(post.id)
    svc.rewrite(post.id, lambda text: sent.append(json.loads(text)) or GOOD)
    shown = sent[0]["본보기 (흐름·말투만 참고 — 내용은 가져오지 말 것)"]
    assert shown[0]["topic"] == "파라타" and shown[0]["좋은 점"] == "상황별 고르는 법" and "사실 목록" in sent[0]


def test_lead_and_guide_are_used_and_reverted(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "ex")
    svc, post = _draft(tmp_path)
    ai = svc.rewrite(post.id, lambda text: RICH)
    assert ai.summary_lines == RICH["lead"] and ai.purpose.heading == "이렇게 골라 보세요"
    html = render.post_page(ai, T0)
    assert "<ul class=sum>" in html and "이렇게 골라 보세요" in html and "처음이라면 이렇게" not in html
    back = svc.use_rules(post.id)
    assert back.summary_lines == post.summary_lines and back.purpose == post.purpose


def test_numbers_copied_from_an_example_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "ex")
    svc, post = _draft(tmp_path)
    bad = {**RICH, "guide": {"heading": "처음이라면", "items": ["자주 먹을 거라면 — 20장 구성을 보세요.", "한두 번이면 — 한 봉."]}}
    try:
        svc.rewrite(post.id, lambda text: bad)
        raise AssertionError("should refuse")
    except Exception as exc:
        assert "통과하지 못했어요" in str(exc)


# ── 초안 만들 때 글 틀·본보기 고르기 (2026-12-07) ──────────────
def test_chosen_example_goes_first(tmp_path, monkeypatch):
    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "ex")
    svc, post = _draft(tmp_path, lambda text: GOOD)
    ai = svc.get(post.id)
    for topic in ("파라타", "해각포", "딸기"):
        writer.save_example(ai.model_copy(update={"topic": topic, "id": f"2026-12-01-{topic}"}))
    assert [e["topic"] for e in writer.pick_examples(ai, prefer="2026-12-01-해각포")][0] == "해각포"
    sent = []
    svc.use_rules(post.id)
    svc.rewrite(post.id, lambda text: sent.append(json.loads(text)) or GOOD, example="2026-12-01-딸기")
    assert sent[0]["본보기 (흐름·말투만 참고 — 내용은 가져오지 말 것)"][0]["topic"] == "딸기"


def test_template_list_route_and_draft_with_choice(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.admin import routes

    monkeypatch.setattr(writer, "EXAMPLES_DIR", tmp_path / "ex")
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.require_admin] = lambda: None
    j = TestClient(app).get("/admin/api/trend-post-templates").json()
    assert {"id": "06", "name": "두 상품 비교"} in j["templates"] and j["examples"] == [] and j["writer_on"] is False
    html = open("app/admin/web/trend_posts.html", encoding="utf-8").read()
    assert 'id="d-tpl"' in html and 'id="d-ex"' in html and "example:$(\"d-ex\").value" in html
