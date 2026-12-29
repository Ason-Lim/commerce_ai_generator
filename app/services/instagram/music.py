"""릴스 기본 음악 (2026-12-29) — 코드로 계산한 단순한 곡. AI 생성도, 남의 음원도 아니다(저작권 걱정 없음).

곡 번호(seed)가 다르면 화음 순서·높이·가락·반주가 달라진다(사용자: '음악은 매번 새로 생성'). 빠르기·느낌·악기는 손님 말에서 온다(bgm.py).
같은 설정이면 늘 같은 곡이라 들어 본 곡이 그대로 릴스에 들어간다.
맥미니에서 ACE-Step 1.5 로 만든 곡을 쓰게 되면 여기에 종류를 더한다.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
KINDS = {"bright": ("밝고 경쾌하게", 112), "cozy": ("포근하게", 76), "upbeat": ("신나게", 126)}
CHORDS = [(60, 64, 67, 72), (55, 59, 62, 67), (57, 60, 64, 69), (53, 57, 60, 65)]


MAX_SEED = 999_999_999
# 새 곡의 화음 순서 (다장조, 가단조). 네 음은 낮은 음부터
_C, _DM, _EM, _F, _G, _AM = (60, 64, 67, 72), (62, 65, 69, 74), (59, 64, 67, 71), (57, 60, 65, 69), (59, 62, 67, 71), (57, 60, 64, 69)  # fmt: skip
SONGS = [(_C, _AM, _F, _G), (_F, _G, _EM, _AM), (_AM, _F, _C, _G), (_C, _EM, _F, _G), (_F, _C, _DM, _G), (_C, _F, _AM, _G), (_C, _DM, _EM, _F)]  # fmt: skip
MINOR = [(_AM, _F, _C, _G), (_AM, _DM, _EM, _AM), (_AM, _EM, _F, _G), (_AM, _F, _DM, _EM)]
SCALE = (72, 74, 76, 79, 81, 84)  # 가락 — 어느 화음에도 크게 부딪히지 않는 다섯 음


def _hz(m: float) -> float:
    return 440 * 2 ** ((m - 69) / 12)


def compose(kind: str, seconds: float, song: dict | None = None) -> np.ndarray:
    """song(bgm.clean 이 만든 설정)이 있으면 그 곡, 없으면 예전 릴스가 쓰던 세 곡 중 하나"""
    if song:
        return _new_song(song, seconds)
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


def _new_song(s_: dict, seconds: float) -> np.ndarray:
    kind, seed = s_["mood"], s_["seed"]
    pick = np.random.default_rng(seed)  # 곡의 모양을 정한다 — 길이가 달라도 같은 곡이 되게 소리용 난수와 나눈다
    noise = np.random.default_rng(seed + 1)
    songs = MINOR if s_["minor"] else SONGS
    song = songs[pick.integers(12) % len(songs)]
    up = int(pick.integers(-4, 4))
    q = 60 / s_["bpm"]
    tone = s_["tone"] or ("bell", "keys", "pluck")[pick.integers(3)]
    order = pick.permutation(4)
    rolls = [[0, 1, 2, 3, 2, 1, 2, 1], [0, 2, 1, 3, 1, 2, 1, 2], [0, 1, 2, 1, 3, 2, 1, 2], [0, 2, 3, 2, 1, 2, 3, 1]]
    roll = rolls[pick.integers(4)]
    # 두 마디짜리 가락 둘을 A A B A 로 — 되풀이가 있어야 음악처럼 들린다
    beats = np.array([0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5])
    tunes = []
    for _ in range(2):
        at, line = int(pick.integers(1, 5)), []
        for bar in range(2):
            for b in sorted(pick.permutation(beats)[: 3 if kind == "cozy" else 4]):
                at = int(np.clip(at + pick.integers(-2, 3), 0, len(SCALE) - 1))
                line.append((bar * 4 + float(b), SCALE[at]))
        tunes.append(line)
    memo: dict[tuple, np.ndarray] = {}

    def note(m: int, sec: float, how: str) -> np.ndarray:
        key = (m, sec, how)
        if key in memo:
            return memo[key]
        t, f = np.arange(int(sec * SR)) / SR, _hz(m + up)
        if how == "pluck":
            n = int(SR / f)
            x = noise.uniform(-1, 1, n)
            x = (x + np.roll(x, 1)) / 2
            x -= x.mean()
            x /= np.abs(x).max()
            rows = []
            for _ in range(len(t) // n + 3):
                rows.append(x)
                x = 0.4985 * (x + np.roll(x, 1))
            y = np.concatenate(rows)
            y = np.interp(
                np.arange(len(t)) * (n + 0.5) * f / SR, np.arange(len(y)), y
            )  # 높은 음이 어긋나지 않게 맞춘다
        elif how == "pad":
            y = sum(np.sin(2 * np.pi * f * k * t + k) / k**2 for k in (1, 2, 3)) * np.sin(np.pi * t / sec) ** 0.6 * 0.6
        elif how == "strings":
            v = 0.004 * np.sin(2 * np.pi * 5.2 * t) / 5.2 * f  # 살짝 떨리는 소리
            y = (
                sum(np.sin(2 * np.pi * k * (f * t + v)) / k for k in (1, 2, 3, 4))
                * np.minimum(1, t * 9)
                * np.exp(-t * 0.9)
                * 0.55
            )
        elif how == "keys":
            y = (np.sin(2 * np.pi * f * t + 0.8 * np.exp(-t * 3) * np.sin(4 * np.pi * f * t))) * np.exp(-t * 1.9)
        else:
            y = sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * (1.6 + k * 0.9)) for k, a in ((1, 1), (2, 0.35), (3, 0.12), (4, 0.05)))  # fmt: skip
        edge = int(0.012 * SR)
        y = y * np.minimum(1, t * 150)
        y[-edge:] *= np.linspace(1, 0, edge)
        memo[key] = y
        return y

    buf = np.zeros(int(seconds * SR))

    def add(x: np.ndarray, at: float, gain: float) -> None:
        a = int(at * SR)
        e = min(len(buf), a + len(x))
        if e > a:
            buf[a:e] += x[: e - a] * gain

    tt = np.arange(int(0.22 * SR)) / SR
    kick = np.sin(2 * np.pi * (50 * tt + 7 * (1 - np.exp(-tt * 35)))) * np.exp(-tt * 14)
    hat = np.diff(noise.uniform(-1, 1, 2600), prepend=0) * np.exp(-np.arange(2600) / 420)
    t, bar = 0.0, 0
    while t < seconds:
        c = song[bar % 4]
        add(note(c[0] - 12, round(3.6 * q, 2), "keys"), t, 0.3)
        if kind == "cozy":
            for m in c[:3]:
                add(note(m, round(4.4 * q, 2), "pad"), t, 0.07)
            for s, k in enumerate(roll):
                add(note(c[k], 2.0, tone), t + s * q / 2, 0.15)
        elif kind == "bright":
            for s in (0, 1, 1.5, 2.5, 3, 3.5):
                for j, k in enumerate(order[:3]):
                    add(note(c[k] + (12 if tone == "pluck" else 0), 0.9, tone), t + s * q + j * 0.012, 0.13)
        else:
            for s in (0, 0.75, 1.5, 2.5, 3.25):
                for m in c:
                    add(note(m, 0.4, tone), t + s * q, 0.12)
        if s_["drums"]:
            hit = 1.0 if kind == "upbeat" else 0.55
            for s in range(4) if kind == "upbeat" else (0, 2):
                add(kick, t + s * q, 0.6 * hit)
            for s in range(4):
                add(hat, t + (s + 0.5) * q, 0.13 * hit)
        if s_["tune"] and bar % 2 == 0:
            line = tunes[1 if bar % 8 == 4 else 0]  # A A B A
            for b, m in line:
                add(
                    note(
                        m, 1.6, "bell" if tone == "keys" else "keys" if tone == "bell" or tone == "pluck" else "strings"
                    ),
                    t + b * q,
                    0.2,
                )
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


def write_wav(kind: str, seconds: float, path: Path, song: dict | None = None) -> None:
    save_wav(compose(kind, seconds, song), path)
