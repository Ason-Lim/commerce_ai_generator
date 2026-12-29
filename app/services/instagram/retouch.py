"""말로 고치는 사진·영상 (2026-12-29) — '조금 더 밝게', '정사각형으로' → 고침 설정(edits) → 새 사진·새 영상.

사용자: '고객이 가지고 있는 사진과 영상도 AI에게 수정을 요청할 수 있게 해주세요'.

* 지금은 규칙으로 읽는다: 밝기·색·대비·선명하게·흑백·돌리기·뒤집기·비율. 사진 속 물건을 지우거나 새로 그리는 일은
  못 한다고 답하고, 사진 AI(drawing.py)가 있으면 그쪽으로 넘긴다. 외부 AI 로 보내지 않는다.
* 원본은 건드리지 않는다. 고친 것은 늘 새 파일이다.
* 색은 표(3D LUT) 하나로 바꾼다 — 사진과 영상, 미리보기와 결과의 색이 같다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

STEPS = ("bright", "contrast", "color", "warm")  # -3 ~ 3
SHAPES = {"1:1": (1, 1), "4:5": (4, 5), "3:4": (3, 4), "9:16": (9, 16), "16:9": (16, 9)}
BLANK = {**dict.fromkeys(STEPS, 0), "sharp": 0, "mono": False, "turn": 0, "flip": False, "shape": ""}
_LUT = 33


def clean(raw) -> dict:
    """저장하거나 그리기 전에 값의 범위를 맞춘다"""
    raw = raw if isinstance(raw, dict) else {}

    def num(k: str, low: int, high: int) -> int:
        v = raw.get(k)
        return min(high, max(low, int(v))) if isinstance(v, int | float) and v == v and abs(v) < 1e9 else 0

    return {
        **{k: num(k, -3, 3) for k in STEPS},
        "sharp": num("sharp", 0, 3),
        "mono": raw.get("mono") is True,
        "turn": raw.get("turn") if raw.get("turn") in (90, 180, 270) else 0,
        "flip": raw.get("flip") is True,
        "shape": raw.get("shape") if raw.get("shape") in SHAPES else "",
    }


def words(e: dict) -> str:
    """지금 고침을 사람이 읽는 말로"""
    out = [f"{up if e[k] > 0 else down} {abs(e[k])}단계" for k, up, down in (
        ("bright", "밝게", "어둡게"), ("contrast", "또렷하게", "부드럽게"), ("color", "색 진하게", "색 연하게"), ("warm", "따뜻하게", "차갑게")) if e[k]]  # fmt: skip
    if e["sharp"]:
        out.append(f"선명하게 {e['sharp']}단계")
    if e["mono"]:
        out.append("흑백")
    if e["turn"]:
        out.append({90: "오른쪽으로 돌림", 180: "거꾸로 돌림", 270: "왼쪽으로 돌림"}[e["turn"]])
    if e["flip"]:
        out.append("좌우 뒤집음")
    if e["shape"]:
        out.append(f"{e['shape']} 비율")
    return " · ".join(out) or "고친 것이 없어요"


# ── 말 읽기 ─────────────────────────────────────────────────────────────
_BIT, _VERY = r"조금|약간|살짝|좀", r"많이|훨씬|아주|확 |확실히|매우"
# (바꿀 값, 방향, 말, 알아들었다고 할 말)
_SAY = [
    ("bright", 1, r"밝(?!기)|환하|환한|화사|밝기(?:를|는|도)? ?(?:좀 ?|조금 ?|더 ?|많이 ?|살짝 ?)*(?:올|높|키)", "밝게"),
    ("bright", -1, r"어둡|어두|침침|칙칙|밝기(?:를|는|도)? ?(?:좀 ?|조금 ?|더 ?|많이 ?|살짝 ?)*(?:낮|내|줄)", "어둡게"),
    ("contrast", 1, r"또렷|대비를? ?(?:올|높|세|강)|쨍", "또렷하게"),
    ("contrast", -1, r"부드럽|부드러|은은|대비를? ?(?:낮|줄|내|약)", "부드럽게"),
    ("color", 1, r"색(?:감|깔|상)?(?:을|이|도)? ?(?:더 ?|좀 ?|조금 ?|많이 ?)?(?:진하|진한|선명|살|풍부)|생생|진한 색|너무 ?진|맛있|먹음직|싱싱", "색을 진하게"),
    ("color", -1, r"색(?:감|깔|상)?(?:을|이|도)? ?(?:더 ?|좀 ?|조금 ?|많이 ?)?(?:연하|옅|빼|줄)|차분한 색|연한 색", "색을 연하게"),
    ("warm", 1, r"따뜻|따듯|노란|노랗|노르스름|포근", "따뜻한 색으로"),
    ("warm", -1, r"차갑|차가|시원|푸른|파란|노란 ?(?:기|빛|끼)(?:를|은|가)? ?(?:빼|없|줄)", "시원한 색으로"),
]  # fmt: skip
_CANT = [
    (r"지워|없애|제거|빼 ?줘|빼고|가려", "사진 속 물건이나 글자를 지우는 일"),
    (r"배경", "배경을 바꾸는 일"),
    (r"넣어|추가|합성|그려|만들어|바꿔 ?치", "없는 것을 새로 그려 넣는 일"),
    (r"뽀샵|성형|날씬|얼굴|피부|눈을|몸매", "사람의 모습을 바꾸는 일"),
]
_NOT = r"\w{0,2}(?:지 ?(?:않|말|마)|지는 ?(?:않|말))"
_LESS = {"bright": "덜 밝게", "contrast": "덜 또렷하게", "color": "색을 덜 진하게", "warm": "덜 노랗게"}
_MORE = {"bright": "더 밝게", "contrast": "더 또렷하게", "color": "색을 더 진하게", "warm": "덜 차갑게"}


def ask(text, now=None) -> dict:
    """{글, 지금 고침} → {edits, reply, words, heard, ai}. ai: 사진 AI 가 있어야 할 수 있는 부탁이 들어 있나"""
    t = re.sub(r"\s+", " ", str(text or "")).strip().lower()[:300]
    e, done = clean(now), []
    if re.search(r"처음(?:으로|처럼)|원래(?:대로|처럼)|원본|되돌|초기화", t):
        return {"edits": dict(BLANK), "reply": "처음 모습으로 되돌렸어요.", "words": words(BLANK), "heard": True, "ai": False}  # fmt: skip
    size = 2 if re.search(_VERY, t) else 1

    if re.search(r"자동|알아서|예쁘게|보기 ?좋게|멋지게|(?:사진|영상)(?:을|를)? ?보정", t):
        for k in ("bright", "contrast", "color"):
            e[k] = max(e[k], 1)
        e["sharp"] = max(e["sharp"], 1)
        done.append("조금 밝고 또렷하게")
    mono = re.search(r"흑백", t) is not None
    if mono:
        e["mono"] = re.search(r"흑백(?:은|을)? ?(?:말고|빼|취소|싫|아니)", t) is None
        done.append("흑백으로" if e["mono"] else "다시 색이 있게")
    cold = re.search(r"노란 ?(?:기|빛|끼)(?:를|은|가)? ?(?:빼|없|줄)", t) is not None
    for k, way, rx, said in _SAY:
        if (mono and k == "color") or (k == "warm" and cold and way > 0):
            continue
        m = re.search(rx, t)
        if not m:
            continue
        # '너무 밝아' · '덜 밝게' · '밝지 않게' 는 반대로 해 달라는 말
        if re.search(r"(?:너무|덜) ?(?:많이 ?)?$", t[: m.start()]) or m.group(0).startswith("너무") or re.match(_NOT, t[m.end() :]) or (k == "bright" and way < 0 and re.search(r"어두워|침침|칙칙", t)):  # fmt: skip
            way = -way
            said = (_MORE if way > 0 else _LESS)[k]
        was, e[k] = e[k], min(3, max(-3, e[k] + way * size))
        done.append(said if e[k] != was else f"{said}는 더 할 수 없어 그대로")
    if re.search(r"선명|초점|흐릿|뿌옇", t) and not any(x.startswith("색을 진하게") for x in done):
        e["sharp"] = min(3, e["sharp"] + size)
        done.append("선명하게")
    if re.search(r"좌우|거울|뒤집", t):
        e["flip"] = not e["flip"]
        done.append("좌우를 뒤집어")
    if re.search(r"돌려|회전|눕|세워", t):
        by = 180 if re.search(r"180|거꾸로|반대로", t) else 270 if re.search(r"왼쪽|반시계", t) else 90
        e["turn"] = (e["turn"] + by) % 360
        done.append({90: "오른쪽으로 돌려", 180: "거꾸로 돌려", 270: "왼쪽으로 돌려"}[by])
    shape = next(
        (s for s, rx in (
            ("9:16", r"9 ?[:대] ?16|릴스|스토리"), ("16:9", r"16 ?[:대] ?9|가로로 ?(?:길|넓)|와이드"), ("4:5", r"4 ?[:대] ?5"),
            ("3:4", r"3 ?[:대] ?4|세로로"), ("1:1", r"정사각|1 ?[:대] ?1|네모")) if re.search(rx, t)), None)  # fmt: skip
    if shape:
        e["shape"] = shape
        done.append(f"{shape} 비율로 잘라")

    cant = [name for rx, name in _CANT if re.search(rx, t)]
    if shape or mono or any("색" in x for x in done):  # '잘라 넣어', '노란 기를 빼 줘' 는 할 수 있는 말
        cant = [c for c in cant if "배경" in c or "사람" in c]
    reply = ", ".join(dict.fromkeys(done)) + " 고쳤어요." if done else ""
    if cant:
        reply += f" {', '.join(dict.fromkeys(cant))}은 사진 AI가 있어야 해요."
    if not done and not cant:
        reply = "밝기, 색, 또렷함, 흑백, 돌리기, 비율을 말해 주시면 고쳐 드려요. 예: ‘조금 더 밝고 따뜻하게’, ‘정사각형으로’"
    return {"edits": e, "reply": reply.strip(), "words": words(e), "heard": bool(done), "ai": bool(cant)}


# ── 그리기 ──────────────────────────────────────────────────────────────
def _tone(x: np.ndarray, e: dict) -> np.ndarray:
    """(…, 3) 0~1 색 → 고친 색"""
    x = np.clip(x, 0, 1) ** (0.8 ** e["bright"])
    if e["contrast"]:  # 가운데를 두고 S 자로 — 흰 접시와 그늘이 뭉개지지 않게
        s = x * x * (3 - 2 * x)
        x = x + (s - x) * 0.45 * e["contrast"] if e["contrast"] > 0 else 0.5 + (x - 0.5) * (1 + 0.12 * e["contrast"])
    if e["warm"]:
        x = x * np.array([1 + 0.045 * e["warm"], 1 + 0.008 * e["warm"], 1 - 0.06 * e["warm"]])
    gray = (x @ np.array([0.2126, 0.7152, 0.0722]))[..., None]
    x = np.repeat(gray, 3, axis=-1) if e["mono"] else gray + (x - gray) * (1 + 0.2 * e["color"])
    return np.clip(x, 0, 1)


def _plain(e: dict) -> bool:
    return not e["mono"] and not any(e[k] for k in STEPS)


@lru_cache(maxsize=32)
def _table(key: tuple) -> np.ndarray:
    """색 표 — 빨강이 가장 빨리 바뀌는 순서(Pillow·cube 파일이 같다)"""
    v = np.linspace(0, 1, _LUT)
    b, g, r = np.meshgrid(v, v, v, indexing="ij")
    return _tone(np.stack([r, g, b], axis=-1).reshape(-1, 3), dict(key))


def _lut(e: dict) -> np.ndarray:
    return _table(tuple((k, e[k]) for k in (*STEPS, "mono")))


def _box(w: int, h: int, shape: str) -> tuple[int, int, int, int]:
    """가운데를 남기는 자리(짝수 크기)"""
    a, b = SHAPES[shape]
    cw, ch = (w, w * b // a) if w * b <= h * a else (h * a // b, h)
    cw, ch = cw // 2 * 2, ch // 2 * 2
    return (w - cw) // 2, (h - ch) // 2, cw, ch


def photo(im: Image.Image, e: dict) -> Image.Image:
    e, im = clean(e), im.convert("RGB")
    if e["turn"]:
        im = im.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[e["turn"]])  # fmt: skip
    if e["flip"]:
        im = ImageOps.mirror(im)
    if e["shape"]:
        x, y, w, h = _box(*im.size, e["shape"])
        im = im.crop((x, y, x + w, y + h))
    if not _plain(e):
        im = im.filter(ImageFilter.Color3DLUT(_LUT, _lut(e).ravel().tolist()))
    if e["sharp"]:
        im = im.filter(ImageFilter.UnsharpMask(radius=max(1.2, min(im.size) / 700), percent=45 * e["sharp"], threshold=2))  # fmt: skip
    return im


def video_filter(e: dict, w: int, h: int, folder: Path) -> str:
    """같은 고침을 ffmpeg 말로. 색 표는 folder 에 두고 이름만 적는다(ffmpeg 를 그 폴더에서 돌린다)."""
    e, out = clean(e), []
    if e["turn"]:
        out += {90: ["transpose=1"], 180: ["hflip", "vflip"], 270: ["transpose=2"]}[e["turn"]]
        if e["turn"] != 180:
            w, h = h, w
    if e["flip"]:
        out.append("hflip")
    if e["shape"]:
        x, y, cw, ch = _box(w, h, e["shape"])
        out.append(f"crop={cw}:{ch}:{x}:{y}")
    if not _plain(e):
        rows = "\n".join(f"{r:.5f} {g:.5f} {b:.5f}" for r, g, b in _lut(e))
        (folder / "tone.cube").write_text(f"LUT_3D_SIZE {_LUT}\n{rows}\n", encoding="ascii")
        out.append("format=gbrp,lut3d=tone.cube")
    if e["sharp"]:
        out.append(f"unsharp=5:5:{0.35 * e['sharp']:.2f}:5:5:0")
    return ",".join(out)
