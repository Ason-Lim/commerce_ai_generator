"""릴스 만들기 — 프롬프트·파이프라인 저장과 매번 새로운 음악 (사용자 요청 2026-12-29)"""

from __future__ import annotations

import numpy as np
import pytest

from app.services.instagram import bgm, music, plans, studio
from tests.admin.test_instagram_studio_2026_12_29 import A, B, _photo, folder, web  # noqa: F401


def _pipe(**k) -> dict:
    return {"mode": "pipe", "title": "딸기", "step": 3, "goal": "season", "say": "꼭지를 보세요", "length": 30, "scenes": [], **k}  # fmt: skip


def test_same_request_is_the_same_song_and_new_number_is_a_new_song():
    base = bgm.clean({"mood": "cozy"})
    songs = [music.compose("cozy", 12, {**base, "seed": n}) for n in (1, 2, 3)]
    for i, x in enumerate(songs):
        assert 0.5 < np.abs(x).max() <= 0.71 and x.std() > 0.03
        assert all(abs(np.corrcoef(x, y)[0, 1]) < 0.9 for y in songs[i + 1 :])
    for mood in music.KINDS:
        for tone in ("", *bgm.TONES):
            song = {**bgm.fresh(mood), "tone": tone, "bpm": bgm.LOW}
            x = music.compose(mood, 20, song)
            assert np.isfinite(x).all() and np.array_equal(x, music.compose(mood, 20, song))
            cut = 9 * music.SR  # 15초로 들어 본 곡이 더 긴 릴스에서도 같은 곡이다
            assert np.corrcoef(x[:cut], music.compose(mood, 15, song)[:cut])[0, 1] > 0.99


def test_music_by_talking():
    a = bgm.ask("비 오는 날 잔잔한 피아노 음악")["spec"]
    assert (a["mood"], a["tone"], a["drums"]) == ("cozy", "keys", False)
    b = bgm.ask("조금 더 느리게 해 줘", a)["spec"]
    assert b["bpm"] < a["bpm"] and b["seed"] == a["seed"] and b["tone"] == "keys"  # 같은 가락, 빠르기만
    c = bgm.ask("피아노 말고 기타로, 드럼도 넣어 줘", b)["spec"]
    assert (c["tone"], c["drums"], c["bpm"]) == ("pluck", True, b["bpm"])
    assert bgm.ask("드럼은 빼 줘", c)["spec"]["drums"] is False
    assert bgm.ask("다른 곡으로", c)["spec"]["seed"] != c["seed"]
    assert bgm.ask("너무 빠르지 않게", c)["spec"]["bpm"] < c["bpm"]
    assert bgm.ask("신나는 댄스 음악 120bpm")["spec"] | {"seed": 0} == {"mood": "upbeat", "bpm": 120, "minor": False, "tone": "", "drums": True, "tune": True, "seed": 0}  # fmt: skip
    assert bgm.ask("쓸쓸한 바이올린")["spec"]["minor"] is True


def test_music_says_what_it_cannot_do():
    got = bgm.ask("여자 목소리로 노래 불러 줘")
    assert not got["heard"] and "못 만들어요" in got["reply"]
    assert "말해 주시면" in bgm.ask("보라색 코끼리")["reply"]
    for bad in (None, {}, {"mood": "x"}, "cozy"):
        assert bgm.clean(bad) is None
    assert bgm.clean({"mood": "cozy", "bpm": 9e99, "seed": float("nan"), "tone": "<b>"}) == {"mood": "cozy", "bpm": 76, "minor": False, "tone": "", "drums": False, "tune": True, "seed": 1}  # fmt: skip


def test_reel_keeps_the_song_it_was_made_with(monkeypatch):
    monkeypatch.setattr(studio._POOL, "submit", lambda *a: studio._BUSY.clear())
    song = bgm.ask("따뜻한 피아노")["spec"]
    r = studio.make_reel(A, {"music": "cozy", "song": song, "talk": ["따뜻한 피아노"], "scenes": [{"photo": _photo(A), "sec": 3}]})["reel"]  # fmt: skip
    assert r["song"] == song and studio.state(A)["reels"][0]["bgm"] == bgm.words(song)
    assert studio.file(A, "music", {"data": {"song": song}})[0][:4] == b"RIFF"
    with pytest.raises(studio.StudioError):
        studio.file(A, "music", {"id": "cozy"})
    old = studio.make_reel(A, {"music": "upbeat", "scenes": [{"photo": _photo(A), "sec": 3}]})["reel"]
    assert old["music"] == "upbeat" and old["song"] is None  # 예전 방식 릴스도 그대로 고칠 수 있다


def _clip(owner, vid="aaaaaaaaaaaa", sec=20.0, **k):
    d = studio._load(owner)
    d["videos"].append({"id": vid, "name": "a.mov", "status": "done", "sec": sec, "w": 1080, "h": 1920, "sound": True, **k})  # fmt: skip
    studio._save(owner, d)
    return vid


def test_concept_becomes_scenes():
    p, v = _photo(A), _clip(A)
    media = [{"photo": p}, {"video": v}, {"photo": p}]
    got = plans.draft(A, {"prompt": "딸기 소개 15초 영상, 신나는 음악, 영상 소리도 살려서. 자막은 ‘딸기 30초 손질’ ‘꼭지를 보세요’", "media": media})  # fmt: skip
    s = got["draft"]["scenes"]
    assert abs(sum(x["sec"] for x in s) - 15) < 1 and [x["text"] for x in s][:2] == ["딸기 30초 손질", "꼭지를 보세요"]
    assert s[1]["sound"] is True and got["draft"]["song"]["mood"] == "upbeat"
    assert studio._reel_spec(studio._load(A), got["draft"])["seconds"] <= 90  # 그대로 만들 수 있는 모양
    long = plans.draft(A, {"prompt": "2분짜리로 천천히, 음악은 빼고", "media": media})
    assert sum(x["sec"] for x in long["draft"]["scenes"]) <= 90 and long["draft"]["song"] is None and "줄여" in long["notes"][0]  # fmt: skip
    twice = plans.draft(A, {"prompt": "12초", "media": [{"video": v}]})["draft"]["scenes"]
    assert [x["start"] for x in twice][:2] == [0.0, twice[0]["sec"]]  # 같은 영상은 이어지는 다음 부분을 쓴다
    fast = plans.draft(A, {"prompt": "장면을 빠르게", "media": media})["draft"]["scenes"]
    assert all(x["sec"] == 2.0 for x in fast)


def test_concept_needs_own_files():
    with pytest.raises(studio.StudioError, match="사진이나 영상"):
        plans.draft(A, {"prompt": "멋지게", "media": [{"photo": _photo(B)}]})
    _clip(A, status="making")
    with pytest.raises(studio.StudioError, match="준비"):
        plans.draft(A, {"prompt": "멋지게", "media": [{"video": "aaaaaaaaaaaa"}]})


def test_own_photo_goes_up_as_it_is():
    from io import BytesIO

    from PIL import Image

    for size, want in (((1600, 1200), 4 / 3), ((1200, 1600), 3 / 4), ((900, 2000), 3 / 4), ((3000, 1000), 1.91)):
        b = BytesIO()
        Image.new("RGB", size, "red").save(b, "JPEG")
        pid = studio.add_photo(A, b.getvalue())["id"]
        row = studio.save_post(A, {"kind": "raw", "photo": pid, "big": "얹지 않음", "caption": "오늘 들어온 딸기"})[
            "post"
        ]
        im = Image.open(BytesIO(studio.media(A, "post", row["id"])[0]))
        assert row["big"] == "" and im.width == 1080 and abs(im.width / im.height - want) < 0.01
    with pytest.raises(studio.StudioError, match="사진"):
        studio.save_post(A, {"kind": "raw"})


def test_plan_is_saved_changed_and_deleted():
    pid = _photo(A)
    j = studio.act(A, "plan", {"data": _pipe(scenes=[{"what": "딸기 전체", "sec": 99, "photo": pid, "prompt": "천천히 다가가기"}])})  # fmt: skip
    p = j["state"]["plans"][0]
    assert p["scenes"] == [{"what": "딸기 전체", "sec": 8.0, "text": "", "prompt": "천천히 다가가기", "photo": pid, "video": None}]  # fmt: skip
    assert studio.act(A, "plan", {"id": p["id"], "data": {**p, "step": 9}})["state"]["plans"][0]["step"] == 4
    studio.delete_photo(A, pid)  # 기획만 쓰는 사진은 지울 수 있고, 기획에서는 빈 칸이 된다
    assert studio.state(A)["plans"][0]["scenes"][0]["photo"] is None
    assert studio.act(A, "plan-delete", {"id": p["id"]})["state"]["plans"] == []


def test_prompt_needs_words_and_warns_like_other_texts():
    with pytest.raises(studio.StudioError, match="적어 주세요"):
        plans.save(A, {"mode": "prompt", "prompt": "  "})
    got = plans.save(
        A, {"mode": "prompt", "prompt": "암을 치료하는 딸기, 천천히 다가가기", "media": [{"photo": "남의사진"}]}
    )
    assert got["warnings"] and got["plan"]["media"] == []


def test_plans_stay_with_their_owner(monkeypatch):
    mine = plans.save(A, _pipe())["plan"]["id"]
    theirs = _photo(B)
    assert studio.state(B)["plans"] == []
    with pytest.raises(studio.StudioError):
        plans.save(B, _pipe(), mine)
    with pytest.raises(studio.StudioError):
        plans.delete(B, mine)
    assert plans.save(A, _pipe(scenes=[{"photo": theirs}]))["plan"]["scenes"][0]["photo"] is None
    monkeypatch.setattr(plans, "MAX_PLANS", 2)
    with pytest.raises(studio.StudioError, match="2개까지"):
        plans.save(A, _pipe())
