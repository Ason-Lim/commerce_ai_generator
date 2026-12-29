"""인스타그램 그림 만들기 (2026-12-29) — 게시물(1080x1440) · 프로필 사진 · 하이라이트 표지.

AI 없이 Pillow 로만 그린다. 글과 사진이 밖으로 나가지 않는다. 글꼴은 Pretendard(OFL) — assets/fonts/LICENSE.txt.
"""

from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ASSETS = Path(__file__).resolve().parent / "assets"
W, H = 1080, 1440  # 인스타그램 메인 화면 칸은 3:4
PAD = 84
COLORS = {  # 이름: (바탕, 글자, 보이는 이름)
    "green": ("#1f6f43", "#ffffff", "초록"),
    "teal": ("#0f766e", "#ffffff", "청록"),
    "coral": ("#e2562f", "#ffffff", "주황"),
    "amber": ("#b8791a", "#ffffff", "황토"),
    "plum": ("#8c3f5d", "#ffffff", "자주"),
    "navy": ("#23405f", "#ffffff", "남색"),
    "ink": ("#17181c", "#ffffff", "먹색"),
    "cream": ("#efe9da", "#17181c", "크림"),
}
ICONS = {
    "trend": "지금 뜨는", "season": "제철", "recipe": "레시피", "party": "홈파티", "guide": "이용법",
    "shop": "가게", "delivery": "배송", "review": "후기", "event": "이벤트",
}  # fmt: skip
# 글꼴에 없는 그림 문자 — 네모로 찍히지 않게 그림에서만 뺀다(게시물 문구에는 그대로 둔다)
EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d\u20e3]+")


def plain(text: str) -> str:
    return re.sub(r"[ \t]+", " ", EMOJI.sub("", text or "")).strip()


@lru_cache(maxsize=64)
def font(size: int, heavy: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(ASSETS / "fonts" / f"Pretendard-{'ExtraBold' if heavy else 'SemiBold'}.otf"), size)


def wrap(text: str, size: int, width: int, *, heavy: bool = True, max_lines: int = 5, floor: int = 40):
    """띄어쓰기에서만 줄을 바꾼다. 길면 글자를 줄이고, 그래도 넘치면 글자 단위로 끊는다. → (줄들, 글꼴)"""
    text = plain(text)
    while True:
        f, lines = font(size, heavy), []
        for part in text.splitlines():
            cur = ""
            for word in part.split():
                trial = f"{cur} {word}".strip()
                if cur and f.getlength(trial) > width:
                    lines.append(cur)
                    cur = word
                else:
                    cur = trial
            if cur:
                lines.append(cur)
        fits = len(lines) <= max_lines and all(f.getlength(x) <= width for x in lines)
        if fits:
            return lines, f
        if size <= floor:
            break
        size = max(floor, int(size * 0.92))
    cut = []
    for x in lines:
        while x and f.getlength(x) > width:
            n = next(i for i in range(len(x), 0, -1) if i == 1 or f.getlength(x[:i]) <= width)
            cut.append(x[:n])
            x = x[n:]
        if x:
            cut.append(x)
    return cut[:max_lines], f


def _lines(d: ImageDraw.ImageDraw, lines, f, x: int, bottom: int, fill, lead: float = 1.2) -> int:
    """아래 끝을 맞춰 쓴다. → 글 덩어리의 위 끝"""
    step = int(f.size * lead)
    top = bottom - step * len(lines)
    for i, t in enumerate(lines):
        d.text((x, top + step * i + step // 2), t, font=f, fill=fill, anchor="lm")
    return top


def cover(im: Image.Image, size: tuple[int, int], zoom: float = 1.0, cx: float = 0.5, cy: float = 0.5) -> Image.Image:
    """사진을 칸에 꽉 채운다. cx·cy(0~1)는 보여 줄 가운데."""
    w, h = im.size
    r = size[0] / size[1]
    cw = min(w, h * r) / max(zoom, 1.0)
    ch = cw / r
    x, y = min(max(w * cx - cw / 2, 0), w - cw), min(max(h * cy - ch / 2, 0), h - ch)
    return im.resize(size, Image.Resampling.BICUBIC, box=(x, y, x + cw, y + ch))


@lru_cache(maxsize=4)
def shade(size: tuple[int, int], start: float = 0.45, strength: int = 185) -> Image.Image:
    """아래쪽을 어둡게 — 흰 글자가 읽히게."""
    w, h = size
    g = Image.new("L", (1, h), 0)
    s = int(h * start)
    for y in range(s, h):
        g.putpixel((0, y), int(strength * (y - s) / max(1, h - s)))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.putalpha(g.resize(size))
    return out


def mark(size: int, color: str = "#ffffff", dot: str = "#1f6f43") -> Image.Image:
    """trendguide 꺾은선 표시 (docs/brand/trendguide_logo.svg 와 같은 좌표)."""
    k = size * 4 / 32
    im = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = 2.6 * k

    def path(pts):
        p = [(x * k, y * k) for x, y in pts]
        d.line(p, fill=color, width=int(w), joint="curve")
        for x, y in p:
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    path([(7, 21.5), (13, 15.5), (17, 18.5), (24.5, 10.5)])
    path([(19.8, 10.2), (24.8, 10.2), (24.8, 15.2)])
    for r, c in ((2.7, color), (1.5, dot)):
        d.ellipse(((13 - r) * k, (15.5 - r) * k, (13 + r) * k, (15.5 + r) * k), fill=c)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def _caption(im: Image.Image, small: str, big: str, *, bottom: int, pad: int = PAD, size: int = 122) -> Image.Image:
    im = Image.alpha_composite(im.convert("RGBA"), shade(im.size)) if plain(small) or plain(big) else im.convert("RGBA")
    d = ImageDraw.Draw(im)
    lines, f = wrap(big, size, im.width - pad * 2, max_lines=4)
    top = _lines(d, lines, f, pad, bottom, "#ffffff") if lines else bottom
    s, sf = wrap(small, 58, im.width - pad * 2, heavy=False, max_lines=2)
    if s:
        _lines(d, s, sf, pad, top - 14, "#ffffff")
    return im


def as_is(im: Image.Image) -> Image.Image:
    """가진 사진 그대로 — 인스타그램이 받는 비율(3:4 ~ 1.91:1)을 벗어난 만큼만 가운데를 남기고 자른다."""
    w, h = im.size
    if w * 4 < h * 3:
        im = im.crop((0, (h - w * 4 // 3) // 2, w, (h - w * 4 // 3) // 2 + w * 4 // 3))
    elif w > h * 1.91:
        n = int(h * 1.91)
        im = im.crop(((w - n) // 2, 0, (w - n) // 2 + n, h))
    return im.resize((W, round(im.height * W / im.width)), Image.Resampling.LANCZOS)


def post(spec: dict, photo: Image.Image | None = None, *, footer: str = "", brand: bool = False) -> Image.Image:
    kind = spec.get("kind")
    if kind == "raw":
        if photo is None:
            raise ValueError("사진을 골라 주세요")
        return as_is(photo.convert("RGB"))
    if kind == "photo":
        if photo is None:
            raise ValueError("사진을 골라 주세요")
        im = cover(photo.convert("RGB"), (W, H), cx=spec.get("cx", 0.5), cy=spec.get("cy", 0.5))
        return _caption(im, spec.get("small", ""), spec.get("big", ""), bottom=H - 100).convert("RGB")
    bg, fg, _ = COLORS[spec.get("color") or "green"]
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)
    foot, ff = wrap(footer, 42, W - PAD * 2, heavy=False, max_lines=1)
    if kind == "chat":
        lines, f = wrap(spec.get("big", ""), 104, W - PAD * 2, max_lines=2)
        y = _lines(d, lines, f, PAD, 100 + int(f.size * 1.2) * len(lines), fg) + int(f.size * 1.2) * len(lines) + 80
        dark = fg == "#ffffff"
        for i, t in enumerate([x for x in spec.get("lines") or [] if plain(x)][:4]):
            me = i % 2 == 0
            ls, bf = wrap(t, 56, 760, heavy=False, max_lines=3)
            step = int(bf.size * 1.35)
            bw, bh = int(max(bf.getlength(x) for x in ls)) + 100, step * len(ls) + 70
            x = W - PAD - bw if me else PAD
            fill, ink = (
                (("#ffffff", "#17181c") if dark else ("#1f6f43", "#ffffff"))
                if me
                else (("#00000040", "#ffffff") if dark else ("#ffffff", "#17181c"))
            )
            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.rounded_rectangle((x, y, x + bw, y + bh), 54, fill=fill)
            im = Image.alpha_composite(im.convert("RGBA"), lay).convert("RGB")
            d = ImageDraw.Draw(im)
            for j, s in enumerate(ls):
                d.text((x + 50, y + 35 + step * j + step // 2), s, font=bf, fill=ink, anchor="lm")
            y += bh + 32
    else:
        bottom = H - 110 - (80 if foot else 0)
        s, sf = wrap(spec.get("small", ""), 54, W - PAD * 2, heavy=False, max_lines=2)
        if s:
            bottom = _lines(d, s, sf, PAD, bottom, fg) - 24
        lines, f = wrap(spec.get("big", ""), 168, W - PAD * 2, max_lines=4)
        _lines(d, lines, f, PAD, bottom, fg, 1.14)
        if brand:
            m = mark(190, fg, bg)
            im.paste(m, (PAD - 34, 80), m)
    if foot:
        d.text((PAD, H - 100), foot[0], font=ff, fill=fg, anchor="lm")
    return im


def avatar(spec: dict, photo: Image.Image | None = None) -> Image.Image:
    """프로필 사진 1080x1080 — 동그랗게 잘려 보이므로 가운데에 둔다. style: mark(trendguide) · letter · photo"""
    n = 1080
    if spec.get("style") == "photo" and photo is not None:
        return cover(photo.convert("RGB"), (n, n))
    bg, fg, _ = COLORS[spec.get("color") or "green"]
    im = Image.new("RGB", (n, n), bg)
    if spec.get("style") == "mark":
        m = mark(860, fg, bg)
        im.paste(m, (110, 110), m)
        return im
    t = plain(spec.get("letter", ""))[:4] or "가게"
    f = font({1: 560, 2: 370, 3: 260, 4: 200}[len(t)])
    ImageDraw.Draw(im).text((n / 2, n / 2), t, font=f, fill=fg, anchor="mm")
    return im


def highlight(icon: str, color: str) -> Image.Image:
    bg, fg, _ = COLORS[color]
    im = Image.new("RGB", (1080, 1920), bg)
    a = Image.open(ASSETS / "icons" / f"{icon}.png").getchannel("A")
    im.paste(Image.new("RGB", a.size, fg), ((1080 - a.width) // 2, (1920 - a.height) // 2), a)
    return im


def reel_text(size: tuple[int, int], text: str) -> Image.Image:
    """릴스 자막 층 — 인스타그램 단추(오른쪽·아래)에 가리지 않는 높이에."""
    w, h = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    if not plain(text):
        return im
    im = shade(size, 0.4, 170).copy()
    lines, f = wrap(text, 96, w - 240, max_lines=4)
    step = int(f.size * 1.28)
    y = int(h * 0.68) - step * len(lines) // 2
    d = ImageDraw.Draw(im)
    for i, t in enumerate(lines):
        d.text((w / 2, y + step * i + step // 2), t, font=f, fill="#ffffff", anchor="mm")
    return im


def jpeg(im: Image.Image, quality: int = 90) -> bytes:
    b = io.BytesIO()
    im.convert("RGB").save(b, "JPEG", quality=quality, optimize=True)
    return b.getvalue()


def load_photo(raw: bytes, *, longest: int = 2160) -> Image.Image:
    """올린 사진 읽기 — 휴대폰 사진의 방향을 바로 세우고 위치 정보(EXIF)는 버린다."""
    try:
        im = Image.open(io.BytesIO(raw))
        if im.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError
        if im.width * im.height > 60_000_000:
            raise ValueError("사진이 너무 커요. 6천만 화소 이하로 올려 주세요")
        if min(im.size) < 400:
            raise ValueError("사진이 너무 작아요. 짧은 쪽이 400픽셀 이상이어야 해요")
        im = ImageOps.exif_transpose(im).convert("RGB")
    except ValueError as e:
        raise ValueError(str(e) or "JPG·PNG·WEBP 사진만 올릴 수 있어요") from None
    except Exception:  # noqa: BLE001 — 깨진 파일은 종류가 많다
        raise ValueError("JPG·PNG·WEBP 사진만 올릴 수 있어요") from None
    im.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    return im
