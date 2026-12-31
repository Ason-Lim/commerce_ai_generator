"""2026-12-03 구매 상황 유형 (외부 검토): 소량·대용량 판단형 · 선물 맞춤형 · 먹는 장면형 — 확인되는 사실만, 구매 질문 유형이 먼저."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.services.trend_posts import policy, purchase, report
from app.services.trend_posts.model import PostProduct, PostRecipe

# 2026-12-31: 날짜를 박아 두었더니 가격 유효기간 30일이 지나 시험이 깨졌다 — 실행하는 때를 기준으로
NOW = datetime.now(timezone.utc)
SEEN = NOW.isoformat()


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    """값을 본 날(12-01)에 멈춘 시계 — 실제 날짜가 지나면 오래된 값이 되어 시험이 깨졌다 (2026-12-31)."""
    real = policy.is_stale
    monkeypatch.setattr(policy, "is_stale", lambda at, now=None, *a, **k: real(at, now or NOW, *a, **k))


def _p(title, price=None, rocket=False):
    return PostProduct(title=title, url="https://link.coupang.com/a/x", platform="쿠팡", link_type="affiliate",
                       rocket=rocket, price_krw=price, price_checked_at=SEEN if price else None)


PARATHA = [_p("새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아, 6개, 400g", 26980),
           _p("[로켓프레시] 랜시 파라타 PLAIN (냉동)", 3500, True),
           _p("새마원 냉동 정통 인도빵 파라타 400g 패스트리 페스츄리 난 전병 피자 또띠아", 8480),
           _p("파라타 (냉동)", 9000, True)]
ITEM = {"keyword": "파라타빵", "status": "surging", "ratio_recent": 11.7, "blog": {"status": "ok", "last7": 1},
        "rank_trend": {"status": "ok", "first": {"date": "2026-11-27", "rank": 98}, "last": {"date": "2026-12-01", "rank": 97}}}


def test_size_section_uses_only_name_and_price_facts():
    sec = purchase.size_section(PARATHA, NOW)
    assert sec and sec.heading == "작은 구성과 큰 구성, 이렇게 달라요"
    small, big, diff, keep = sec.items
    assert small == "처음 조금 먹어 보려면 — 아래 표 3번 새마원 냉동 정통 인도빵 파라타 400g 패스트… (총 400g)" or \
        (small.startswith("처음 조금 먹어 보려면 — 아래 표 3번 새마원") and small.endswith("(총 400g)"))
    assert big.startswith("여러 번 나눠 먹으려면 — 아래 표 1번 새마원") and big.endswith("(총 2.4kg, 6개 묶음)")
    assert diff.startswith("100g당 값은 큰 구성이 약 47% 낮아요") and "배송비 별도" in diff
    from app.services.trend_posts import policy
    assert not any(policy._PRICE_TEXT.search(x) or policy.CLAIM.search(x) for x in sec.items)   # 문장에 가격 숫자·우위 문구 없음
    assert "판매 페이지" in keep
    assert purchase.size_section(PARATHA[:2], NOW) is None                 # 총중량 있는 상품 1개뿐
    assert purchase.size_section([_p("꿀 500g", 9000), _p("꿀 700g", 11000)], NOW) is None   # 2배 안 됨


def test_same_product_packs_become_size_not_compare():
    q = report.qualifying_types(ITEM, PARATHA, [], [])
    assert "compare" not in q and q[0] == "size" and q[-1] == "change"   # 구매 질문 유형이 트렌드 유형보다 먼저
    assert report.pick_type(q, ["size"]) != "size"                         # 최근 글과 겹치면 다른 유형
    t = report.title("파라타빵", hold=False, has_events=False, post_type="size", products=PARATHA)
    assert t in [x.format(k="파라타빵", ro="으로", r="") for x in purchase.TITLES["size"]]
    f = report.fields(ITEM, "2026-11-30", PARATHA, "general", post_type="size")
    assert f["post_type"] == "size" and f["trend_angle"] == "scope" and f["purpose"].heading.startswith("작은 구성")


def test_gift_and_scene():
    gifts = [_p("제주 감귤 선물세트 3kg"), _p("한라봉 개별포장 선물용 2kg, 쇼핑백"), _p("감귤 5kg")]
    sec = purchase.gift_section("감귤", gifts)
    assert sec and len(sec.items) == 3 and "상품명 표기: 선물세트" in sec.items[0] and "쇼핑백" in sec.items[1]
    assert "판매 페이지 옵션" in sec.items[-1]
    assert purchase.gift_section("감귤", gifts[:1]) is None and purchase.gift_section("감귤선물", gifts[:1])
    r = PostRecipe(name="파라타 랩", source_label="농식품정보누리(EPIS)", ingredients=["파라타", "닭가슴살", "양상추"], step_count=5)
    assert purchase.scene_section(r).heading == "이렇게 먹어요 — 파라타 랩"
    assert "scene" in report.qualifying_types(ITEM, [], [], [], r) and "scene" not in report.qualifying_types(ITEM, [], [], [])
    assert purchase.title("scene", "파라타빵", r) in ("파라타 랩 만들 때 필요한 파라타빵, 재료와 상품 구성",
                                                       "파라타빵으로 파라타 랩 만들기 — 재료부터 확인해요")
    assert purchase._ro("꿀") == "로" and purchase._ro("감귤") == "로" and purchase._ro("사과") == "로"


def test_purchase_titles_follow_policy():
    for bank in purchase.TITLES.values():
        for t in bank:
            assert not any(w in t for w in ("이유", "왜", "추천", "가성비", "최고", "1위"))


def test_purpose_section_rendered_first():
    from app.services.trend_posts import render
    from app.services.trend_posts.model import Post

    f = report.fields(ITEM, "2026-11-30", PARATHA, "general", post_type="size")
    post = Post(id="2026-12-01-파라타빵", topic="파라타빵", products=PARATHA, status="approved",
                approved_at="2026-12-01T00:00:00+00:00", created_at="2026-12-01T00:00:00+00:00",
                updated_at="2026-12-01T00:00:00+00:00", **f)
    html = render.post_page(post, NOW)
    assert html.index("① 작은 구성과 큰 구성, 이렇게 달라요") < html.index("② 상품") < html.index("데이터로 본 변화")


def test_choose_title_puts_criteria_first_and_facts_unnumbered():
    """2026-12-03 파라타 글: 제목은 '처음 고를 때 정할 세 가지'인데 본문은 데이터부터, 기준 칸엔 상품 구성 줄까지 4번."""
    from app.services.trend_posts import render
    from app.services.trend_posts.model import Post

    base = dict(id="2026-12-03-파라타", topic="파라타", title="[광고] 관심 커진 파라타, 처음 고를 때 정할 세 가지",
                format="report", status="approved", approved_at="2026-12-03T00:00:00+00:00",
                created_at="2026-12-03T00:00:00+00:00", updated_at="2026-12-03T00:00:00+00:00",
                products=PARATHA[:1], summary_lines=["a", "b", "c"], data_change=["변화 줄"],
                criteria=["맛 — 옵션", "조리 방법 — 안내", "보관 공간 — 자리",
                          "이번에 확인한 상품 구성: 3개·400g (상품명 표기 — 같은 단위로 맞춰 비교하세요)."])
    html = render.post_page(Post(**base, post_type="change", template="01"), NOW)
    assert html.index("① 이번에 볼 기준") < html.index("② 상품") < html.index("데이터로 본 변화")
    assert html.count("<li>") >= 3 and "<li>이번에 확인한 상품 구성" not in html and "<p class=muted>이번에 확인한 상품 구성" in html
    # 2026-12-08 사용자 결정: 기본 순서는 요약(변화) → 볼 기준 → 상품 → 데이터(접힘) — 글 틀과 관계없이
    html = render.post_page(Post(**base, post_type="change", template="28"), NOW)
    assert html.index("class=sum") < html.index("이번에 볼 기준") < html.index("<details class=data>")
