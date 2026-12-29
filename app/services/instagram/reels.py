"""사진 릴스 만들기 (2026-12-29) — 사진 1~10장 + 자막 + 음악 → 1080x1920 MP4. AI 를 쓰지 않는다.

서버와 따로 도는 프로그램으로 실행한다(손님 응답이 느려지지 않게, 낮은 우선순위):
    python -m app.services.instagram.reels <job.json>
job = {"scenes": [{"photo": 경로, "text", "sec"}], "music": 종류 또는 "", "out": mp4 경로, "cover": jpg 경로}
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

from app.services.instagram import cards, music

W, H, FPS, FADE = 1080, 1920, 30, 12  # FADE: 장면이 겹쳐 바뀌는 프레임 수


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def make(job: dict) -> None:
    out, tmp = Path(job["out"]), Path(job["out"]).with_suffix(".part.mp4")
    wav = out.with_suffix(".wav")
    scenes = []
    for i, s in enumerate(job["scenes"]):
        with Image.open(s["photo"]) as im:
            photo = im.convert("RGB")
        # 미리 화면 크기의 1.15배로 맞춰 두면 프레임마다 자르기만 해서 빠르다
        base = cards.cover(photo, (int(W * 1.15), int(H * 1.15)))
        scenes.append((base, cards.reel_text((W, H), s.get("text", "")), max(FADE * 2, round(s["sec"] * FPS)), i % 2))
    total = sum(n for _, _, n, _ in scenes)

    def frame(k: int, i: int) -> Image.Image:
        base, cap, n, out_way = scenes[k]
        t = min(i / max(1, n - 1), 1.0)
        im = cards.cover(base, (W, H), zoom=1 + 0.12 * ((1 - t) if out_way else t))
        im.paste(cap, (0, 0), cap)
        return im

    Path(job["cover"]).write_bytes(cards.jpeg(frame(0, 0)))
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
    if job.get("music"):
        music.write_wav(job["music"], total / FPS, wav)
        cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "160k", "-ar", "48000"]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "21",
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
        for k, (_, _, n, _) in enumerate(scenes):
            for i in range(n):
                im = frame(k, i)
                if k and i < FADE:
                    im = Image.blend(frame(k - 1, scenes[k - 1][2] - 1), im, (i + 1) / (FADE + 1))
                p.stdin.write(im.tobytes())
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
