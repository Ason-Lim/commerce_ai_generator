"""2026-12-07 광고·쇼핑몰 노출로 오른 급상승일 수 있다는 관리자 표시 ('구운대구슬라이스')."""

from __future__ import annotations

from app.services.trends import ad_signal


def _item(**kw):
    it = {
        "keyword": "구운대구슬라이스",
        "status": "surging",
        "ratio_recent": 20.07,
        "onset": "2026-11-17",
        "series": [{"date": "2026-11-17", "value": 13}, {"date": "2026-12-06", "value": 100}],
        "blog": {"status": "none", "posts": 0},
        "youtube": {"status": "none", "recent": 0},
        "rank_trend": {"improved": True, "first": {"rank": 365}, "best": {"rank": 57}},
    }
    it.update(kw)
    return it


def test_content_flat_but_search_and_rank_up():
    got = ad_signal.check(_item())
    assert got and "광고나 쇼핑몰 노출로 오른 것일 수 있어요" in got["reason"]
    assert "식품 순위(365→57위)가" in got["reason"] and "19일" in got["reason"]
    assert got["links"][0]["url"].startswith("https://adstransparency.google.com/")


def test_not_shown_when_content_grew_or_cause_known_or_short():
    assert ad_signal.check(_item(blog={"status": "ok", "posts": 12})) is None
    assert ad_signal.check(_item(youtube={"status": "ok", "recent": 3})) is None
    assert ad_signal.check(_item(), has_cause=True) is None
    assert ad_signal.check(_item(onset="2026-12-03")) is None  # 7일 미만
    assert ad_signal.check(_item(ratio_recent=2.1)) is None
    assert ad_signal.check(_item(rank_trend={"improved": False})) is None
    assert ad_signal.check(_item(status="cooling")) is None
    assert ad_signal.check(None) is None


def test_youtube_unknown_is_said():
    got = ad_signal.check(_item(youtube=None))
    assert got and got["youtube_known"] is False and "유튜브" not in got["reason"]
