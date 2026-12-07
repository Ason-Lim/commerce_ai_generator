"""2026-12-01 트렌드 글 정확성·제목-본문 일치 (외부 검토 4건 — claude/trend_post_quality_plan_2026-12-01.md 1·2단계)."""
from __future__ import annotations

import pytest

from app.services.trend_posts import frame, report, templates
from app.services.trend_posts.draft import frame04_summary

PARATHA = [{"title": "새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아, 6개, 400g", "rocket": False},
           {"title": "[로켓프레시] 랜시 파라타 PLAIN (냉동)", "rocket": True},
           {"title": "새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아", "rocket": False},
           {"title": "파라타 (냉동)", "rocket": False}]
# 2026-12-02 사용자: PARATHA 의 1·3번은 새마원 같은 상품(1개·6개) — 상품 비교가 아님. 비교는 다른 회사 상품끼리.
PARATHA_TWO_MAKERS = [{"title": "새마원 냉동 정통 인도빵 파라타 400g, 6개", "rocket": False},
                      {"title": "랜시 파라타 PLAIN 냉동 1.2kg", "rocket": True}]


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
    assert "식품 순위 상승" not in sig.split("(")[0] and "식품 순위는 크게 오르지 않았어요" in sig     # 12-07 말로 풀어 씀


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
    assert templates.compare_pair(PARATHA) is None                       # 같은 상품의 1개·6개는 비교가 아님
    assert templates.sections("06", "파라타빵", "general", PARATHA, None, "site") == []
    got = templates.compare_pair(PARATHA_TWO_MAKERS)
    assert got and got[:2] == (0, 1) and got[2] == ["구성", "배송"]
    secs = templates.sections("06", "파라타빵", "general", PARATHA_TWO_MAKERS, None, "site")
    (head, lines), = secs
    assert "400g × 6개 (총 2.4kg)" in lines[0] and "— 1.2kg (상품명 표기) · 로켓배송 표시" in lines[1]
    assert any(x.startswith("차이: 구성이 달라요 — 총 2.4kg · 1.2kg") for x in lines)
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
                         rocket=p["rocket"]) for p in PARATHA_TWO_MAKERS]
    # 12-01 전에 만든 보고서형 글(절 저장 안 됨, 제목은 06) — 보여 줄 때 지금 상품으로 절을 만든다
    post = Post(id="2026-11-30-파라타빵", topic="파라타빵", title="[광고] 요즘 많이 찾는 파라타빵, 두 상품 나란히 비교",
                format="report", template="06", products=prods, summary_lines=["a"], data_change=["b"], data_unknown=["c"],
                criteria=["기준"], status="approved", approved_at="2026-12-01T00:00:00+00:00",
                created_at="2026-11-30T00:00:00+00:00", updated_at="2026-11-30T00:00:00+00:00")
    page = render.post_page(post, now)
    assert "두 상품의 차이" in page and "차이: 구성이 달라요" in page and "400g × 6개 (총 2.4kg)" in page
    same = post.model_copy(update={"products": [PostProduct(title=p["title"], url="https://link.coupang.com/a/x", platform="쿠팡",
                                                            link_type="affiliate", rocket=p["rocket"]) for p in PARATHA]})
    assert "두 상품의 차이" not in render.post_page(same, now)          # 같은 상품 구성뿐이면 비교 칸 없음


def test_frame04_summary_promises_only_what_is_there():
    assert frame04_summary("대방어필렛", None, True) == "'대방어필렛' 검색이 왜 늘었는지 데이터로 보고, 함께 볼 상품을 정리했어요."
    assert "레시피와 상품을" in frame04_summary("대방어", object(), True)
    assert frame04_summary("x", None, False) == "'x' 검색이 왜 늘었는지 데이터로 봤어요."


# ── 3·4단계: 품목 기준 · 글 유형 ──────────────────────────
HONEY = [{"title": "허니바이허니 아카시아 꿀 국산, 380g, 1개", "rocket": False},
         {"title": "허니바이허니 아카시아 튜브꿀", "rocket": True},
         {"title": "허니바이허니 튜브 밤꿀", "rocket": True},
         {"title": "허니바이허니 허니스틱 밤꿀 15p", "rocket": False}]


def _prods(rows):
    from app.services.trend_posts.model import PostProduct
    return [PostProduct(title=r["title"], url="https://link.coupang.com/a/x", rocket=r["rocket"]) for r in rows]


def test_buying_kind_and_facts_from_titles():
    from app.services.trend_posts import buying

    titles = [p["title"] for p in HONEY]
    got = buying.kind_of("허니바이허니", titles)
    assert got["kind"] == "honey" and got["criteria"][0].startswith("밀원")
    assert buying.facts_line("honey", titles) == "이번 상품의 상품명에 적힌 것 — 밀원: 아카시아·밤 / 용기: 튜브·스틱 (상품명 표기)."
    assert buying.choice_phrase("honey", titles) == ("아카시아·밤", "밀원·용기")
    # 엉뚱한 품목 판정 막기: '만점예감'의 '감', 회사 이름 '길전통식품'의 '전통'
    assert buying.kind_of("수능선물추천", ["합격기원 너는부터쓰 미니 수능선물세트 만점예감 수능선물"]) is None
    assert buying.facts("jang", ["(주)길전통식품 양산 길된장, 2kg, 1개"]) == []
    assert not buying.has_choices("jang", ["양산 길된장(국산)", "재래된장"])      # 표기 사실은 '고를 선택지'가 아님


def test_type_choice_and_rotation():
    item = {"keyword": "허니바이허니", "status": "surging", "ratio_recent": 8.3,
            "rank_trend": {"status": "ok", "first": {"date": "2026-11-25", "rank": 449}, "last": {"date": "2026-11-30", "rank": 386}},
            "blog": {"status": "ok", "last7": 8}}
    q = report.qualifying_types(item, _prods(HONEY), [], ["추정"])
    assert q == ["choose", "change"]
    assert report.pick_type(q) == "choose" and report.pick_type(q, ["choose", "change"]) == "choose"   # 모두 겹치면 첫 번째
    assert report.pick_type(["compare", "choose", "change"], ["compare"]) == "choose"                    # 최근 2편과 다른 것 먼저
    t = report.title("허니바이허니", hold=False, has_events=False, post_type="choose", products=_prods(HONEY))
    assert t in ("허니바이허니, 아카시아·밤 중 무엇을 볼까", "허니바이허니 고르기 전에 밀원·용기부터 나눠 보기")
    contrast = dict(item, keyword="초코호빵", rank_trend={"status": "ok", "first": {"date": "2026-11-27", "rank": 256},
                                                       "last": {"date": "2026-11-30", "rank": 282}}, blog={"status": "ok", "last7": 7})
    assert "contrast" in report.qualifying_types(contrast, [], [], ["추정"])
    s = report.summary_lines(contrast, "2026-11-29", [], ["추정"], "contrast")
    assert "검색량은 평소의 약 8.3배인데" in s[1] and "282위로 내려갔어요" in s[1]
    scope = dict(item, keyword="파라타빵", blog={"status": "ok", "last7": 1}, rank_trend={"status": "none"})
    assert "scope" in report.qualifying_types(scope, [], [], [])
    assert report.title("파라타빵", hold=False, has_events=False, post_type="scope", ratio="11.7") == "파라타빵 검색 약 11.7배, 지금 확인되는 것들"
    for t in ("choose", "contrast", "scope"):                                    # 유형 제목에 '이유·왜 뜨' 없음(정책)
        for bank_t in report.TITLES_TYPE[t]:
            assert "이유" not in bank_t and "왜" not in bank_t


def test_body_order_by_type_and_notes_folded():
    from datetime import datetime, timezone

    from app.services.trend_posts import render
    from app.services.trend_posts.model import Post

    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    base = dict(id="2026-11-30-x", topic="파라타빵", title="t", format="report", status="approved",
                approved_at="2026-12-01T00:00:00+00:00", created_at="2026-11-30T00:00:00+00:00",
                updated_at="2026-11-30T00:00:00+00:00", summary_lines=["a"], data_change=["변화 줄"], criteria=["기준 줄"],
                data_unknown=[report.NO_CAUSE, report.UNKNOWN_EVENTS, report.UNKNOWN_SALES])
    compare = Post(**base, post_type="compare", template="06", products=_prods(PARATHA_TWO_MAKERS))
    html = render.post_page(compare, now)
    order = [html.index(m) for m in ("① 두 상품 나란히", "② 상품", "③ 이번에 볼 기준", "④ 데이터로 본 변화", "<details class=notes>")]
    assert order == sorted(order)
    assert html.index(report.UNKNOWN_SALES) > html.index("<details class=notes>")       # 공통 주의 문장은 접힌 안내로
    scope = Post(**base, post_type="scope")
    html = render.post_page(scope, now)
    assert html.index("확인되지 않은 부분") < html.index("<details class=notes>")       # 확인 범위형은 본문에
    series = [[f"2026-10-{d:02d}", float(d)] for d in range(1, 31)]
    html = render.post_page(Post(**base, post_type="change", search_series=series, search_onset="2026-10-20"), now)
    assert "<figure class=spark>" in html and "stroke-dasharray" in html and "점선 = 늘기 시작한 날 10/20" in html


def test_product_notes_are_computed_facts_only():
    from datetime import datetime, timezone

    from app.services.trend_posts import render
    from app.services.trend_posts.model import PostProduct

    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    at = "2026-11-30T12:00:00+00:00"
    ps = [PostProduct(title="파라타 400g 또띠아, 6개, 400g", url="u", price_krw=26980, price_checked_at=at),
          PostProduct(title="파라타 400g 또띠아", url="u", price_krw=5500, price_checked_at=at),
          PostProduct(title="파라타 (냉동)", url="u", price_krw=3500, price_checked_at=at)]
    notes = render.product_notes(ps, now)
    assert notes[0] == ["100g당 가장 낮음 (가격 확인 시각 기준)", "가장 큰 구성 (총 2.4kg)", "6개 묶음 구성"]
    assert notes[1] == ["가장 작은 구성 (총 400g)"] and notes[2] == []
    assert not any(w in " ".join(sum(notes, [])) for w in ("추천", "가성비", "1위", "최고"))


def test_different_kinds_are_choices_not_a_comparison():
    """피터씨마켓: 순살 고등어 900g vs 순살 갈치 500g 은 '두 상품 비교'가 아니라 고를 선택지."""
    rows = [{"title": "피터씨마켓 가시제로 노르웨이 순살고등어 플러스 900g", "rocket": False},
            {"title": "피터씨마켓 가시제로 순살갈치 500g", "rocket": False}]
    item = {"keyword": "피터씨마켓", "status": "surging", "blog": {"status": "ok", "last7": 40}}
    q = report.qualifying_types(item, _prods(rows), [], ["추정"])
    assert "compare" not in q and q[0] == "choose"
    item = {"keyword": "맥된장", "blog": {"status": "ok", "last7": 8}}
    same = [{"title": "양산 길된장, 1kg, 1개", "rocket": False}, {"title": "양산 길된장, 2kg, 1개", "rocket": False}]
    assert "compare" not in report.qualifying_types(item, _prods(same), [], ["추정"])   # 2026-12-02 같은 상품 1kg·2kg
    two = [{"title": "양산 길된장, 1kg, 1개", "rocket": False}, {"title": "맥된장 재래식 집된장, 2kg", "rocket": False}]
    assert report.qualifying_types(item, _prods(two), [], ["추정"])[0] == "compare"        # 다른 회사 된장끼리는 비교


def test_uppercase_kg_and_sheet_count_show_in_table_2026_12_03():
    """'1.6KG/20장' — 표는 '표기 없음', 배지는 '총 1.6kg'으로 어긋나던 것 (대문자 KG·'장')."""
    from app.services.trend_posts import frame as F

    t = "S.N. FOOD 냉동 인도빵 파라타/ 난(플레인 파라타)Frozen Ruti Paratha Plain1.6KG/20장"
    assert F.amounts(t) == ["1.6KG", "20장"]
    assert F.amount_label(t) == "1.6KG·20장" and F.grams_total(t) == 1600
