"""말로 고치는 사진·영상, 여러 장 올리기, 릴스 표지, 연결 확인, 사진 AI 자리 (사용자 요청 2026-12-29)"""

from __future__ import annotations

import io
import json
import subprocess
import zipfile
from datetime import timedelta

import numpy as np
import pytest
from PIL import Image

from app.services.instagram import clips, drawing, publish, retouch, studio
from tests.admin.test_instagram_publish_2026_12_29 import KEY, OK, meta  # noqa: F401
from tests.admin.test_instagram_studio_2026_12_29 import A, B, _photo, _raw, folder, web  # noqa: F401


@pytest.fixture
def now_pool(monkeypatch):
    monkeypatch.setattr(studio._POOL, "submit", lambda fn, *a: fn(*a))


# ── 말 읽기 ──
@pytest.mark.parametrize(("text", "want"), [
    ("조금 더 밝게", {"bright": 1}), ("너무 어두워요", {"bright": 1}), ("사진이 칙칙해요", {"bright": 1}), ("밝기를 올려 줘", {"bright": 1}),
    ("너무 밝아", {"bright": -1}), ("덜 밝게", {"bright": -1}), ("밝지 않게", {"bright": -1}), ("훨씬 밝고 또렷하게", {"bright": 2, "contrast": 2}),
    ("더 맛있어 보이게", {"color": 1}), ("너무 진해요", {"color": -1}), ("노란 기를 빼 줘", {"warm": -1}), ("너무 노란색이에요", {"warm": -1}),
    ("흑백으로", {"mono": True}), ("정사각형으로 잘라 줘", {"shape": "1:1"}), ("릴스에 맞게 잘라 줘", {"shape": "9:16"}),
    ("왼쪽으로 돌려", {"turn": 270}), ("좌우 뒤집어 줘", {"flip": True}), ("선명하게", {"sharp": 1}),
])  # fmt: skip
def test_words_become_edits(text, want):
    got = retouch.ask(text)
    assert got["heard"] and not got["ai"] and got["edits"] == {**retouch.BLANK, **want}


def test_keeps_going_from_the_last_edit_and_back():
    a = retouch.ask("밝게")["edits"]
    b = retouch.ask("조금 더 밝고 따뜻하게", a)["edits"]
    assert (b["bright"], b["warm"]) == (2, 1)
    assert retouch.ask("너무 밝아", b)["edits"]["bright"] == 1
    top = {**retouch.BLANK, "bright": 3}
    assert "더 할 수 없어" in retouch.ask("더 밝게", top)["reply"] and retouch.ask("더 밝게", top)["edits"] == top
    assert retouch.ask("원래대로", b)["edits"] == retouch.BLANK


def test_says_what_needs_the_drawing_engine():
    for t in ("뒤에 사람 지워 줘", "배경을 하얗게 바꿔 줘", "김이 나는 모습을 넣어 줘"):
        got = retouch.ask(t)
        assert got["ai"] and not got["heard"] and "사진 AI" in got["reply"]
    assert not retouch.ask("보라색 코끼리")["heard"]
    assert retouch.clean({"bright": 99, "turn": 45, "shape": "x", "sharp": float("nan"), "mono": 1}) == {**retouch.BLANK, "bright": 3}  # fmt: skip


# ── 사진 ──
def test_photo_edit_makes_a_new_photo_and_leaves_the_original():
    pid = _photo(A, size=(1200, 900), color=(120, 90, 60))
    before = studio.media(A, "photo", pid)[0]
    e = {**retouch.BLANK, "bright": 2, "shape": "1:1"}
    seen = Image.open(io.BytesIO(studio.file(A, "fix", {"data": {"photo": pid, "edits": e}})[0]))
    row = studio.act(A, "fix-save", {"data": {"photo": pid, "edits": e}})["photo"]
    after = Image.open(io.BytesIO(studio.media(A, "photo", row["id"])[0]))
    assert row["id"] != pid and after.size == (900, 900) and seen.size == (750, 750)
    assert after.getpixel((450, 450))[0] > 135 and studio.media(A, "photo", pid)[0] == before
    assert all(abs(a - b) <= 3 for a, b in zip(after.getpixel((450, 450)), seen.getpixel((375, 375)), strict=True))
    with pytest.raises(studio.StudioError, match="고친 것이 없어요"):
        studio.act(A, "fix-save", {"data": {"photo": pid, "edits": {}}})
    with pytest.raises(studio.StudioError):  # 남의 사진
        studio.act(B, "fix-save", {"data": {"photo": pid, "edits": e}})


def test_colors_go_the_way_people_say():
    im = Image.new("RGB", (400, 400), (150, 120, 90))
    px = lambda **k: retouch.photo(im, k).getpixel((200, 200))  # noqa: E731
    assert max(abs(a - b) for a, b in zip(px(sharp=1), (150, 120, 90), strict=True)) <= 1
    assert px(bright=1)[1] > 120 > px(bright=-1)[1]
    assert px(warm=2)[0] > 150 and px(warm=2)[2] < 90 and px(warm=-2)[2] > 90
    r, g, b = px(mono=True)
    assert r == g == b
    assert px(color=2)[0] - px(color=2)[2] > 60 > px(color=-2)[0] - px(color=-2)[2]
    white = retouch.photo(Image.new("RGB", (9, 9), "white"), {"bright": 3, "contrast": 3}).getpixel((4, 4))
    assert white == (255, 255, 255)
    assert retouch.photo(Image.new("RGB", (900, 600)), {"turn": 90, "shape": "9:16"}).size == (506, 900)


# ── 영상 ──
def test_video_edit_looks_like_its_preview(tmp_path, now_pool):
    src = tmp_path / "a.mp4"
    subprocess.run([clips.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=0x786040:s=640x480:d=2:r=30", "-f", "lavfi", "-i", "sine=d=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(src)], check=True)  # fmt: skip
    with src.open("rb") as f:
        vid = studio.add_video(A, f, "a.mp4")["id"]
    e = {**retouch.BLANK, "bright": 2, "warm": 1, "shape": "1:1", "turn": 90, "sharp": 1}
    seen = Image.open(io.BytesIO(studio.file(A, "fix", {"data": {"video": vid, "edits": e}})[0]))
    row = studio.act(A, "fix-save", {"data": {"video": vid, "edits": e}})["video"]
    v = next(x for x in studio.state(A)["videos"] if x["id"] == row["id"])
    assert (v["status"], v["w"], v["h"], v["sound"]) == ("done", 480, 480, True) and seen.size == (480, 480)
    got = np.asarray(Image.open(io.BytesIO(studio.media(A, "clip-cover", row["id"])[0])).convert("RGB"))[240, 240]
    assert np.abs(got.astype(int) - np.asarray(seen.convert("RGB"))[240, 240]).max() <= 8
    assert next(x for x in studio.state(A)["videos"] if x["id"] == vid)["status"] == "done"


# ── 여러 장 ──
def _many(n=3, **k):
    ids = [_photo(A, size=s) for s in [(1200, 1200), (900, 1600), (1600, 900)][:n]]
    return studio.act(A, "post", {"data": {"kind": "raw", "photo": ids[0], "more": ids[1:], "caption": "세 장", **k}})["post"], ids  # fmt: skip


def test_many_photos_in_one_post(meta):  # noqa: F811
    p, ids = _many()
    assert [Image.open(f).size for f in studio.post_files(A, p)] == [(1080, 1080)] * 3
    assert studio.media(A, "slide", f"{p['id']}.3")[0]
    with pytest.raises(studio.StudioError):
        studio.media(A, "slide", f"{p['id']}.4")
    assert {"게시물/01.jpg", "게시물/01_2.jpg", "게시물/01_3.jpg"} <= set(zipfile.ZipFile(io.BytesIO(studio.bundle(A))).namelist())  # fmt: skip
    with pytest.raises(studio.StudioError, match="쓰는 사진"):
        studio.delete_photo(A, ids[2])
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    assert len(list((studio._dir(A) / "out").glob("*.jpg"))) == 3
    publish.tick()
    sent = [c[2] for c in meta.calls if c[1] == "media"]
    assert [c.get("is_carousel_item") for c in sent] == ["true"] * 3 + [None]
    assert sent[3]["media_type"] == "CAROUSEL" and sent[3]["children"] == "900,900,900" and sent[3]["caption"] == "세 장"  # fmt: skip
    assert all("caption" not in c for c in sent[:3]) and len({c["image_url"] for c in sent[:3]}) == 3
    assert studio.state(A)["outbox"][0]["status"] == "done" and not list((studio._dir(A) / "out").glob("*"))


def test_fewer_photos_removes_old_files_and_history_brings_them_back():
    p, ids = _many()
    studio.act(A, "post", {"id": p["id"], "data": {**p, "more": ids[1:2]}})
    assert len(list((studio._dir(A) / "posts").glob("*.jpg"))) == 2
    studio.act(A, "photo-delete", {"id": ids[2]})  # 지금은 안 쓰지만 옛 버전이 쓴다
    studio.act(A, "restore", {"id": studio.state(A)["versions"][1]["id"]})
    assert len(studio.state(A)["posts"][0]["more"]) == 2 and len(list((studio._dir(A) / "posts").glob("*.jpg"))) == 3
    studio.act(A, "post-delete", {"id": p["id"]})
    assert not list((studio._dir(A) / "posts").glob("*.jpg"))


def test_too_many_photos():
    pid = _photo(A)
    with pytest.raises(studio.StudioError, match="10장"):
        studio.act(A, "post", {"data": {"kind": "raw", "photo": pid, "more": [pid] * 10}})


def test_reel_goes_with_its_cover(meta, monkeypatch):  # noqa: F811
    monkeypatch.setattr(studio._POOL, "submit", lambda *a: studio._BUSY.clear())
    rid = studio.make_reel(A, {"title": "릴스", "scenes": [{"photo": _photo(A), "sec": 3}]})["reel"]["id"]
    d = studio._load(A)
    d["reels"][0]["status"] = "done"
    studio._save(A, d)
    studio._put(studio._dir(A) / "reels" / f"{rid}.mp4", b"x")
    studio._put(studio._dir(A) / "reels" / f"{rid}.jpg", _raw((1080, 1920)))
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "reel", "id": rid}])
    publish.tick()
    sent = next(c[2] for c in meta.calls if c[1] == "media")
    assert sent["video_url"].endswith(".mp4") and sent["cover_url"].endswith(".jpg") and "is_ai_generated" not in sent


# ── 연결이 살아 있나 ──
def test_unified_key_is_checked_every_day(meta, monkeypatch):  # noqa: F811
    meta.unified = True
    publish.connect(A, KEY, OK)
    t = studio.now()
    meta.calls.clear()
    publish.tick()
    assert not meta.calls  # 하루가 지나기 전에는 묻지 않는다
    meta.fail["content_publishing_limit"] = (400, {"error": {"code": 190}})
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=2))
    publish.tick()
    assert "끊겼어요" in studio.state(A)["account"]["problem"]
    meta.fail["content_publishing_limit"] = (500, {})  # 메타가 잠깐 아픈 것은 끊긴 것이 아니다
    monkeypatch.setattr(publish, "now", lambda: t + timedelta(days=4))
    publish.tick()
    assert "끊겼어요" in studio.state(A)["account"]["problem"]
    meta.fail.clear()
    publish.connect(A, KEY, OK)  # 끊지 않고 새 키만 넣는다
    assert studio.state(A)["account"]["problem"] == ""


def test_cut_connection_while_posting_is_told_at_once(meta):  # noqa: F811
    publish.connect(A, KEY, OK)
    p, _ = _many(1)
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    meta.fail["media"] = (400, {"error": {"code": 190}})
    publish.tick()
    s = studio.state(A)
    assert s["outbox"][0]["status"] == "failed" and "끊겼어요" in s["account"]["problem"]


# ── 사진 AI ──
class Comfy:
    """ComfyUI 흉내"""

    def __init__(self):
        self.flow, self.up = None, None

    def post(self, url, files=None, json=None, timeout=0):
        if url.endswith("/upload/image"):
            self.up = files["image"][1]
            return _J({"name": "in.jpg", "subfolder": ""})
        self.flow = json["prompt"]
        return _J({"prompt_id": "p1"})

    def get(self, url, params=None, timeout=0):
        if "/history/" in url:
            return _J({"p1": {"outputs": {"9": {"images": [{"filename": "o.png", "subfolder": "", "type": "output"}]}}}})  # fmt: skip
        return _J({}, _raw((1024, 1024), "green", "PNG"))


class _J:
    def __init__(self, body, content=b""):
        self.body, self.content = body, content

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


@pytest.fixture
def comfy(tmp_path, monkeypatch):
    c = Comfy()
    flow = {"1": {"inputs": {"text": "{{prompt}}", "seed": "{{seed}}"}}}
    (tmp_path / "wf").mkdir()
    (tmp_path / "wf" / "make.json").write_text(json.dumps(flow))
    (tmp_path / "wf" / "edit.json").write_text(json.dumps({**flow, "2": {"inputs": {"image": "{{image}}"}}}))
    monkeypatch.setenv("INSTAGRAM_COMFY_DIR", str(tmp_path / "wf"))
    monkeypatch.setenv("INSTAGRAM_COMFY_URL", "http://127.0.0.1:8188")
    monkeypatch.setattr(drawing, "_http", c)
    return c


def test_drawing_is_off_until_connected_and_never_outside(monkeypatch, comfy):
    assert studio.state(A)["options"]["ai"] == {"make": True, "edit": True}
    for bad in ("", "https://api.example.com", "http://8.8.8.8:8188", "file:///etc", "http://127.0.0.1.example.com"):
        monkeypatch.setenv("INSTAGRAM_COMFY_URL", bad)
        assert studio.state(A)["options"]["ai"] == {"make": False, "edit": False}
        with pytest.raises(studio.StudioError, match="연결되지"):
            studio.act(A, "draw", {"data": {"prompt": "딸기"}})


def test_draw_then_post_with_ai_label(comfy, now_pool, meta):  # noqa: F811
    studio.act(A, "draw", {"data": {"prompt": '하얀 접시의 "딸기"'}})
    s = studio.state(A)
    got = s["drawings"][0]
    assert got["status"] == "done" and s["photos"][0]["id"] == got["result"] and s["photos"][0]["ai"] is True
    assert comfy.flow["1"]["inputs"]["text"] == '하얀 접시의 "딸기"' and isinstance(comfy.flow["1"]["inputs"]["seed"], int)  # fmt: skip
    studio.act(A, "draw", {"data": {"prompt": "배경을 하얗게", "photo": got["result"]}})
    assert comfy.up[:2] == b"\xff\xd8" and comfy.flow["2"]["inputs"]["image"] == "in.jpg"
    fixed = studio.act(A, "fix-save", {"data": {"photo": got["result"], "edits": {"bright": 1}}})["photo"]
    assert fixed["ai"] is True  # 고쳐도 AI 사진이다
    p = studio.act(A, "post", {"data": {"kind": "raw", "photo": fixed["id"]}})["post"]
    publish.connect(A, KEY, OK)
    publish.send(A, [{"kind": "post", "id": p["id"]}])
    publish.tick()
    assert next(c[2] for c in meta.calls if c[1] == "media")["is_ai_generated"] == "true"


def test_drawing_failure_is_told(comfy, now_pool, monkeypatch):
    monkeypatch.setattr(comfy, "post", lambda *a, **k: (_ for _ in ()).throw(drawing.requests.ConnectionError("x")))
    studio.act(A, "draw", {"data": {"prompt": "딸기"}})
    s = studio.state(A)
    assert s["drawings"][0]["status"] == "failed" and "연결하지 못했어요" in s["drawings"][0]["error"] and not s["photos"]  # fmt: skip
