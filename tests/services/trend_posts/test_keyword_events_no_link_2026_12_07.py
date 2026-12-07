"""2026-12-07 사용자: 광고로 노출된 원인은 링크를 넣기 어렵다 — 링크 없이 '확인한 곳'만 적은 출처도 저장.
관리자 화면에는 보이지만 링크가 없으면 글·고객 화면·계기 칸에는 쓰지 않는다."""

from __future__ import annotations

import pytest

from app.services.trend_posts import keyword_events as K

AD = {
    "keywords": "구운대구슬라이스",
    "date": "2026-11-17",
    "kind": "ad",
    "url": "",
    "where": "Google 광고 투명성 센터 — 광고주 HONGKONG GOBLIN DIGITAL",
    "label": "홍콩 광고주(kuz-mall.com)의 대구 어포 유튜브 영상 광고",
    "public_label": "대구 어포 동영상 광고가 유튜브에 많이 나왔어요",
}


def test_save_without_link(tmp_path):
    f = tmp_path / "ev.csv"
    row = K.save(dict(AD), path=f)
    assert row["url"] == "" and row["where"].startswith("Google 광고 투명성 센터") and row["kind"] == "ad"
    assert [r["id"] for r in K.rows_for("구운대구슬라이스", f)] == [row["id"]]  # 관리자 화면에는 보임
    assert K.for_keyword("구운대구슬라이스", f) == []  # 글·고객 화면에는 안 씀
    assert K.explained("구운대구슬라이스", f) is False
    K.save(dict(AD, label="같은 광고, 다른 광고 문안 확인"), path=f)  # 링크 없는 줄끼리는 '같은 주소' 아님
    assert len(K.rows_for("구운대구슬라이스", f)) == 2


def test_needs_link_or_where(tmp_path):
    with pytest.raises(ValueError, match="출처 주소나 확인한 곳"):
        K.clean(dict(AD, where=""))
    with pytest.raises(ValueError, match="http"):
        K.clean(dict(AD, url="adstransparency.google.com"))
    assert K.clean(dict(AD, url="https://adstransparency.google.com/advertiser/AR1?region=KR", where=""))["url"]


def test_link_rows_still_public(tmp_path):
    f = tmp_path / "ev.csv"
    K.save(dict(AD, kind="youtube", url="https://www.youtube.com/watch?v=abc", where=""), path=f)
    assert len(K.for_keyword("구운대구슬라이스", f)) == 1
