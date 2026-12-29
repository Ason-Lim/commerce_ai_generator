"""휴대폰 영상 다루기 (2026-12-29) — 올린 영상을 다루기 쉬운 크기로 한 번 바꿔 두고, 릴스를 만들 때 장면으로 꺼내 쓴다.

사용자: '핸드폰에 있는 영상을 활용해서도 릴스가 제작 가능하게'.

* 아이폰(MOV·HEVC·HDR)과 갤럭시(MP4)만 받는다. 형식을 mov 로 못 박아 재생 목록처럼 다른 파일을 읽게 하는 형식을 막는다.
* 바꾼 뒤 원본은 지운다. 찍은 곳·기기 이름 같은 정보도 함께 버린다.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.services.instagram import music, retouch

W, H, FPS = 1080, 1920, 30
MAX_SECONDS = 90  # 릴스 한 개 길이와 같다(studio.MAX_SECONDS). 이보다 길면 앞부분만 쓴다
PREPARE_TIMEOUT = 600
READ = ["-protocol_whitelist", "file,pipe", "-f", "mov"]


class ClipError(ValueError):
    pass


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def is_video(head: bytes) -> bool:
    """MP4·MOV 의 첫머리"""
    return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")


def probe(path: Path) -> dict:
    """{길이, 가로, 세로, 소리, hdr} — 가로·세로는 돌리기 전 값이다."""
    t = subprocess.run(
        [ffmpeg_exe(), "-hide_banner", *READ, "-i", str(path)], capture_output=True, timeout=30
    ).stderr.decode("utf-8", "replace")
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    line = next((x for x in t.splitlines() if "Video:" in x and "attached pic" not in x), "")
    size = re.search(r"[ ,](\d{2,5})x(\d{2,5})[ ,]", line)
    if not dur or not size:
        raise ClipError("영상을 읽지 못했어요. 휴대폰으로 찍은 MP4·MOV 영상을 올려 주세요")
    return {
        "sec": int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]),
        "w": int(size[1]),
        "h": int(size[2]),
        "sound": "Audio:" in t,
        "hdr": "arib-std-b67" in line or "smpte2084" in line,
    }


def check(path: Path) -> dict:
    p = probe(path)
    if p["sec"] < 1.5:
        raise ClipError("영상이 너무 짧아요. 1.5초 이상이어야 해요")
    if min(p["w"], p["h"]) < 360:
        raise ClipError("영상 화면이 너무 작아요. 짧은 쪽이 360픽셀 이상이어야 해요")
    if p["w"] * p["h"] > 9_000_000:
        raise ClipError("영상 화면이 너무 커요. 4K 이하로 찍은 영상을 올려 주세요")
    return p


@lru_cache(maxsize=1)
def _can_tonemap() -> bool:
    t = subprocess.run([ffmpeg_exe(), "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " zscale " in t and " tonemap " in t


def prepare(src: Path, out: Path, small: Path, poster: Path, edits: dict | None = None) -> dict:
    """올린 영상 → 장면용(긴 쪽 1920) · 화면에서 볼 작은 것 · 첫 그림. 돌아간 방향은 바로 선다. edits: 말로 고친 것(retouch.py)"""
    p = check(src)
    room = tempfile.TemporaryDirectory()  # 색 표를 두는 자리
    fix = retouch.video_filter(edits, p["w"], p["h"], Path(room.name)) if edits else ""
    src, out, small, poster = (x.resolve() for x in (src, out, small, poster))
    # 짧은 쪽을 1080 이하로 — 커지게는 하지 않는다. 짝수 크기여야 저장된다
    fit = "scale='if(gt(iw,ih),-2,min(1080,trunc(iw/2)*2))':'if(gt(iw,ih),min(1080,trunc(ih/2)*2),-2)'"
    vf = f"{fix + ',' if fix else ''}{fit},fps={FPS}"
    if p["hdr"] and _can_tonemap():  # 아이폰 HDR 을 그대로 두면 색이 뿌옇게 나온다
        vf += (",zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
               "zscale=t=bt709:m=bt709:r=tv")  # fmt: skip
    vf += ",format=yuv420p,split[a][b];[b]scale=trunc(iw/6)*2:-2[c]"
    tmp = [out.with_suffix(".part.mp4"), small.with_suffix(".part.mp4"), poster.with_suffix(".part.jpg")]

    def enc(crf: str, rate: str) -> list[str]:
        return ["-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-g", "30", "-c:a", "aac", "-b:a", rate,
                "-ac", "2", "-ar", "44100", "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", "+faststart"]  # fmt: skip

    try:
        r = subprocess.run(
            ["nice", "-n", "10", ffmpeg_exe(), "-y", "-loglevel", "error", *READ, "-t", str(MAX_SECONDS), "-i", str(src),
             "-filter_complex", f"[0:v:0]{vf}", "-map", "[a]", *enc("20", "128k"), str(tmp[0]),
             "-map", "[c]", *enc("28", "64k"), str(tmp[1])],
            capture_output=True, timeout=PREPARE_TIMEOUT, cwd=room.name)  # fmt: skip
        if r.returncode == 0:
            r = subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", *READ, "-i", str(tmp[0]), "-frames:v", "1", "-q:v", "3",
                                str(tmp[2])], capture_output=True, timeout=60)  # fmt: skip
        if r.returncode != 0 or not tmp[2].exists():
            raise ClipError("영상을 읽지 못했어요. 다른 영상으로 해 주세요") from None
        got = probe(tmp[0])
        for a, b in zip(tmp, (out, small, poster)):
            a.replace(b)
    except subprocess.TimeoutExpired:
        raise ClipError("영상을 준비하는 데 너무 오래 걸려 멈췄어요. 짧게 잘라 다시 올려 주세요") from None
    finally:
        for t in tmp:
            t.unlink(missing_ok=True)
        room.cleanup()
    return {
        "w": got["w"],
        "h": got["h"],
        "sec": int(got["sec"] * 10) / 10,
        "sound": p["sound"],
        "cut": p["sec"] > MAX_SECONDS + 0.5,
    }


def frames(path: Path, start: float, n: int, whole: bool):
    """장면에 쓸 그림 n장(1080x1920 RGB). 모자라면 마지막 그림을 이어 준다."""
    if whole:  # 잘리는 곳 없이 — 남는 자리는 같은 영상을 흐리게
        vf = (f"split[a][b];[a]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=sigma=5,eq=brightness=-0.12,scale={W}:{H}[bg];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")  # fmt: skip
    else:
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    p = subprocess.Popen([ffmpeg_exe(), "-loglevel", "error", *READ, "-ss", f"{start:.3f}", "-i", str(path), "-frames:v", str(n),
                          "-filter_complex", f"[0:v:0]{vf}", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)  # fmt: skip
    assert p.stdout is not None
    last, size = None, W * H * 3
    try:
        for _ in range(n):
            raw = p.stdout.read(size)
            if len(raw) == size:
                last = raw
            elif last is None:
                raise RuntimeError("영상 장면을 읽지 못했어요")
            yield last
    finally:
        p.stdout.close()
        p.kill()
        p.wait()


def sound(path: Path, start: float, sec: float) -> np.ndarray:
    """영상의 소리(한 줄, 44.1kHz). 작게 녹음된 소리는 4배까지만 키운다."""
    raw = subprocess.run([ffmpeg_exe(), "-loglevel", "error", *READ, "-ss", f"{start:.3f}", "-t", f"{sec:.3f}", "-i", str(path),
                          "-vn", "-ac", "1", "-ar", str(music.SR), "-f", "f32le", "-"], capture_output=True, timeout=120).stdout  # fmt: skip
    x = np.frombuffer(raw[: len(raw) // 4 * 4], "<f4").astype(float)[: int(sec * music.SR)]
    if not len(x):
        return x
    x = x * min(4.0, 0.8 / max(np.abs(x).max(), 1e-6))
    edge = min(len(x) // 2, int(0.08 * music.SR))  # 이어 붙인 곳에서 '틱' 소리가 나지 않게
    if edge:
        x[:edge] *= np.linspace(0, 1, edge)
        x[-edge:] *= np.linspace(1, 0, edge)
    return x


def mix(kind: str, total: float, voices: list[tuple[float, np.ndarray]], song: dict | None = None) -> np.ndarray:
    """음악 + 영상 소리. 영상 소리가 나오는 동안에는 음악을 작게 한다."""
    n = int(total * music.SR)
    buf = music.compose(kind, total, song)[:n] if kind else np.zeros(n)
    buf = np.pad(buf, (0, n - len(buf)))
    low, add = np.ones(n), np.zeros(n)
    for at, x in voices:
        a = int(at * music.SR)
        x = x[: max(0, n - a)]
        add[a : a + len(x)] += x
        low[a : a + len(x)] = 0.2
    if voices and kind:
        k = int(0.3 * music.SR)
        c = np.cumsum(np.pad(low, (k // 2, k - k // 2), mode="edge"))
        low = np.maximum((c[k:] - c[:-k])[:n] / k, 0) if len(c) - k >= n else low
    return np.clip(buf * low + add, -0.98, 0.98)
