"""2026-12-13 사용자: 레시피 모으기 — 유튜브 주소로 양식 칸 반자동 채우기 (저장하지 않음, 원문 자막은 남기지 않음)."""

import json

import pytest

from app.admin.ops import recipe_youtube as RY

VID = "AbCdEfGhIjK"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VID}&t=30s",
        f"https://youtu.be/{VID}?si=x",
        f"https://m.youtube.com/shorts/{VID}",
        f"youtube.com/embed/{VID}",
        VID,
    ],
)
def test_video_id(url):
    assert RY.video_id(url) == VID


@pytest.mark.parametrize(
    "url", ["https://example.com/watch?v=AbCdEfGhIjK", "https://www.youtube.com/@channel", "", "딸기"]
)
def test_not_a_video(url):
    assert RY.video_id(url) is None


class _Snip:
    def __init__(self, text):
        self.text = text


class _Got:
    snippets = [_Snip("[음악]"), _Snip("찹쌀가루 150그램에"), _Snip("물 170을 넣고")]
    language_code = "ko"
    is_generated = True


META = {
    "title": "딸기모찌 만들기",
    "channel": "요리채널",
    "published": "2026-11-30",
    "description": "재료: 찹쌀가루 150g, 설탕 30g, 물 170g, 딸기 6개, 흰앙금 180g",
    "by": "YouTube Data API",
}
OUT = {
    "title": "딸기 모찌",
    "aliases": ["딸기찹쌀떡"],
    "category": "디저트",
    "servings": "6개",
    "time": "",
    "level": "보통",
    "tools": "전자레인지, 볼",
    "ingredients": [
        {"name": "찹쌀 반죽", "items": [{"name": "찹쌀가루", "amount": "150g"}, {"name": "물", "amount": "170g"}]}
    ],
    "steps": ["찹쌀가루·설탕·물을 섞어요.", "전자레인지(700W)에 2분 돌려요."],
    "tips": [],
    "storage": "",
    "season_note": "",
    "missing": ["걸리는 시간", "보관 방법"],
    "notes": ["자막의 '물 170'은 설명란 170g 과 같아요"],
}


def test_draft_from_fills_form_without_saving(tmp_path, monkeypatch):
    monkeypatch.setenv("RECIPE_DRAFTS_DIR", str(tmp_path))
    seen = {}

    def ask(text):
        seen["payload"] = json.loads(text)
        return OUT

    r = RY.draft_from(
        f"https://youtu.be/{VID}",
        ask=ask,
        fetcher=lambda vid, languages: _Got(),
        meta_fn=lambda vid: META,
        env={"YOUTUBE_API_KEY": "k"},
    )
    d = r["draft"]
    assert d["title"] == "딸기 모찌" and d["status"] == "draft" and d["tried"] == "no" and d["twist"] == ""
    assert d["ingredients"][0]["items"][0] == {"name": "찹쌀가루", "amount": "150g"}
    assert (
        "요리채널 「딸기모찌 만들기」" in d["refs"] and f"watch?v={VID}" in d["refs"] and "자막(자동 생성)" in d["refs"]
    )
    assert "영상에 없던 것: 걸리는 시간, 보관 방법" in d["memo"] and "AI 가 뽑은 초안" in d["memo"]
    assert "[음악]" not in seen["payload"]["자막"] and seen["payload"]["자막 종류"] == "자동 생성"
    assert "150그램에" not in json.dumps(d, ensure_ascii=False)  # 자막 원문은 남기지 않음
    assert not list(tmp_path.iterdir())  # 저장하지 않음
    assert r["source"]["transcript"] and r["source"]["description"]


def test_no_transcript_uses_description(monkeypatch):
    class Off(Exception):
        pass

    Off.__name__ = "TranscriptsDisabled"

    def fetch(vid, languages):
        raise Off()

    r = RY.draft_from(VID, ask=lambda t: OUT, fetcher=fetch, meta_fn=lambda vid: META, env={"YOUTUBE_API_KEY": "k"})
    assert "자막이 꺼져 있어요" in " ".join(r["warnings"]) and "자막(" not in r["draft"]["refs"]


def test_nothing_to_read_is_an_error():
    with pytest.raises(ValueError, match="자막도 설명란도"):
        RY.draft_from(
            VID,
            ask=lambda t: OUT,
            fetcher=lambda vid, languages: [],
            meta_fn=lambda vid: dict(META, description=""),
            env={},
        )
    with pytest.raises(ValueError, match="유튜브 영상 주소가 아니에요"):
        RY.draft_from("https://example.com/x", ask=lambda t: OUT)


def test_bad_category_and_level_are_cleared():
    r = RY.draft_from(
        VID,
        ask=lambda t: dict(OUT, category="양식", level="중간"),
        fetcher=lambda vid, languages: _Got(),
        meta_fn=lambda vid: META,
        env={"YOUTUBE_API_KEY": "k"},
    )
    assert r["draft"]["category"] == "" and r["draft"]["level"] == ""
