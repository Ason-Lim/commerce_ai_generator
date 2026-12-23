"""트렌드 글 목록·글 화면을 앱과 같은 모양으로 (2026-12-23 시안 반영)."""

from __future__ import annotations

from app.services.trend_posts import render
from app.services.trend_posts.model import Post
from app.services.trends import examples, surge

AT = "2026-12-23T00:00:00+00:00"


def _post(**kw):
    base = dict(id="2026-12-23-대게", topic="대게", title="대게 검색이 늘었어요", summary="요약", status="approved",
                approved_at=AT, created_at=AT, updated_at=AT)
    return Post(**{**base, **kw})


def test_times_badge_only_repeats_what_the_post_says():
    assert render.search_times(_post(data_change=["검색량은 평소의 약 8.2배예요."])) == "8.2"
    assert render.search_times(_post(data_change=["검색이 늘었어요."])) is None
    assert "class=times" not in render.index_page([_post()])
    assert "검색 약 8.2배" in render.index_page([_post(data_change=["검색량은 평소의 약 8.2배예요."])])


def test_post_without_photo_shows_topic_tile_and_escapes_it():
    html = render.index_page([_post(topic="<b>대게")])
    assert '<div class="lthumb lnone" aria-hidden=true>&lt;b&gt;대게</div>' in html and "<img class" not in html


def test_same_logo_and_icon_tabs_as_app():
    html = render.index_page([])
    assert "trend<i>guide</i>" in html and html.split("class=tabbar")[1].count("<svg") == 4
    assert "<svg" not in html.split("class=menu")[1].split("</nav>")[0]


def test_unknown_name_gets_no_kind():
    assert examples.known_art("대게") == "seafood" and examples.known_art("오설록해리포터") is None
    assert examples.art({"keyword": "오설록해리포터", "question": "오설록해리포터 알려줘"}) == "cook"
    assert "art" in surge.CUSTOMER_KEYS
