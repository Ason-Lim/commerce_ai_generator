"""2026-12-16 사용자 결정: 트렌드 글에 비교 기간('최근 3일'·'약 한 달 전')을 쓰지 않는다 — 새 글도, 게시된 글도."""

from __future__ import annotations

import json

import pytest

from app.services.trend_posts.store import FilePostStore
from app.services.trend_posts.wording import plain


@pytest.mark.parametrize(
    "old,new",
    [
        (
            "12월 6일까지 최근 3일 '머랭롤' 네이버 검색량이 평소(약 한 달 전)의 약 33.1배예요.",
            "12월 6일까지 '머랭롤' 네이버 검색량이 평소의 약 33.1배예요.",
        ),
        (
            "11월 17일 무렵부터 늘었어요. 최근 3일 검색량은 평소(약 한 달 전)의 약 5.2배예요.",
            "11월 17일 무렵부터 늘었어요. 검색량은 평소의 약 5.2배예요.",
        ),
        (
            "'해각포'는 한 달 전에는 거의 검색되지 않다가 최근 검색되기 시작했어요.",
            "'해각포'는 전에는 거의 검색되지 않다가 최근 검색되기 시작했어요.",
        ),
        ("최근 7일 이 단어가 들어간 블로그 글이 49건 있었어요.", "최근 이 단어가 들어간 블로그 글이 49건 있었어요."),
        (
            "고등어 1kg 1,638원 · 한 달 전보다 47% 내렸어요",
            "고등어 1kg 1,638원 · 한 달 전보다 47% 내렸어요",
        ),  # 공공 시세 비교는 그대로
    ],
)
def test_plain(old, new):
    assert plain(old) == new and plain(new) == new


def test_published_post_is_changed_when_read_not_on_disk(tmp_path):
    raw = {
        "id": "20261208-머랭롤",
        "topic": "머랭롤",
        "title": "머랭롤",
        "status": "approved",
        "created_at": "2026-12-08T10:00:00+09:00",
        "updated_at": "2026-12-08T10:00:00+09:00",
        "summary": "최근 3일 검색량은 평소(약 한 달 전)의 약 22.0배예요.",
        "why": ["최근 7일 이 단어가 들어간 블로그 글이 3건 있었어요."],
    }
    store = FilePostStore(tmp_path)
    path = store._path(raw["id"])
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert "한 달 전" in path.read_text(encoding="utf-8")
    post = store.get(raw["id"])
    assert post.summary == "검색량은 평소의 약 22.0배예요." and "최근 7일" not in post.why[0]
    assert "한 달 전" in path.read_text(encoding="utf-8")


def test_generators_have_no_period():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "app" / "services"
    for f in ("trend_posts/report.py", "trend_posts/draft.py", "trend_posts/frame.py", "chat/trend_lead.py"):
        src = (root / f).read_text(encoding="utf-8")
        assert "약 한 달 전" not in src and "한 달 전엔 거의" not in src and "최근 3일 " not in src, f
