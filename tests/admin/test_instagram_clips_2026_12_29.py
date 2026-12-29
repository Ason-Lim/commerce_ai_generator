"""휴대폰 영상으로 릴스 만들기 (2026-12-29) — 아이폰·갤럭시 형식, 구간·소리, 남의 영상, 위험한 파일."""

from __future__ import annotations

import io
import json
import subprocess
import time

import numpy as np
import pytest
from PIL import Image

from app.services.instagram import clips, music, studio
from tests.admin.test_instagram_studio_2026_12_29 import A, B, _photo, _raw, folder, web  # noqa: F401


def _clip(tmp_path, name="a.mp4", *, size="1280x720", sec=3, extra=(), sound=True, color=None):
    p = tmp_path / name
    src = f"color=c={color}:s={size}:r=30:d={sec}" if color else f"testsrc2=s={size}:r=30:d={sec}"
    cmd = [clips.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", src]
    if sound:
        cmd += ["-f", "lavfi", "-i", f"sine=f=440:d={sec}", "-c:a", "aac"]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", *extra, str(p)], check=True)
    return p


def _wait(rid):
    end = time.time() + 180
    while rid in studio._BUSY and time.time() < end:
        time.sleep(0.1)


def _add(owner, path):
    with path.open("rb") as f:
        rid = studio.add_video(owner, f, path.name)["id"]
    _wait(rid)
    return next(v for v in studio.state(owner)["videos"] if v["id"] == rid)


def _pixel(path, at, xy=(540, 300)):
    raw = subprocess.run([clips.ffmpeg_exe(), "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                          "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout  # fmt: skip
    return Image.open(io.BytesIO(raw)).convert("RGB").getpixel(xy)


def test_iphone_style_video_is_turned_upright_and_original_removed(folder, tmp_path):  # noqa: F811
    base = _clip(tmp_path, "base.mp4", size="1920x1080", extra=("-metadata", "location=+37.5+127.0/"))
    mov = tmp_path / "IMG_1.MOV"  # 옆으로 저장하고 '돌려서 보기' 표시를 단 휴대폰 영상
    subprocess.run([clips.ffmpeg_exe(), "-y", "-loglevel", "error", "-display_rotation", "90", "-i", str(base), "-c", "copy", str(mov)], check=True)  # fmt: skip
    v = _add(A, mov)
    assert v["status"] == "done", v["error"]
    assert (v["w"], v["h"], v["sound"], v["cut"]) == (1080, 1920, True, False) and 2.8 < v["sec"] <= 3.1
    files = sorted(p.name for p in (folder / A / "videos").iterdir())
    assert files == sorted(f"{v['id']}{e}" for e in (".jpg", ".mp4", ".small.mp4"))
    assert b"+37.5" not in (folder / A / "videos" / f"{v['id']}.mp4").read_bytes()
    assert studio.media(A, "clip", v["id"])[1] == "video/mp4"
    assert studio.media(A, "clip-cover", v["id"])[1] == "image/jpeg"


def test_hevc_hdr_video(tmp_path):
    """아이폰 기본 설정 — HEVC 10비트 HLG"""
    tag = "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc"
    p = _clip(tmp_path, "hdr.mov", sec=2, extra=("-vf", f"format=yuv420p10le,{tag}", "-c:v", "libx265", "-x265-params",
              "log-level=none", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"))  # fmt: skip
    assert clips.probe(p)["hdr"]
    v = _add(A, p)
    assert v["status"] == "done", v["error"]


def test_reel_with_photo_and_video(folder, tmp_path):  # noqa: F811
    red = _photo(A)
    # 앞 2초 파랑, 뒤 2초 초록 — 시작 자리를 2초로 고르면 초록만 나와야 한다
    parts = [_clip(tmp_path, f"{c}.mp4", sec=2, color=c, size="720x1280") for c in ("blue", "lime")]
    two = tmp_path / "two.mp4"
    subprocess.run([clips.ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(parts[0]), "-i", str(parts[1]), "-filter_complex",
                    "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1", str(two)], check=True)  # fmt: skip
    v = _add(A, two)
    r = studio.make_reel(A, {"title": "섞기", "music": "bright", "scenes": [
        {"photo": red, "sec": 1.5}, {"video": v["id"], "start": 2.1, "sec": 1.5, "sound": True, "text": "직접 찍은 영상"}]})["reel"]  # fmt: skip
    _wait(r["id"])
    got = studio.state(A)["reels"][0]
    assert got["status"] == "done", got["error"]
    out = folder / A / "reels" / f"{r['id']}.mp4"
    info = clips.probe(out)
    assert (info["w"], info["h"], info["sound"]) == (1080, 1920, True) and abs(info["sec"] - 3) < 0.15
    assert _pixel(out, 0.5)[0] > 180
    g = _pixel(out, 2.5)
    assert g[1] > 180 and g[2] < 80
    with pytest.raises(studio.StudioError, match="쓰는 영상"):
        studio.delete_video(A, v["id"])
    studio.delete_reel(A, r["id"])
    studio.delete_video(A, v["id"])
    assert not list((folder / A / "videos").iterdir())


def test_whole_keeps_wide_picture_and_short_clip_holds_last_frame(tmp_path):
    p = _clip(tmp_path, size="1280x720", sec=2, color="white", sound=False)
    f = list(clips.frames(p, 1.5, 30, True))
    assert len(f) == 30 and f[-1] == f[-2]
    im = Image.frombytes("RGB", (1080, 1920), f[0])
    assert min(im.getpixel((540, 960))) > 240 and max(im.getpixel((540, 60))) < 240  # 가운데는 원래 밝기, 위는 어둡게


def test_music_gets_quiet_only_while_video_sounds():
    n = music.SR
    a = clips.mix("bright", 6, [(2.0, np.zeros(2 * n))])
    b = clips.mix("bright", 6, [])
    assert len(a) == len(b) == 6 * n

    def ratio(t):
        return np.abs(a[int(t * n) : int((t + 0.5) * n)]).sum() / np.abs(b[int(t * n) : int((t + 0.5) * n)]).sum()

    assert ratio(1.0) > 0.98 and abs(ratio(2.75) - 0.2) < 0.02 and ratio(4.4) > 0.98
    assert np.abs(clips.mix("", 1, [(0.5, np.ones(5 * n))])).max() <= 0.98


@pytest.mark.parametrize("raw", [b"", b"#EXTM3U\n#EXT-X-VERSION:3\nfile:///etc/passwd", b"ffconcat version 1.0\nfile /etc/passwd",
                                 b"\0\0\0\x18ftypmp42" + b"\0" * 500, _raw()])  # fmt: skip
def test_not_a_phone_video(raw, folder):  # noqa: F811
    with pytest.raises(studio.StudioError):
        studio.add_video(A, io.BytesIO(raw), "x.mp4")
    assert not studio.state(A)["videos"] and not list((folder / A).glob("videos/*"))


def test_limits(folder, tmp_path, monkeypatch):  # noqa: F811
    with pytest.raises(studio.StudioError, match="짧아요"):
        _add(A, _clip(tmp_path, "s.mp4", sec=1))
    p = _clip(tmp_path, sec=2, sound=False)
    monkeypatch.setattr(studio._POOL, "submit", lambda *a: None)
    vid = studio.add_video(A, p.open("rb"))["id"]
    with pytest.raises(studio.StudioError, match="준비 중"):
        studio.make_reel(A, {"scenes": [{"video": vid}]})
    with pytest.raises(studio.StudioError, match="준비하는 중"):
        studio.delete_video(A, vid)
    studio._BUSY.clear()  # 서버가 꺼졌다 켜짐
    assert studio.state(A)["videos"][0]["status"] == "failed"
    studio.delete_video(A, vid)
    monkeypatch.setattr(studio, "MAX_VIDEO_BYTES", 1000)
    with pytest.raises(studio.StudioError, match="이하로"):
        studio.add_video(A, p.open("rb"))
    monkeypatch.setattr(studio, "MAX_VIDEO_BYTES", 95_000_000)
    monkeypatch.setattr(studio, "DAILY_VIDEOS", 1)
    with pytest.raises(studio.StudioError, match="하루"):
        studio.add_video(A, p.open("rb"))
    assert not list((folder / A / "videos").iterdir())


def test_scene_values_are_kept_inside_the_clip():
    d = {"videos": [{"id": "v", "status": "done", "sec": 4.0, "sound": False}], "photos": []}
    s = studio._reel_spec(d, {"scenes": [{"video": "v", "start": 99, "sec": 99, "sound": True, "whole": 1}]})["scenes"][
        0
    ]
    assert (s["start"], s["sec"], s["sound"], s["whole"]) == (2.5, 1.5, False, False)
    s = studio._reel_spec(d, {"scenes": [{"video": "v", "start": float("nan"), "sec": "x"}]})["scenes"][0]
    assert (s["start"], s["sec"]) == (0.0, 3.0)


def test_old_saved_file_still_opens(folder):  # noqa: F811
    studio.save_post(A, {"kind": "color", "big": "하나"})
    f = folder / A / "studio.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    del d["videos"]
    f.write_text(json.dumps(d), encoding="utf-8")
    assert studio.state(A)["videos"] == [] and len(studio.state(A)["posts"]) == 1


def test_doors(web, tmp_path):  # noqa: F811
    c, (k1, k2) = web
    api, p = "/seller/api/instagram/", _clip(tmp_path, sec=2).read_bytes()
    up = {"file": ("a.mp4", p, "video/mp4")}
    assert c.post("/admin/api/instagram/video", files=up).status_code == 401
    assert c.post(api + "video", data={"key": "x" * 24}, files=up).status_code == 400
    vid = c.post(api + "video", data={"key": k1}, files=up).json()["video"]["id"]
    _wait(vid)
    assert c.post(api + "file", json={"key": k1, "action": "clip", "id": vid}).headers["content-type"] == "video/mp4"
    assert c.post(api + "file", json={"key": k2, "action": "clip", "id": vid}).status_code == 400
    assert c.post(api + "act", json={"key": k2, "action": "video-delete", "id": vid}).status_code == 400
    assert c.post(api + "act", json={"key": k2, "action": "reel", "data": {"scenes": [{"video": vid}]}}).status_code == 400  # fmt: skip
    assert B not in vid
