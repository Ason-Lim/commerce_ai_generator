"""2026-12-04 급상승 키워드 → 트렌드 글 연결표 — 사람이 승인한 것만, 목적지(만드는 법·상품·재료 묶음)가 있을 때만."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from app.services.trend_posts import keyword_links as KL
from app.services.trend_posts import render
from app.services.trend_posts.model import Post, PostProduct, PostSection

ROOT = Path(__file__).resolve().parents[3]
TS = "2026-12-03T00:00:00+00:00"


def _pp(title, **kw):
    return PostProduct(title=title, url="https://link.coupang.com/a/1", **kw)


def _post(**kw):
    base = dict(id="2026-12-02-파라타", topic="파라타", title="[광고] 냉동 파라타로 집에서 호떡", format="report",
                created_at=TS, updated_at=TS, status="approved",
                products=[_pp("냉동 파라타 1.6kg"), _pp("기버터 500g", pairing="기버터")],
                howto=PostSection(heading="호떡 만들기", items=["굽기"]))
    base.update(kw)
    return Post(**base)


ROW = {"keyword": "파라타생지", "post_id": "2026-12-02-파라타", "relation": "products", "target": "products",
       "status": "approved", "reason": "냉동 파라타 상품의 구성과 조리 안내를 함께 봐요", "evidence": "상품 표"}


def test_save_update_delete(tmp_path):
    p = tmp_path / "links.csv"
    row = KL.save(ROW, path=p, today=date(2026, 12, 4), get_post=lambda _id: _post())
    assert row["checked"] == "2026-12-04"
    KL.save({**ROW, "status": "hold"}, path=p, get_post=lambda _id: _post())          # 같은 키워드·글 → 고침
    assert [r["status"] for r in KL.load(p)] == ["hold"]
    assert KL.delete("파라타생지", "2026-12-02-파라타", p) and KL.load(p) == []
    assert not KL.delete("파라타생지", "2026-12-02-파라타", p)


@pytest.mark.parametrize("bad", [
    {**ROW, "relation": "auto"}, {**ROW, "target": "nowhere"}, {**ROW, "status": "live"}, {**ROW, "post_id": "../x"},
    {**ROW, "reason": ""}, {**ROW, "reason": "한 장 900원이라 화제"}, {**ROW, "reason": "최저가 파라타 모음"},
])
def test_clean_refuses(bad):
    with pytest.raises(ValueError):
        KL.clean(bad)


def test_approve_needs_target_in_post(tmp_path):
    p = tmp_path / "links.csv"
    with pytest.raises(ValueError):
        KL.save({**ROW, "target": "pair:파라타 생지"}, path=p, get_post=lambda _id: _post())   # 그런 묶음 없음
    KL.save({**ROW, "target": "pair:파라타 생지", "status": "candidate", "reason": ""}, path=p, get_post=lambda _id: _post())
    assert KL.load(p)[0]["status"] == "candidate"                                    # 후보로는 둘 수 있음


def test_active_link_only_when_approved_published_and_target_exists(tmp_path):
    p = tmp_path / "links.csv"
    KL.save(ROW, path=p, get_post=lambda _id: _post())
    link = KL.active_for("파라타생지", lambda _id: _post(), p)
    assert link["href"] == "/trends/2026-12-02-%ED%8C%8C%EB%9D%BC%ED%83%80?from=%ED%8C%8C%EB%9D%BC%ED%83%80%EC%83%9D%EC%A7%80#products"
    assert link["title"] == "냉동 파라타로 집에서 호떡" and link["relation"] == "products"
    assert KL.active_for("파라타생지", lambda _id: None, p) is None                      # 글이 내려감
    assert KL.active_for("파라타생지", lambda _id: _post(products=[_pp("기버터", pairing="기버터")]), p) is None   # 상품 표 비어 있음
    KL.save({**ROW, "status": "hold"}, path=p, get_post=lambda _id: _post())
    assert KL.active_for("파라타생지", lambda _id: _post(), p) is None                   # 보류


def test_pair_anchor_matches_render():
    html = render.post_page(_post(intro=["파라타는 납작빵이에요."]), None)   # 만드는 법은 다듬은 글(도입 있음)에서 그린다
    assert f"id={KL.pair_id('기버터')}" in html and "<h2 id=howto>" in html and "<h2 id=products>" in html
    assert KL.anchor("pair:기버터") == KL.pair_id("기버터") and KL.anchor("post") == ""


def test_suggest_from_cause_group_and_topic_inside(tmp_path):
    ev = tmp_path / "ev.csv"
    ev.write_text("keywords,date,label,url,kind,note,added\n파라타|파라타빵|파라타생지,2026-12-01,보도 한 줄,https://a.example/1,press,,\n",
                  encoding="utf-8")
    got = KL.suggest("파라타빵", [_post(), _post(id="2026-12-02-딸기", topic="딸기")], ev)
    assert [g["post_id"] for g in got] == ["2026-12-02-파라타"] and got[0]["why"] == "같은 원인 출처 묶음"
    assert got[0]["pairings"] == ["기버터"] and got[0]["has_howto"]
    assert KL.suggest("파라타생지", [_post()], tmp_path / "none.csv")[0]["why"] == "주제가 키워드 안에 있음"


def test_hot_card_shows_link():
    tsx = (ROOT / "frontend" / "src" / "components" / "TrendsPage.tsx").read_text(encoding="utf-8")
    assert "it.link &&" in tsx and "관련 상품 보기" in tsx
    html = (ROOT / "app" / "admin" / "web" / "trend_keyword.html").read_text(encoding="utf-8")
    assert 'id="link-form"' in html and "/admin/api/trends/keyword-links" in html


# ── 해시태그 (2026-12-04) ───────────────────────────────────────────────────────
def test_tags_clean_and_render():
    from app.services.trend_posts.model import clean_tags

    assert clean_tags(["#파라타", "냉동 파라타", "파라타", "<b>", "", "a" * 21]) == ["파라타", "냉동파라타"]
    assert len(clean_tags([f"t{i}" for i in range(12)])) == 8
    post = _post(tags=["파라타", "#파라타호떡"])
    assert post.tags == ["파라타", "파라타호떡"]
    html = render.post_page(post, None)
    assert '<a href="/trends?tag=%ED%8C%8C%EB%9D%BC%ED%83%80">#파라타</a>' in html
    assert render.article_ld(post)["keywords"] == "파라타, 파라타호떡"
    idx = render.index_page([post, _post(id="2026-12-02-딸기", topic="딸기", title="딸기 고르는 법", tags=["딸기"])], "파라타")
    assert "<h1>#파라타</h1>" in idx and "냉동 파라타로 집에서 호떡" in idx and "딸기 고르는 법" not in idx


def test_surge_view_shows_up_to_20():
    import inspect

    from app.services.trends import surge

    assert inspect.signature(surge.public_view).parameters["limit"].default == 20
