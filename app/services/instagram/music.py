"""릴스 기본 음악 (2026-12-29) — 코드로 계산한 단순한 곡. AI 생성도, 남의 음원도 아니다(저작권 걱정 없음).

맥미니에서 ACE-Step 1.5 로 만든 곡을 쓰게 되면 여기에 종류를 더한다.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
KINDS = {"bright": ("밝고 경쾌하게", 112), "cozy": ("포근하게", 76), "upbeat": ("신나게", 126)}
CHORDS = [(60, 64, 67, 72), (55, 59, 62, 67), (57, 60, 64, 69), (53, 57, 60, 65)]


def _hz(m: float) -> float:
    return 440 * 2 ** ((m - 69) / 12)


def compose(kind: str, seconds: float) -> np.ndarray:
    rng = np.random.default_rng(3)
    memo: dict[tuple, np.ndarray] = {}

    def pluck(m, sec, damp=0.996, soft=1):
        key = (m, sec, damp, soft)
        if key not in memo:
            n, size = int(SR / _hz(m)), int(sec * SR)
            buf = rng.uniform(-1, 1, n)
            for _ in range(soft):
                buf = (buf + np.roll(buf, 1)) / 2
            out = np.empty(size)
            for a in range(0, size, n):
                e = min(n, size - a)
                out[a : a + e] = buf[:e]
                buf = damp * 0.5 * (buf + np.roll(buf, 1))
            memo[key] = out * np.minimum(1, np.linspace(sec * 20, 0, size))
        return memo[key]

    def bell(m, sec):
        t, f = np.arange(int(sec * SR)) / SR, _hz(m)
        parts = ((1, 1), (2, 0.35), (3, 0.12), (4, 0.05))
        return sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.6 + k * 0.9)) for k, a in parts) * np.minimum(
            1, t * 150
        )

    buf = np.zeros(int(seconds * SR))

    def add(x, at, gain):
        a = int(at * SR)
        e = min(len(buf), a + len(x))
        if e > a:
            buf[a:e] += x[: e - a] * gain

    q = 60 / KINDS[kind][1]
    t, bar = 0.0, 0
    while t < seconds:
        c = CHORDS[bar % 4]
        if kind == "bright":
            for s, up in ((0, 0), (1, 0), (1.5, 1), (2.5, 1), (3, 0), (3.5, 1)):
                for j, m in enumerate(c[::-1] if up else c):
                    add(pluck(m + 12, 0.9), t + s * q + j * 0.012, 0.16)
            for s, m in ((0, c[2] + 12), (1.5, c[3] + 12), (3, c[1] + 24)):
                add(pluck(m, 1.2, 0.998), t + s * q, 0.3)
        elif kind == "cozy":
            add(bell(c[0] - 12, 3), t, 0.3)
            for s in range(8):
                add(bell((c + c[::-1])[s] + (12 if s in (3, 4) else 0), 2.2), t + s * q / 2, 0.2)
        else:
            tt = np.arange(int(0.22 * SR)) / SR
            kick = np.sin(2 * np.pi * (50 * tt + 7 * (1 - np.exp(-tt * 35)))) * np.exp(-tt * 14)
            hat = np.diff(rng.uniform(-1, 1, 2600), prepend=0) * np.exp(-np.arange(2600) / 420)
            clap = rng.uniform(-1, 1, 6000) * np.exp(-np.arange(6000) / 1100)
            for s in range(4):
                add(kick, t + s * q, 0.75)
                add(hat, t + (s + 0.5) * q, 0.16)
            for s in (1, 3):
                add(clap, t + s * q, 0.16)
            for s in range(8):
                add(pluck(c[0] - 12, 0.3, 0.99, 3), t + s * q / 2, 0.45)
            for s in (0, 0.75, 1.5, 2.5, 3.25):
                for m in c:
                    add(pluck(m + 12, 0.35, 0.992), t + s * q, 0.13)
        t += 4 * q
        bar += 1
    fade = min(len(buf), int(1.6 * SR))
    buf[-fade:] *= np.linspace(1, 0, fade) ** 1.5
    return buf / max(np.abs(buf).max(), 1e-9) * 0.7


def save_wav(sound: np.ndarray, path: Path) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((sound * 32767).astype("<i2").tobytes())


def write_wav(kind: str, seconds: float, path: Path) -> None:
    save_wav(compose(kind, seconds), path)
