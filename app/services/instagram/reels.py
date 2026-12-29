"""릴스 만들기 (2026-12-29) — 사진·휴대폰 영상 1~10장면 + 자막 + 음악 → 1080x1920 MP4. AI 를 쓰지 않는다.

서버와 따로 도는 프로그램으로 실행한다(손님 응답이 느려지지 않게, 낮은 우선순위):
    python -m app.services.instagram.reels <job.json>
job = {"scenes": [{"photo": 경로, "text", "sec"}, {"video": 경로, "start", "whole", "sound", "text", "sec"}], "music": 종류 또는 "", "song": 곡 설정 또는 null, "out": mp4 경로, "cover": jpg 경로}
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

from app.services.instagram import cards, clips, music
from app.services.instagram.clips import FPS, H, W, ffmpeg_exe

FADE = 12  # 장면이 겹쳐 바뀌는 프레임 수


def _frames(s: dict, n: int, out_way: bool):
    """장면 하나의 그림 n장 (자막까지)"""
    cap = cards.reel_text((W, H), s.get("text", ""))
    if s.get("video"):
        for raw in clips.frames(Path(s["video"]), s["start"], n, bool(s.get("whole"))):
            im = Image.frombytes("RGB", (W, H), raw)
            im.paste(cap, (0, 0), cap)
            yield im
        return
    with Image.open(s["photo"]) as im:
        photo = im.convert("RGB")
    # 미리 화면 크기의 1.15배로 맞춰 두면 프레임마다 자르기만 해서 빠르다
    base = cards.cover(photo, (int(W * 1.15), int(H * 1.15)))
    for i in range(n):
        t = min(i / max(1, n - 1), 1.0)
        im = cards.cover(base, (W, H), zoom=1 + 0.12 * ((1 - t) if out_way else t))
        im.paste(cap, (0, 0), cap)
        yield im


def make(job: dict) -> None:
    out, tmp = Path(job["out"]), Path(job["out"]).with_suffix(".part.mp4")
    wav = out.with_suffix(".wav")
    lengths = [max(FADE * 2, round(s["sec"] * FPS)) for s in job["scenes"]]
    total = sum(lengths)
    cmd = [
        ffmpeg_exe(),
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    voices = [
        (sum(lengths[:k]) / FPS, clips.sound(Path(s["video"]), s["start"], lengths[k] / FPS))
        for k, s in enumerate(job["scenes"])
        if s.get("video") and s.get("sound")
    ]
    if job.get("music") or voices:
        music.save_wav(clips.mix(job.get("music") or "", total / FPS, voices, job.get("song")), wav)
        cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "128k", "-ar", "48000"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
        "-maxrate",
        "20M",
        "-bufsize",
        "20M",
        "-bf",
        "0",
        "-use_editlist",
        "0",  # 인스타그램 API 조건: 편집 목록 없음, 25Mbps 이하
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-t",
        f"{total / FPS:.3f}",
        str(tmp),
    ]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert p.stdin is not None
    try:
        before = None  # 앞 장면의 마지막 그림 — 다음 장면과 겹쳐 바뀐다
        for k, s in enumerate(job["scenes"]):
            im = None
            for i, im in enumerate(_frames(s, lengths[k], k % 2 == 1)):
                if k == i == 0:
                    Path(job["cover"]).write_bytes(cards.jpeg(im))
                shown = Image.blend(before, im, (i + 1) / (FADE + 1)) if before is not None and i < FADE else im
                p.stdin.write(shown.tobytes())
            before = im
        p.stdin.close()
        if p.wait(timeout=120) != 0:
            raise RuntimeError("영상 파일을 만들지 못했어요")
        tmp.replace(out)
    finally:
        if p.poll() is None:
            p.kill()
        tmp.unlink(missing_ok=True)
        wav.unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        os.nice(10)
    except OSError:
        pass
    make(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
