"""2026-12-08 GPT 검토(머랭롤 리포트 3종 비교): 머랭롤 글의 대표 사진·추천·비교가 머랭쿠키 중심이었다.

키워드가 재료+형태(머랭+롤)면 같은 재료의 다른 형태(머랭쿠키)는 '다른 종류' 묶음 — 본 상품 비교·볼 기준·대표 사진·
AI 사실 목록에서 빼고, 접어서 따로 보여 준다. 맞는 상품이 하나뿐이면 하나만 본 상품.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.services.trend_posts import draft, render, writer
from app.services.trend_posts.model import Post
from tests.services.trend_posts.helpers import item, report, service

NOW = datetime(2026, 12, 8, 3, tzinfo=timezone.utc)
SEEN = "2026-12-07T12:00:00+00:00"
ROWS = [("하루쿠키 수제 프리미엄 머랭쿠키 디저트 간식 프레첼맛, 470g, 1개", 28000, "a"),
        ("수제 대용량 프리미엄 3종세트 머랭쿠키 어린이집 유치원 답례품 (솜사탕 오레오 로투스), 40g, 3개", 14800, "b"),
        ("하루쿠키 수제 프리미엄 머랭쿠키 디저트 간식 프레첼맛, 60g, 1개", 5700, "c"),
        ("주문후 생산 수제 딸기 머랭롤", 10900, "d")]


def _result():
    return {"items": [{"section": "picks", "product": {"title": t, "image_url": f"https://thumbnail.coupangcdn.com/{k}.jpg"},
                       "offer": {"platform": "쿠팡", "product_url": f"https://link.coupang.com/a/{k}", "price_krw": p,
                                 "link_type": "affiliate", "rocket": False, "seen_at": SEEN}} for t, p, k in ROWS]}


def test_products_split_by_kind():
    prods = draft.products_from_result(_result(), NOW, "머랭롤")
    assert prods[0].title == "주문후 생산 수제 딸기 머랭롤" and not prods[0].pairing
    alts = [p for p in prods if p.pairing]
    assert len(alts) == 3 and all(p.pairing == "다른 종류 — 머랭쿠키" for p in alts)
    assert "머랭롤과 다른 종류라 위 후보와 같은 순위·단가로 견주지 않았어요" in alts[0].pairing_why
    assert not any(f.startswith("다른 점:") for p in alts for f in p.facts)     # 쿠키끼리 '가장 싸요' 비교도 하지 않음


def test_other_keywords_unchanged():
    res = {"items": [{"section": "picks", "product": {"title": "S.N. FOOD 파라타 1.6KG/20장"},
                      "offer": {"platform": "쿠팡", "product_url": "https://link.coupang.com/a/x", "price_krw": 10060,
                                "seen_at": SEEN}}]}
    assert not draft.products_from_result(res, NOW, "파라타")[0].pairing


def test_post_page_hero_and_folded_alternatives(tmp_path):
    svc = service(tmp_path)
    post, _ = svc.create_from_surge(report(item("머랭롤")), "머랭롤", find_products=lambda k: _result())
    html = render.post_page(post, NOW)
    hero = render.cover(post)
    assert hero and hero["src"].endswith("/d.jpg") and "1번" in hero["caption"]   # 대표 사진은 머랭롤 상품
    assert "<details class=alt><summary><b>함께 검색된 다른 종류 — 머랭쿠키 3개 보기</b></summary>" in html
    assert "직접 만들거나 곁들일 때" not in html
    facts = writer.facts(post)
    assert len(facts["상품"]) == 1 and facts["상품"][0]["상품명"] == "주문후 생산 수제 딸기 머랭롤"
    assert facts["함께 검색된 다른 종류 (본 상품 아님 · 고르는 법에 넣지 말 것)"] == "머랭쿠키 3개"
    assert all("머랭쿠키" not in c for c in post.criteria or [])


def test_no_hero_from_other_kind_only():
    from app.services.trend_posts.model import PostProduct

    p = PostProduct(title="머랭쿠키 470g", url="https://link.coupang.com/a/x", image_url="https://thumbnail.coupangcdn.com/x.jpg",
                    pairing="다른 종류 — 머랭쿠키")
    post = Post(id="2026-12-08-머랭롤", topic="머랭롤", title="머랭롤", products=[p], format="report",
                created_at=SEEN, updated_at=SEEN)
    assert render.cover(post) is None


# ── 17:47 사용자 결정 ────────────────────────────────────────────────────────────────


def test_meringue_post_is_choose_distinguish(tmp_path):
    from app.services.trend_posts import report as R

    svc = service(tmp_path)
    post, _ = svc.create_from_surge(report(item("머랭롤")), "머랭롤", find_products=lambda k: _result())
    assert post.post_type == "choose" and post.type_mode == "distinguish"
    assert R.type_label(post.post_type, post.type_mode) == "선택 도움형 · 구분 안내"
    assert "머랭쿠키와 먼저 구분해 보세요" in post.title or "종류부터 구분하기" in post.title
    assert "왜" not in post.title and "이유" not in post.title
    assert "선택 도움형 · 구분 안내" in post.history[0].note


def test_ai_post_order_brief_then_choose_then_products_then_folded_data():
    """기본 순서: 어떤 음식인가(도입) → 무엇이 달라졌나(핵심 1~2줄) → 어떻게 고르나 → 살 만한 후보 → 데이터(접힘)."""
    from app.services.trend_posts.model import PostProduct, PostSection

    p = PostProduct(title="주문후 생산 수제 딸기 머랭롤", url="https://link.coupang.com/a/d", price_krw=10900, price_checked_at=SEEN)
    post = Post(id="2026-12-08-머랭롤", topic="머랭롤", title="머랭롤", products=[p], format="report", post_type="choose",
                intro=["머랭롤은 머랭 시트를 말아 만든 디저트예요."], writer={"by": "test"},
                howto=PostSection(heading="이렇게 골라 보세요", items=["롤을 찾는다면 — 1번"]),
                data_change=["최근 3일 검색량이 평소의 약 33.1배예요.", "11월 17일 무렵부터 늘었어요.", "순위 364위 → 223위"],
                created_at=SEEN, updated_at=SEEN)
    html = render.post_page(post, NOW)
    order = [html.index("머랭 시트를 말아"), html.index("무엇이 달라졌나"), html.index("이렇게 골라 보세요"),
             html.index("주문후 생산 수제 딸기 머랭롤"), html.index("<details class=data>")]
    assert order == sorted(order)
    brief = html[html.index("무엇이 달라졌나"):html.index("이렇게 골라 보세요")]
    assert "33.1배" in brief and "364위" not in brief            # 핵심 2줄만, 나머지는 접힌 데이터 절
    assert "364위" in html[html.index("<details class=data>"):]


def test_other_kind_never_enters_the_new_post(tmp_path):
    """2026-12-24: 딸기 머랭롤 두 상품의 글인데 '상품명에 적힌 양'·'두 상품의 차이'는 머랭쿠키 것이었다."""
    rows = [*ROWS, ("수제 초코 머랭롤 300g, 1개", 12900, "e")]
    res = _result()
    res["items"] = [{**res["items"][0], "product": {"title": t, "image_url": f"https://thumbnail.coupangcdn.com/{k}.jpg"},
                     "offer": {**res["items"][0]["offer"], "price_krw": p, "product_url": f"https://link.coupang.com/a/{k}"}}
                    for t, p, k in rows]
    post, _ = service(tmp_path).create_from_surge(report(item("머랭롤")), "머랭롤", find_products=lambda k: res)
    body = [*(post.criteria or []), *(x for s in post.sections for x in s.items), *(post.purpose.items if post.purpose else [])]
    assert body
    for wrong in ("쿠키", "470g", "40g", "60g"):
        assert not [x for x in body if wrong in x]


def test_saved_post_hides_the_other_kind_lines():
    """이미 게시된 글(12-08)은 저장 자료를 고치지 않아도 머랭쿠키의 양·차이가 화면에 나오지 않는다."""
    from app.services.trend_posts.model import PostProduct, PostSection

    def prod(title, alt=False):
        return PostProduct(title=title, url="https://link.coupang.com/a/x", price_krw=10900, price_checked_at=SEEN,
                           pairing="다른 종류 — 머랭쿠키" if alt else None)

    a, b = "수제 대용량 프레첼 머랭쿠키어린이집 유치원 답례품10g 증정, 220g, 1개", "수제 대용량솜사탕머랭쿠키 덤50g, 1개, 300g"
    post = Post(id="2026-12-07-머랭롤", topic="머랭롤", title="머랭롤", format="report", post_type="choose", template="06",
                products=[prod("주문후 생산 수제 딸기 머랭롤"), prod("생딸기 머랭롤 빵집 케이크"), prod(a, True), prod(b, True)],
                intro=["머랭롤은 롤 형태의 디저트예요."],
                criteria=["양과 크기 — 판매 페이지에서 확인하세요.",
                          "상품명에 적힌 양: 220g·1개·300g (상품마다 달라요 — 같은 단위로 맞춰 비교하세요)."],
                sections=[PostSection(heading="두 상품의 차이", items=[f"{a[:26]}… — 220g·1개", f"{b[:26]}… — 1개·300g",
                                                                  "차이: 구성이 달라요 — 총 220g · 300g"])],
                created_at=SEEN, updated_at=SEEN)
    html = render.post_page(post, NOW)
    main = html[:html.index("<details class=alt>")]
    assert "두 상품의 차이" not in html and "상품명에 적힌 양: 220g" not in html
    assert "양과 크기" in main and "220g" not in main
    assert len(post.sections) == 1  # 저장 자료는 그대로
