"""2026-12-01 트렌드 글 정확성·제목-본문 일치 (외부 검토 4건 — claude/trend_post_quality_plan_2026-12-01.md 1·2단계)."""
from __future__ import annotations

import pytest

from app.services.trend_posts import frame, report, templates
from app.services.trend_posts.draft import frame04_summary

PARATHA = [{"title": "새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아, 6개, 400g", "rocket": False},
           {"title": "[로켓프레시] 랜시 파라타 PLAIN (냉동)", "rocket": True},
           {"title": "새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아", "rocket": False},
           {"title": "파라타 (냉동)", "rocket": False}]


# ── 1단계: 중량·수량 ─────────────────────────────────────
@pytest.mark.parametrize("title,label", [
    ("[껍질손질완료] 자연산 대방어 필렛 방어회 초장 120g 포함", "본품 중량 상품명에 표기 없음 · 초장 120g 포함(부속)"),
    ("허니바이허니 허니스틱 밤꿀 15p", "15p"),
    ("새마원 파라타 400g 또띠아, 6개, 400g", "400g × 6개 (총 2.4kg)"),
    ("신선싸롱 대방어 필렛 500g, 3개, 500g", "500g × 3개 (총 1.5kg)"),
    ("파라타 400g 6개", "400g·6개 (총중량인지 낱개 중량인지 판매처에서 확인)"),
    ("허니바이허니 아카시아 꿀 국산, 380g, 1개", "380g·1개"),
    ("랜시 파라타 PLAIN (냉동)", "상품명에 표기 없음"),
])
def test_amount_label(title, label):
    assert frame.amount_label(title) == label


def test_accessory_weight_is_not_product_weight():
    t = "자연산 대방어 필렛 방어회 초장 120g 포함"
    assert frame.amounts(t) == [] and frame.accessory_amounts(t) == ["초장 120g"] and frame.grams_total(t) is None
    assert frame.grams_total("대방어 필렛 500g 소스 50g 증정") == 500


# ── 1단계: 순위·신호 · 추정 문장 ─────────────────────────
def test_rank_signal_uses_same_rule_as_rank_sentence():
    """파라타빵: 98위→97위 '거의 그대로'인데 '함께 움직인 신호: 식품 순위 상승'이라고 썼다."""
    item = {"keyword": "파라타빵", "status": "surging", "ratio_recent": 11.7,
            "rank_trend": {"status": "ok", "first": {"date": "2026-11-27", "rank": 98}, "last": {"date": "2026-12-01", "rank": 97}},
            "blog": {"status": "ok", "last7": 1, "rising": False},
            "cross": {"parts": {"블로그 글 증가": False, "식품 순위 상승": True, "유튜브 영상 증가": False}}}
    lines = report.change_lines(item, "2026-11-30")
    assert any("거의 그대로" in x for x in lines)
    sig = next(x for x in lines if "신호" in x)
    assert "식품 순위 상승" not in sig.split("(")[0] and "확인했지만 늘지 않음" in sig


def test_missing_source_is_not_called_unmoved():
    item = {"keyword": "x", "rank_trend": {"status": "none"}, "blog": {"status": "unavailable"},
            "cross": {"parts": {"블로그 글 증가": False, "식품 순위 상승": False}}}
    assert report.post_cross(item)["parts"] == {"블로그 글 증가": None, "식품 순위 상승": None}
    assert "판단할 자료가 부족" in frame.signals_line(report.post_cross(item))
    assert "확인했지만" not in frame.signals_line(report.post_cross(item))
    assert frame.signals_line({"parts": {"블로그 글 증가": True, "유튜브 영상 증가": None}}) == \
        "함께 움직인 신호: 블로그 글 증가 (판단할 자료 부족: 유튜브 영상)"


@pytest.mark.parametrize("text,out", [
    ("연말 선물용으로 꿀스틱을 비교 검토하는 후기가 늘어난 것으로 보여요", "연말 선물용으로 꿀스틱을 비교 검토하는 블로그 글이 늘어난 것으로 보여요"),
    ("제품 리뷰와 구매 정보가 잇따라 올라옴", "제품 블로그 글과 구매 정보가 잇따라 올라옴"),
    ("방송 뒤 판매가 늘어 품절됐어요", None),
    ("장윤정이 방송에서 언급한 것이 계기로 보여요", "장윤정이 방송에서 언급한 것이 계기로 보여요"),
])
def test_guess_is_softened(text, out):
    assert frame.soften_guess(text) == out


# ── 2단계: 제목·본문 일치 ─────────────────────────────────
def test_compare_only_with_real_difference_and_names_the_two():
    got = templates.compare_pair(PARATHA)
    assert got and got[:2] == (0, 2) and "구성" in got[2]            # 6개 묶음 vs 단품 — 중량이 있는 두 상품
    secs = templates.sections("06", "파라타빵", "general", PARATHA, None, "site")
    (head, lines), = secs
    assert "400g × 6개 (총 2.4kg)" in lines[0] and "— 400g (상품명 표기)" in lines[1]
    assert any(x.startswith("차이: 구성이 달라요 — 총 2.4kg · 400g") for x in lines)
    same = [{"title": "꿀 500g", "rocket": False}, {"title": "꿀 500g 선물용", "rocket": False}]
    assert templates.compare_pair(same) is None                          # 다른 점이 없으면 '비교' 아님
    assert templates.compare_pair([{"title": "파라타 (냉동)"}, {"title": "랜시 파라타"}]) is None
    ch = templates.choose("파라타빵", products=same)
    assert ch.id != "06"


def test_report_post_body_shows_the_template_section():
    from datetime import datetime, timezone

    from app.services.trend_posts import render
    from app.services.trend_posts.model import Post, PostProduct

    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    prods = [PostProduct(title=p["title"], url="https://link.coupang.com/a/x", platform="쿠팡", link_type="affiliate",
                         rocket=p["rocket"]) for p in PARATHA]
    # 12-01 전에 만든 보고서형 글(절 저장 안 됨, 제목은 06) — 보여 줄 때 지금 상품으로 절을 만든다
    post = Post(id="2026-11-30-파라타빵", topic="파라타빵", title="[광고] 요즘 많이 찾는 파라타빵, 두 상품 나란히 비교",
                format="report", template="06", products=prods, summary_lines=["a"], data_change=["b"], data_unknown=["c"],
                criteria=["기준"], status="approved", approved_at="2026-12-01T00:00:00+00:00",
                created_at="2026-11-30T00:00:00+00:00", updated_at="2026-11-30T00:00:00+00:00")
    page = render.post_page(post, now)
    assert "두 상품의 차이" in page and "차이: 구성이 달라요" in page and "400g × 6개 (총 2.4kg)" in page


def test_frame04_summary_promises_only_what_is_there():
    assert frame04_summary("대방어필렛", None, True) == "'대방어필렛' 검색이 왜 늘었는지 데이터로 보고, 함께 볼 상품을 정리했어요."
    assert "레시피와 상품을" in frame04_summary("대방어", object(), True)
    assert frame04_summary("x", None, False) == "'x' 검색이 왜 늘었는지 데이터로 봤어요."
