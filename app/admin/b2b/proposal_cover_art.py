"""Claude 표지 12종 (2026-11-28 3차 — 사용자: 'GPT 와 너무 같다, 12개 유형에 맞는 새 아이디어').

유형마다 상징 사물 하나가 표지의 틀이 된다 (글자가 그 사물 안·위에 놓인다). 구성이 12개 모두 다르다:
  설=색동 띠·매듭 / 추석=보름달 안 제목 / 임직원=선물 꼬리표 / 창립=연혁 타임라인 / 퇴직=감사 편지 / 생일=가랜드 깃발
  신규 입사=사원증 카드 / 홍보=스티커 라벨 / 장기근속=성장 막대·메달 / 포상=금테 상장 / 고객 감사=겹친 두 원 / 상생=마을 지도 카드
사진 대신 코드로 그린 일러스트(외부 소재 없음). 1280×720 좌표로 2배로 그린 뒤 줄여 가장자리를 부드럽게.
그림 파일: data/admin/proposal_assets/_occasion_claude/<id>_v3.jpg (처음 한 번 그려 둔다).

SPEC: 글자 자리·색 (GPT 표지와 같은 형식이라 proposal_deck._gpt_cover · proposal_export.gpt_cover 가 같이 그린다)
      toc=(x, y, w, 아래 끝): 목차 장의 장 목록 자리 (사물 안).
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H, S = 1280, 720, 2

SPEC = {
    "seollal": dict(x=220, y=150, w=700, align="left", color="#8E2A23", size=42.0, meta=590, dark_logo_bg=False, toc=(220, 110, 700, 664)),
    "chuseok": dict(x=390, y=150, w=500, align="center", color="#3A2F4A", size=38.0, meta=575, dark_logo_bg=True, toc=(390, 120, 500, 600)),
    "general": dict(x=300, y=190, w=680, align="left", color="#22353F", size=40.0, meta=520, dark_logo_bg=False, toc=(300, 170, 700, 580)),
    "anniversary": dict(x=96, y=120, w=900, align="left", color="#F2E2B6", size=44.0, meta=630, dark_logo_bg=True, toc=(96, 90, 1000, 560)),
    "retirement": dict(x=350, y=140, w=580, align="center", color="#5A4240", size=36.0, meta=470, dark_logo_bg=False, toc=(350, 115, 580, 525)),
    "birthday": dict(x=240, y=300, w=800, align="center", color="#5B3B7A", size=42.0, meta=610, dark_logo_bg=False, toc=(240, 288, 800, 690)),
    "newcomer": dict(x=330, y=250, w=620, align="center", color="#1F3A5F", size=36.0, meta=560, dark_logo_bg=False, toc=(320, 240, 640, 640)),
    "promo": dict(x=260, y=150, w=760, align="left", color="#0F4F4E", size=40.0, meta=555, dark_logo_bg=True, toc=(260, 135, 760, 625)),
    "longservice": dict(x=96, y=110, w=900, align="left", color="#4E3E2C", size=42.0, meta=420, dark_logo_bg=False, toc=(96, 70, 1100, 470)),
    "award": dict(x=260, y=170, w=760, align="center", color="#2D3A2E", size=38.0, meta=545, dark_logo_bg=True, toc=(240, 145, 780, 560)),
    "client": dict(x=240, y=190, w=800, align="center", color="#FFF3E8", size=40.0, meta=560, dark_logo_bg=True, toc=(230, 140, 820, 640)),
    "sustainable": dict(x=300, y=160, w=680, align="left", color="#2F4A35", size=38.0, meta=520, dark_logo_bg=False, toc=(290, 140, 700, 585)),
}
VERSION = "v3"


# 2026-11-28 4차: Magnific 으로 만든 고급 일러스트 (사용자: '좀 더 세련되게'). 아이디어는 위 12종 그대로.
# 그림: data/admin/proposal_assets/_occasion_claude/<id>_mg1.jpg (git 제외) — 있으면 이것, 없으면 코드로 그린 그림(SPEC).
# logo="br": 로고를 오른쪽 아래로 · (오른쪽 끝 x, 위 y): 그 자리에 (오른쪽 위에 사물이 있을 때). toc_panel=(x0, y0, x1, y1, 색, 불투명도): 목차 장의 반투명 카드.
SPEC_ART = {
    "seollal": dict(x=120, y=130, w=860, align="left", color="#8E2A23", size=44.0, meta=560, dark_logo_bg=False, logo=(1210, 668),
                    toc=(120, 100, 880, 664)),
    "chuseok": dict(x=420, y=95, w=440, align="center", color="#3A2F4A", size=34.0, meta=420, dark_logo_bg=True,
                    toc=(350, 95, 580, 575), toc_panel=(320, 70, 960, 600, "#F3EAD2", 0.93)),
    "general": dict(x=440, y=212, w=500, align="left", color="#3A3226", size=30.0, meta=520, dark_logo_bg=False, logo="br",
                    toc=(300, 110, 700, 620), toc_panel=(270, 80, 1010, 650, "#F6F1E6", 0.94)),
    "anniversary": dict(x=96, y=110, w=900, align="left", color="#F2E2B6", size=44.0, meta=530, dark_logo_bg=True,
                        toc=(96, 90, 1000, 470)),
    "retirement": dict(x=340, y=70, w=460, align="center", color="#5A4240", size=32.0, meta=380, dark_logo_bg=False,
                       toc=(316, 80, 556, 462)),
    # 2026-11-29 5차 (사용자: '생일 완전히 새롭게') — 라벤더 식탁 위 선물·케이크·초 (오른쪽 아래), 왼쪽 위가 제목 자리
    "birthday": dict(x=110, y=120, w=760, align="left", color="#4B2E63", size=42.0, meta=440, dark_logo_bg=False, logo=(990, 50),
                     toc=(110, 70, 820, 500)),
    "newcomer": dict(x=370, y=316, w=560, align="center", color="#1F3A5F", size=28.0, meta=600, dark_logo_bg=False,
                     toc=(330, 90, 620, 600), toc_panel=(300, 60, 980, 640, "#FFFFFF", 0.94)),
    # 2026-11-29 5차 (사용자: '홍보용 기념품 완전히 새롭게') — 민트 바탕, 오른쪽 청록 단상에 무지 판촉물(에코백·텀블러·모자·노트·우산)
    "promo": dict(x=96, y=150, w=440, align="left", color="#0E4A45", size=36.0, meta=470, dark_logo_bg=False, logo=(520, 50),
                  toc=(96, 70, 600, 650), toc_panel=(60, 40, 720, 680, "#E4F4EE", 0.93)),
    "longservice": dict(x=96, y=100, w=760, align="left", color="#4E3E2C", size=42.0, meta=410, dark_logo_bg=False,
                        toc=(96, 70, 820, 560), toc_panel=(60, 40, 950, 600, "#F7EEDD", 0.92)),
    "award": dict(x=320, y=110, w=640, align="center", color="#2D3A2E", size=38.0, meta=412, dark_logo_bg=True,
                  toc=(300, 80, 660, 490)),
    "client": dict(x=240, y=200, w=800, align="center", color="#FFF3E8", size=40.0, meta=520, dark_logo_bg=True,
                   toc=(230, 110, 820, 640)),
    "sustainable": dict(x=432, y=150, w=414, align="left", color="#2F4A35", size=28.0, meta=468, dark_logo_bg=False,
                        toc=(300, 90, 680, 640), toc_panel=(270, 60, 1010, 670, "#F7F2E4", 0.95)),
}
ART_NAME = "{oid}_mg1.jpg"


def resolve(oid: str) -> tuple[Path, dict] | None:
    """표지 그림과 글자 자리 — Magnific 그림이 있으면 그것(SPEC_ART), 없으면 코드로 그린 그림(SPEC)."""
    if oid not in SPEC:
        return None
    try:
        from app.admin.shared.config import data_dir

        a = data_dir() / "proposal_assets" / "_occasion_claude" / ART_NAME.format(oid=oid)
        if oid in SPEC_ART and a.exists():
            return a, dict(SPEC_ART[oid])
    except Exception:  # noqa: BLE001
        pass
    p = path(oid)
    return (p, dict(SPEC[oid])) if p else None


def path(oid: str) -> Path | None:
    """그림 파일 — 없으면 그린다. 실패하면 None."""
    if oid not in SPEC:
        return None
    try:
        from app.admin.shared.config import data_dir

        d = data_dir() / "proposal_assets" / "_occasion_claude"
        d.mkdir(parents=True, exist_ok=True)
        p = d / f"{oid}_{VERSION}.jpg"
        if not p.exists():
            draw(oid).save(p, "JPEG", quality=90, optimize=True)
        return p
    except Exception:  # noqa: BLE001 — 표지 그림은 꾸밈
        return None


# ── 그리기 도구 ────────────────────────────────────────────────
def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _mix(a: str, b: str, t: float) -> tuple[int, int, int]:
    ra, rb = _rgb(a), _rgb(b)
    return tuple(int(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def _blur(lay: Image.Image, r: float) -> Image.Image:
    """투명 바탕 흐리기 — 색을 알파로 곱해서 흐려야 가장자리가 회색으로 번지지 않는다."""
    import numpy as np

    a = np.asarray(lay, dtype=np.float32) / 255.0
    pm = a.copy()
    pm[..., :3] *= pm[..., 3:4]
    chans = [Image.fromarray((pm[..., i] * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(r)) for i in range(4)]
    b = np.stack([np.asarray(c, dtype=np.float32) / 255.0 for c in chans], axis=-1)
    al = np.clip(b[..., 3:4], 1e-4, 1)
    b[..., :3] = np.clip(b[..., :3] / al, 0, 1)
    return Image.fromarray((b * 255).astype("uint8"), "RGBA")


class C:
    """1280×720 좌표로 그리는 캔버스 (실제로는 S배)."""

    def __init__(self, top: str, bottom: str, angle: str = "v"):
        self.im = Image.new("RGB", (W * S, H * S))
        g = ImageDraw.Draw(self.im)
        n = H * S if angle == "v" else W * S
        for i in range(n):
            c = _mix(top, bottom, i / (n - 1))
            if angle == "v":
                g.line([(0, i), (W * S, i)], fill=c)
            else:
                g.line([(i, 0), (i, H * S)], fill=c)

    # 레이어에 그린 뒤 (흐리게) 합친다
    def layer(self, fn, blur: float = 0, alpha: float = 1.0):
        lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        fn(ImageDraw.Draw(lay), S)
        if blur:
            lay = _blur(lay, blur * S)
        if alpha < 1:
            a = lay.getchannel("A").point(lambda v: int(v * alpha))
            lay.putalpha(a)
        base = self.im.convert("RGBA")
        base.alpha_composite(lay)
        self.im = base.convert("RGB")

    def glow(self, cx, cy, r, color, strength=0.55):
        self.layer(lambda g, k: g.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=(*_rgb(color), int(255 * strength))),
                   blur=r * 0.45)

    def shadow(self, pts_or_box, blur=18, alpha=0.28, kind="ellipse", dy=0):
        def fn(g, k):
            if kind == "ellipse":
                x0, y0, x1, y1 = pts_or_box
                g.ellipse([x0 * k, (y0 + dy) * k, x1 * k, (y1 + dy) * k], fill=(0, 0, 0, int(255 * alpha)))
            else:
                g.polygon([(x * k, (y + dy) * k) for x, y in pts_or_box], fill=(0, 0, 0, int(255 * alpha)))
        self.layer(fn, blur=blur)

    def grain(self, amount=6, seed=7):
        rnd = random.Random(seed)
        noise = Image.effect_noise((W, H), 40).resize(self.im.size)
        noise = noise.point(lambda v: 128 + (v - 128) * amount // 40)
        self.im = Image.blend(self.im, Image.merge("RGB", (noise, noise, noise)), 0.04 + rnd.random() * 0.0)

    def done(self) -> Image.Image:
        return self.im.resize((W, H), Image.LANCZOS)


def P(k, pts):
    return [(x * k, y * k) for x, y in pts]


def bez(p0, p1, p2, p3, n=60):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def ribbon(g, k, top, width, color, hi=None):
    """곡선 띠 — 위쪽 선(top 점들)에서 width 만큼 아래로 (끝은 가늘게)."""
    n = len(top)
    bot = [(x, y + width * (0.35 + 0.65 * math.sin(math.pi * i / (n - 1)))) for i, (x, y) in enumerate(top)]
    g.polygon(P(k, top + bot[::-1]), fill=color)
    if hi:
        mid = [(x, y + width * 0.18 * math.sin(math.pi * i / (n - 1))) for i, (x, y) in enumerate(top)]
        g.line(P(k, mid), fill=hi, width=int(3 * k))


def box_gift(c: C, x, y, w, h, body, lid, rib, bow=True, depth=0.0):
    """선물 상자 (앞면·뚜껑·리본·나비 매듭)."""
    c.shadow((x - 10, y + h - 18, x + w + 30, y + h + 22), blur=16, alpha=0.30)

    def fn(g, k):
        g.rounded_rectangle([x * k, (y + 0.22 * h) * k, (x + w) * k, (y + h) * k], radius=6 * k, fill=body)
        g.rounded_rectangle([(x - 0.04 * w) * k, y * k, (x + 1.04 * w) * k, (y + 0.26 * h) * k], radius=6 * k, fill=lid)
        g.rectangle([(x + 0.45 * w) * k, y * k, (x + 0.55 * w) * k, (y + h) * k], fill=rib)
        g.rectangle([x * k, (y + 0.55 * h) * k, (x + w) * k, (y + 0.62 * h) * k], fill=rib) if depth else None
        if bow:
            cx, cy = x + 0.5 * w, y
            for sgn in (-1, 1):
                g.polygon(P(k, [(cx, cy), (cx + sgn * 0.30 * w, cy - 0.20 * h), (cx + sgn * 0.34 * w, cy + 0.02 * h)]), fill=rib)
                g.polygon(P(k, [(cx, cy + 2), (cx + sgn * 0.12 * w, cy + 0.26 * h), (cx + sgn * 0.20 * w, cy + 0.22 * h)]), fill=rib)
            g.ellipse([(cx - 0.05 * w) * k, (cy - 0.05 * w) * k, (cx + 0.05 * w) * k, (cy + 0.05 * w) * k], fill=rib)
        # 앞면 빛
        g.rectangle([x * k, (y + 0.26 * h) * k, (x + 0.12 * w) * k, (y + h) * k], fill=(255, 255, 255, 28))
    c.layer(fn)


def bojagi(c: C, cx, base, w, h, cloth, knot, dark):
    """보자기로 싼 선물 — 둥근 몸통 + 위 매듭 + 양쪽 귀."""
    c.shadow((cx - w * 0.6, base - 16, cx + w * 0.6, base + 22), blur=18, alpha=0.32)

    def fn(g, k):
        g.rounded_rectangle([(cx - w / 2) * k, (base - h) * k, (cx + w / 2) * k, base * k], radius=w * 0.14 * k, fill=cloth)
        for i in range(5):                                   # 주름
            xx = cx - w * 0.36 + i * w * 0.18
            g.line(P(k, [(xx, base - h * 0.78), (xx + w * 0.05, base - h * 0.15)]), fill=dark, width=int(2 * k))
        g.polygon(P(k, [(cx - w * 0.06, base - h * 0.98), (cx - w * 0.42, base - h * 1.32), (cx - w * 0.30, base - h * 0.92)]), fill=knot)
        g.polygon(P(k, [(cx + w * 0.06, base - h * 0.98), (cx + w * 0.44, base - h * 1.28), (cx + w * 0.28, base - h * 0.90)]), fill=knot)
        g.ellipse([(cx - w * 0.10) * k, (base - h * 1.12) * k, (cx + w * 0.10) * k, (base - h * 0.90) * k], fill=knot)
        g.rectangle([(cx - w / 2) * k, (base - h * 0.9) * k, (cx - w / 2 + w * 0.08) * k, base * k], fill=(255, 255, 255, 26))
    c.layer(fn)


def blossom_branch(c: C, pts, petal, center, wood="#5B3A29", n=8, seed=3):
    rnd = random.Random(seed)

    def fn(g, k):
        g.line(P(k, pts), fill=wood, width=int(6 * k), joint="curve")
        for (x0, y0), (x1, y1) in zip(pts[1::2], pts[2::2]):
            g.line(P(k, [(x0, y0), (x0 + (x1 - x0) * 0.5 + rnd.uniform(-30, 30), y0 + 40 + rnd.uniform(0, 30))]), fill=wood, width=int(3 * k))
        for i in range(n):
            j = rnd.randrange(1, len(pts))
            x, y = pts[j]
            x += rnd.uniform(-34, 34)
            y += rnd.uniform(-18, 30)
            r = rnd.uniform(9, 15)
            for a in range(5):
                ang = -math.pi / 2 + a * 2 * math.pi / 5
                g.ellipse([(x + r * 0.9 * math.cos(ang) - r * 0.62) * k, (y + r * 0.9 * math.sin(ang) - r * 0.62) * k,
                           (x + r * 0.9 * math.cos(ang) + r * 0.62) * k, (y + r * 0.9 * math.sin(ang) + r * 0.62) * k], fill=petal)
            g.ellipse([(x - r * 0.3) * k, (y - r * 0.3) * k, (x + r * 0.3) * k, (y + r * 0.3) * k], fill=center)
    c.layer(fn)


def leaves(c: C, x, y, ang0, n, length, color, seed=5):
    rnd = random.Random(seed)

    def fn(g, k):
        for i in range(n):
            a = math.radians(ang0 + i * (60 / max(1, n - 1)) - 30 + rnd.uniform(-6, 6))
            L = length * rnd.uniform(0.7, 1.0)
            ex, ey = x + L * math.cos(a), y + L * math.sin(a)
            nx, ny = -math.sin(a) * L * 0.18, math.cos(a) * L * 0.18
            mx, my = x + (ex - x) * 0.5, y + (ey - y) * 0.5
            g.polygon(P(k, [(x, y), (mx + nx, my + ny), (ex, ey), (mx - nx, my - ny)]), fill=color)
    c.layer(fn)


def mountains(c: C, base, amp, color, seed, blur=0, alpha=1.0, freq=1.0):
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6.28) for _ in range(3)]

    def fn(g, k):
        pts = [(0, H)]
        for x in range(0, W + 1, 8):
            y = base - amp * (0.55 * math.sin(x / 210 * freq + ph[0]) + 0.3 * math.sin(x / 95 * freq + ph[1]) + 0.15 * math.sin(x / 41 + ph[2]))
            pts.append((x, y))
        pts.append((W, H))
        g.polygon(P(k, pts), fill=color)
    c.layer(fn, blur=blur, alpha=alpha)


def confetti(c: C, box, colors, n=26, seed=11):
    rnd = random.Random(seed)

    def fn(g, k):
        x0, y0, x1, y1 = box
        for _ in range(n):
            x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
            r = rnd.uniform(3, 7)
            col = rnd.choice(colors)
            if rnd.random() < 0.5:
                g.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=col)
            else:
                a = rnd.uniform(0, 3.14)
                g.polygon(P(k, [(x + r * 1.6 * math.cos(a + t), y + r * 0.7 * math.sin(a + t)) for t in (0, 1.6, 3.14, 4.7)]), fill=col)
    c.layer(fn)


def sparkles(c: C, box, color, n=30, seed=2):
    rnd = random.Random(seed)

    def fn(g, k):
        x0, y0, x1, y1 = box
        for _ in range(n):
            x, y, r = rnd.uniform(x0, x1), rnd.uniform(y0, y1), rnd.uniform(1.2, 3.2)
            g.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=(*_rgb(color), rnd.randint(120, 230)))
    c.layer(fn, blur=0.6)


# ── 장면 12종 ─────────────────────────────────────────────────
def draw(oid: str) -> Image.Image:
    return globals()["_" + oid]()


def _poly(c: C, pts, fill, outline=None, width=0, blur=0, alpha=1.0):
    c.layer(lambda g, k: g.polygon(P(k, pts), fill=fill, outline=outline, width=int(width * k)), blur=blur, alpha=alpha)


def _rrect(c: C, box, r, fill, outline=None, width=0):
    c.layer(lambda g, k: g.rounded_rectangle([v * k for v in box], radius=r * k, fill=fill, outline=outline, width=int(width * k)))


def _card_shadow(c: C, box, r=24, blur=22, alpha=0.22, dy=14):
    x0, y0, x1, y1 = box
    c.layer(lambda g, k: g.rounded_rectangle([x0 * k, (y0 + dy) * k, x1 * k, (y1 + dy) * k], radius=r * k, fill=(0, 0, 0, int(255 * alpha))), blur=blur)


def _seollal():          # 색동 띠 (왼쪽 세로) + 붉은 매듭 술 장식 + 복주머니
    c = C("#FBF6EE", "#F4E9D8")
    cols = ["#D94F45", "#F2C14E", "#3E8E5E", "#3B6FB6", "#E58FB0", "#FFFFFF", "#7B4FA0"]
    c.layer(lambda g, k: [g.rectangle([i * 22 * k, 0, (i + 1) * 22 * k, H * k], fill=(*_rgb(col), 255)) for i, col in enumerate(cols)])
    c.layer(lambda g, k: g.rectangle([160 * k, 0, 163 * k, H * k], fill=(196, 160, 90, 255)))

    def knot(g, k):
        x = 1010
        g.line(P(k, [(x, -10), (x, 190)]), fill=(178, 52, 44, 255), width=int(4 * k))
        for cy, r in ((215, 30), (275, 22)):
            g.polygon(P(k, [(x, cy - r), (x + r, cy), (x, cy + r), (x - r, cy)]), fill=(190, 58, 48, 255))
            g.polygon(P(k, [(x, cy - r * 0.5), (x + r * 0.5, cy), (x, cy + r * 0.5), (x - r * 0.5, cy)]), fill=(222, 96, 80, 255))
        g.rounded_rectangle([(x - 16) * k, 300 * k, (x + 16) * k, 322 * k], radius=6 * k, fill=(214, 172, 84, 255))
        for i in range(17):
            dx = -14 + i * 1.75
            g.line(P(k, [(x + dx, 322), (x + dx * 1.5, 470)]), fill=(186 + (i % 3) * 10, 54, 46, 255), width=int(2 * k))
    c.layer(knot)

    def pouch(g, k):                                 # 복주머니
        cx, top = 1120, 520
        g.polygon(P(k, bez((cx - 40, top), (cx - 120, top + 60), (cx - 110, top + 170), (cx, top + 170), 30)
                    + bez((cx, top + 170), (cx + 110, top + 170), (cx + 120, top + 60), (cx + 40, top), 30)), fill=(200, 62, 52, 255))
        g.polygon(P(k, [(cx - 40, top), (cx - 60, top - 30), (cx - 20, top - 14), (cx, top - 36), (cx + 20, top - 14), (cx + 60, top - 30), (cx + 40, top)]),
                  fill=(214, 82, 66, 255))
        g.line(P(k, [(cx - 48, top + 6), (cx + 48, top + 6)]), fill=(232, 190, 92, 255), width=int(6 * k))
        g.ellipse([(cx - 26) * k, (top + 70) * k, (cx + 26) * k, (top + 122) * k], outline=(232, 190, 92, 255), width=int(4 * k))
    c.shadow((1030, 680, 1220, 712), blur=12, alpha=0.25)
    c.layer(pouch)
    c.grain()
    return c.done()


def _chuseok():          # 화면 가운데 큰 보름달 — 제목은 달 안에 · 아래 갈대 · 송편
    c = C("#141A36", "#222A50")
    sparkles(c, (0, 0, W, 420), "#FFF4D6", 70, seed=4)
    cx, cy, r = 640, 390, 340
    c.glow(cx, cy, r + 40, "#F6D27A", 0.35)
    c.layer(lambda g, k: g.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=(243, 226, 179, 255)))
    c.layer(lambda g, k: [g.ellipse([(x - rr) * k, (y - rr) * k, (x + rr) * k, (y + rr) * k], fill=(226, 204, 150, 70))
                          for x, y, rr in ((430, 250, 46), (860, 300, 34), (800, 560, 52), (470, 600, 28), (930, 470, 20))], blur=6)

    def reeds(g, k):
        rnd = random.Random(5)
        for base_x, side in ((90, 1), (1190, -1)):
            for i in range(9):
                x0 = base_x + side * i * 22
                tx, ty = x0 + side * rnd.uniform(30, 90), 380 + rnd.uniform(0, 140)
                g.line(P(k, bez((x0, H), (x0, 600), (tx - side * 20, ty + 80), (tx, ty), 30)), fill=(44, 50, 92, 255), width=int(2 * k))
                for j in range(8):
                    t = j / 8
                    px, py = tx + side * 6 * t, ty - 4 + 50 * t
                    g.ellipse([(px - 4) * k, (py - 8) * k, (px + 4) * k, (py + 8) * k], fill=(196, 168, 110, 255))
    c.layer(reeds)

    def songpyeon(g, k):
        for x, y, col in ((180, 690, (245, 196, 200, 255)), (250, 700, (196, 224, 180, 255)), (1060, 694, (250, 246, 236, 255)), (1130, 704, (245, 196, 200, 255))):
            g.chord([(x - 40) * k, (y - 34) * k, (x + 40) * k, (y + 34) * k], 180, 360, fill=col)
    c.layer(songpyeon)
    c.grain()
    return c.done()


def _general():          # 큰 선물 꼬리표(태그) — 노끈 · 절취선 · 점 격자 바탕
    c = C("#E6EBEE", "#D3DBE0")
    c.layer(lambda g, k: [g.ellipse([(x - 1.6) * k, (y - 1.6) * k, (x + 1.6) * k, (y + 1.6) * k], fill=(150, 165, 176, 110))
                          for x in range(24, W, 32) for y in range(24, H, 32)])
    tag = [(250, 140), (1100, 140), (1100, 600), (250, 600), (150, 370)]
    c.shadow(tag, kind="poly", blur=22, alpha=0.24, dy=14)
    _poly(c, tag, (255, 253, 247, 255))
    c.layer(lambda g, k: g.rectangle([1040 * k, 140 * k, 1100 * k, 600 * k], fill=(204, 172, 124, 255)))
    c.layer(lambda g, k: [g.line(P(k, [(1030, y), (1030, y + 8)]), fill=(170, 176, 182, 255), width=int(2 * k)) for y in range(150, 596, 16)])
    c.layer(lambda g, k: (g.ellipse([195 * k, 352 * k, 235 * k, 392 * k], fill=(216, 223, 228, 255), outline=(206, 194, 170, 255), width=int(5 * k)),
                          g.line(P(k, bez((215, 372), (120, 300), (110, 150), (20, -20), 40)), fill=(176, 138, 90, 255), width=int(5 * k)),
                          g.line(P(k, bez((215, 372), (160, 330), (60, 260), (-20, 240), 40)), fill=(176, 138, 90, 255), width=int(5 * k))))
    c.grain()
    return c.done()


def _anniversary():      # 가로지르는 금빛 연혁 타임라인 — 마지막 점이 '오늘'
    c = C("#0F1A33", "#1A2747")
    c.glow(1090, 600, 220, "#E9B96B", 0.30)
    c.layer(lambda g, k: [g.line(P(k, [(x, 592), (x, 608)]), fill=(201, 164, 92, 120), width=int(1 * k)) for x in range(80, 1200, 38)])
    c.layer(lambda g, k: g.line(P(k, [(80, 600), (1200, 600)]), fill=(201, 164, 92, 255), width=int(3 * k)))
    for i, x in enumerate((140, 330, 520, 710, 900)):
        c.layer(lambda g, k, x=x: g.ellipse([(x - 9) * k, 591 * k, (x + 9) * k, 609 * k], fill=(15, 26, 51, 255),
                                            outline=(214, 178, 106, 255), width=int(3 * k)))
        c.layer(lambda g, k, x=x, i=i: g.line(P(k, [(x, 588), (x, 588 - 30 - i * 14)]), fill=(214, 178, 106, 150), width=int(2 * k)))
    c.layer(lambda g, k: [g.ellipse([(1090 - r) * k, (600 - r) * k, (1090 + r) * k, (600 + r) * k], outline=(240, 205, 130, a), width=int(2 * k))
                          for r, a in ((70, 60), (48, 110))])
    c.layer(lambda g, k: (g.ellipse([1064 * k, 574 * k, 1116 * k, 626 * k], fill=(240, 205, 130, 255)),
                          g.ellipse([1078 * k, 588 * k, 1102 * k, 612 * k], fill=(255, 238, 196, 255))))
    sparkles(c, (900, 470, 1260, 700), "#F7D58C", 30, seed=6)
    c.grain()
    return c.done()


def _retirement():       # 봉투에서 꺼낸 감사 편지 — 제목은 편지 안 · 밀랍 봉인
    c = C("#EFDDD6", "#E2C7BD")
    _poly(c, [(230, 400), (640, 250), (1050, 400)], (207, 167, 153, 255))
    c.layer(lambda g, k: g.rectangle([230 * k, 400 * k, 1050 * k, 712 * k], fill=(215, 179, 167, 255)))
    _card_shadow(c, (300, 90, 980, 640), r=10, alpha=0.20)
    _rrect(c, (300, 90, 980, 640), 10, (255, 251, 244, 255))
    c.layer(lambda g, k: g.rounded_rectangle([316 * k, 106 * k, 964 * k, 624 * k], radius=6 * k, outline=(228, 206, 196, 255), width=int(2 * k)))
    blossom_branch(c, [(904, 104), (930, 120), (950, 140), (958, 168)], "#EDB7AE", "#C9776A", n=5, seed=4)
    c.shadow([(230, 540), (640, 650), (1050, 540), (1050, 712), (230, 712)], kind="poly", blur=14, alpha=0.18, dy=-6)
    _poly(c, [(230, 540), (640, 650), (1050, 540), (1050, 712), (230, 712)], (226, 189, 176, 255))
    _poly(c, [(230, 540), (560, 700), (230, 712)], (218, 180, 166, 255))
    _poly(c, [(1050, 540), (720, 700), (1050, 712)], (218, 180, 166, 255))
    c.layer(lambda g, k: (g.ellipse([604 * k, 614 * k, 676 * k, 686 * k], fill=(163, 74, 74, 255)),
                          g.ellipse([618 * k, 628 * k, 662 * k, 672 * k], outline=(196, 108, 104, 255), width=int(3 * k))))
    c.grain()
    return c.done()


def _birthday():         # 위쪽 가랜드 깃발 · 아래 색종이 · 왼쪽 아래 풍선
    c = C("#FFF4D9", "#FBE4BE")
    flags = ["#F27D72", "#7CC6B5", "#B59BD9", "#6FA8DC", "#F6C453"]

    def garland(g, k, y0=110, sag=90, n=17):
        pts = [(x, y0 + sag * (1 - (2 * x / W - 1) ** 2)) for x in range(-20, W + 21, 10)]
        g.line(P(k, pts), fill=(150, 120, 100, 255), width=int(2 * k))
        for i in range(n):
            x = 40 + i * (W - 80) / (n - 1)
            y = y0 + sag * (1 - (2 * x / W - 1) ** 2)
            g.polygon(P(k, [(x - 30, y), (x + 30, y), (x, y + 74)]), fill=(*_rgb(flags[i % len(flags)]), 255))
    c.shadow((0, 120, W, 260), blur=18, alpha=0.08)
    c.layer(garland)
    confetti(c, (220, 600, 360, 712), [(*_rgb(f), 255) for f in flags], n=16, seed=21)
    confetti(c, (940, 420, 1260, 712), [(*_rgb(f), 255) for f in flags], n=40, seed=22)

    def balloons(g, k):
        for x, y, col in ((70, 520, flags[0]), (140, 470, flags[3]), (40, 420, flags[2])):
            g.line(P(k, bez((x, y + 54), (x + 10, y + 120), (x - 10, y + 160), (x + 20, H + 10), 30)), fill=(160, 140, 120, 255), width=int(2 * k))
            g.ellipse([(x - 42) * k, (y - 54) * k, (x + 42) * k, (y + 54) * k], fill=(*_rgb(col), 240))
            g.ellipse([(x - 22) * k, (y - 34) * k, (x - 8) * k, (y - 14) * k], fill=(255, 255, 255, 130))
    c.layer(balloons)
    c.grain()
    return c.done()


def _newcomer():         # 목걸이 사원증 카드 — 제목은 카드 안 · 바코드
    c = C("#DCEBF7", "#C6DBEF")
    c.layer(lambda g, k: [g.polygon(P(k, [(x, 0), (x + 60, 0), (x - 300, H), (x - 360, H)]), fill=(255, 255, 255, 40)) for x in range(0, W + 400, 160)])
    c.layer(lambda g, k: (g.line(P(k, [(540, -10), (620, 140)]), fill=(46, 109, 164, 255), width=int(18 * k)),
                          g.line(P(k, [(740, -10), (660, 140)]), fill=(46, 109, 164, 255), width=int(18 * k))))
    _card_shadow(c, (280, 150, 1000, 705), r=28, alpha=0.20)
    _rrect(c, (280, 150, 1000, 705), 28, (255, 255, 255, 255))
    c.layer(lambda g, k: (g.rounded_rectangle([280 * k, 150 * k, 1000 * k, 230 * k], radius=28 * k, fill=(46, 109, 164, 255)),
                          g.rectangle([280 * k, 200 * k, 1000 * k, 230 * k], fill=(46, 109, 164, 255)),
                          g.rounded_rectangle([600 * k, 168 * k, 680 * k, 182 * k], radius=7 * k, fill=(214, 228, 242, 255))))
    c.layer(lambda g, k: g.rounded_rectangle([608 * k, 118 * k, 672 * k, 160 * k], radius=6 * k, fill=(170, 180, 192, 255)))
    rnd = random.Random(3)
    c.layer(lambda g, k: [g.rectangle([x * k, 655 * k, (x + w) * k, 685 * k], fill=(120, 132, 148, 255))
                          for x, w in ((400 + i * 12 + rnd.choice((0, 2)), rnd.choice((2, 3, 5))) for i in range(40))])
    c.grain()
    return c.done()


def _promo():            # 스티커가 흩어진 바탕 · 가운데 큰 라벨 스티커 (모서리가 살짝 떨어짐)
    c = C("#127C78", "#0D605D")
    rnd = random.Random(8)
    pal = [(249, 213, 110), (242, 139, 130), (167, 216, 240), (199, 233, 176), (255, 255, 255)]
    spots = []
    while len(spots) < 26:
        x, y, r = rnd.uniform(-20, W + 20), rnd.uniform(-20, H + 20), rnd.uniform(26, 50)
        if 1020 < x < 1270 and y < 110:               # 로고 자리
            continue
        if 230 < x < 1050 and 140 < y < 620:          # 라벨 가운데
            continue
        spots.append((x, y, r, rnd.choice(pal), rnd.randrange(4)))

    def stickers(g, k):
        for x, y, r, col, kind in spots:
            ro = r + 6
            if kind == 0:
                g.ellipse([(x - ro) * k, (y - ro) * k, (x + ro) * k, (y + ro) * k], fill=(255, 255, 255, 255))
                g.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=(*col, 255))
            elif kind == 1:
                for rr, cc in ((ro, (255, 255, 255)), (r, col)):
                    g.polygon(P(k, [(x + rr * (1 if i % 2 == 0 else 0.48) * math.cos(-math.pi / 2 + i * math.pi / 5),
                                     y + rr * (1 if i % 2 == 0 else 0.48) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]), fill=(*cc, 255))
            elif kind == 2:
                g.rounded_rectangle([(x - ro) * k, (y - ro * 0.7) * k, (x + ro) * k, (y + ro * 0.7) * k], radius=ro * 0.7 * k, fill=(255, 255, 255, 255))
                g.rounded_rectangle([(x - r) * k, (y - r * 0.62) * k, (x + r) * k, (y + r * 0.62) * k], radius=r * 0.62 * k, fill=(*col, 255))
            else:
                g.rounded_rectangle([(x - ro) * k, (y - ro) * k, (x + ro) * k, (y + ro) * k], radius=14 * k, fill=(255, 255, 255, 255))
                g.rounded_rectangle([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], radius=10 * k, fill=(*col, 255))
    c.layer(stickers)
    _card_shadow(c, (200, 110, 1080, 640), r=36, alpha=0.30)
    c.layer(lambda g, k: g.polygon(P(k, [(200 + 36, 110), (1080 - 36, 110), (1080, 146), (1080, 560), (1000, 640), (236, 640), (200, 604), (200, 146)]),
                                   fill=(255, 255, 255, 255)))
    _poly(c, [(1080, 560), (1000, 640), (1012, 572)], (222, 230, 228, 255))
    c.grain()
    return c.done()


def _longservice():      # 해마다 높아지는 막대(성장 계단) — 끝에 메달
    c = C("#F5ECDD", "#EEDFC6")
    n = 9
    for i in range(n):
        x = 80 + i * 126
        h = 46 + i * 17
        col = _mix("#E6CDA4", "#9C6B3A", i / (n - 1))
        c.layer(lambda g, k, x=x, h=h, col=col: g.rounded_rectangle([x * k, (H - h) * k, (x + 96) * k, (H + 20) * k], radius=10 * k, fill=(*col, 255)))
    tops = [(80 + i * 126 + 48, H - (46 + i * 17) - 18) for i in range(n)]
    c.layer(lambda g, k: [g.ellipse([(x - 3) * k, (y - 3) * k, (x + 3) * k, (y + 3) * k], fill=(156, 107, 58, 200)) for x, y in tops[:-1]])
    mx, my = tops[-1][0], tops[-1][1] - 28

    def medal(g, k):
        g.polygon(P(k, [(mx - 22, my + 6), (mx - 6, my + 6), (mx - 18, my + 52), (mx - 30, my + 40)]), fill=(178, 60, 52, 255))
        g.polygon(P(k, [(mx + 22, my + 6), (mx + 6, my + 6), (mx + 18, my + 52), (mx + 30, my + 40)]), fill=(178, 60, 52, 255))
        g.ellipse([(mx - 30) * k, (my - 30) * k, (mx + 30) * k, (my + 30) * k], fill=(214, 168, 72, 255))
        g.ellipse([(mx - 20) * k, (my - 20) * k, (mx + 20) * k, (my + 20) * k], fill=(240, 204, 120, 255))
    c.layer(medal)
    c.glow(mx, my, 90, "#FFE7B0", 0.35)
    c.grain()
    return c.done()


def _award():            # 금테 상장 — 제목은 상장 안 · 붉은 리본 인장
    c = C("#123B33", "#0C2B25")
    box = (150, 100, 1090, 680)
    _card_shadow(c, box, r=6, alpha=0.40, blur=26)
    _rrect(c, box, 6, (251, 246, 233, 255))
    x0, y0, x1, y1 = box
    c.layer(lambda g, k: (g.rectangle([(x0 + 18) * k, (y0 + 18) * k, (x1 - 18) * k, (y1 - 18) * k], outline=(196, 160, 82, 255), width=int(3 * k)),
                          g.rectangle([(x0 + 28) * k, (y0 + 28) * k, (x1 - 28) * k, (y1 - 28) * k], outline=(210, 182, 120, 255), width=int(1 * k))))

    def corners(g, k):
        for cx, cy in ((x0 + 18, y0 + 18), (x1 - 18, y0 + 18), (x0 + 18, y1 - 18), (x1 - 18, y1 - 18)):
            g.polygon(P(k, [(cx, cy - 14), (cx + 14, cy), (cx, cy + 14), (cx - 14, cy)]), fill=(196, 160, 82, 255))
    c.layer(corners)
    sx, sy = 990, 610

    def seal(g, k):
        g.polygon(P(k, [(sx - 20, sy + 20), (sx - 50, sy + 110), (sx - 30, sy + 100), (sx - 18, sy + 122), (sx + 4, sy + 30)]), fill=(142, 47, 47, 255))
        g.polygon(P(k, [(sx + 20, sy + 20), (sx + 50, sy + 110), (sx + 30, sy + 100), (sx + 18, sy + 122), (sx - 4, sy + 30)]), fill=(122, 38, 38, 255))
        for i in range(24):
            a = i * 2 * math.pi / 24
            px, py = sx + 46 * math.cos(a), sy + 46 * math.sin(a)
            g.ellipse([(px - 10) * k, (py - 10) * k, (px + 10) * k, (py + 10) * k], fill=(200, 160, 70, 255))
        g.ellipse([(sx - 46) * k, (sy - 46) * k, (sx + 46) * k, (sy + 46) * k], fill=(214, 176, 88, 255))
        g.ellipse([(sx - 32) * k, (sy - 32) * k, (sx + 32) * k, (sy + 32) * k], outline=(244, 214, 140, 255), width=int(3 * k))
    c.shadow((sx - 50, sy + 30, sx + 60, sy + 70), blur=10, alpha=0.25)
    c.layer(seal)
    c.grain()
    return c.done()


def _client():           # 겹쳐진 두 원 (함께하는 관계) — 겹친 부분이 금빛
    c = C("#5E1424", "#7A1F31")
    c.glow(640, 400, 380, "#9A2B40", 0.30)
    a, b, r, cy = (510, 400), (770, 400), 270, 400

    def circles(g, k):
        g.ellipse([(a[0] - r) * k, (cy - r) * k, (a[0] + r) * k, (cy + r) * k], fill=(255, 214, 170, 34))
        g.ellipse([(b[0] - r) * k, (cy - r) * k, (b[0] + r) * k, (cy + r) * k], fill=(255, 190, 200, 34))
    c.layer(circles)
    m1 = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(m1).ellipse([(a[0] - r) * S, (cy - r) * S, (a[0] + r) * S, (cy + r) * S], fill=255)
    m2 = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(m2).ellipse([(b[0] - r) * S, (cy - r) * S, (b[0] + r) * S, (cy + r) * S], fill=255)
    lens = ImageChops.multiply(m1, m2).point(lambda v: v * 95 // 255)
    gold = Image.new("RGB", c.im.size, (224, 180, 120))
    c.im = Image.composite(gold, c.im, lens)
    c.layer(lambda g, k: (g.ellipse([(a[0] - r) * k, (cy - r) * k, (a[0] + r) * k, (cy + r) * k], outline=(224, 180, 120, 220), width=int(3 * k)),
                          g.ellipse([(b[0] - r) * k, (cy - r) * k, (b[0] + r) * k, (cy + r) * k], outline=(224, 180, 120, 220), width=int(3 * k))))
    sparkles(c, (300, 120, 980, 680), "#F6D9A8", 26, seed=12)
    c.grain()
    return c.done()


def _sustainable():      # 산지 → 회사로 이어지는 마을 지도 · 가운데 종이 카드
    c = C("#EFE9D8", "#E3DAC3")
    c.layer(lambda g, k: g.line(P(k, bez((-40, 640), (300, 520), (900, 380), (1320, 120), 80)), fill=(191, 214, 208, 255), width=int(46 * k)))

    def fields(g, k):
        for i in range(7):
            y = 560 + i * 20
            g.polygon(P(k, [(40 + i * 8, y), (260 + i * 8, y - 30), (264 + i * 8, y - 18), (44 + i * 8, y + 12)]),
                      fill=((126, 160, 96, 255) if i % 2 else (170, 192, 120, 255)))
    c.layer(fields)

    def trees(g, k):
        rnd = random.Random(9)
        for x, y in ((80, 160), (130, 230), (60, 330), (1180, 420), (1220, 520), (1130, 600), (1200, 660), (180, 470), (1090, 680)):
            r = rnd.uniform(18, 28)
            g.rectangle([(x - 3) * k, y * k, (x + 3) * k, (y + r + 10) * k], fill=(120, 92, 60, 255))
            g.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=(rnd.choice([(96, 138, 92), (122, 160, 104), (80, 120, 84)]) + (255,)))
    c.layer(trees)

    def houses(g, k):
        for x, y, col in ((1070, 160, (214, 120, 90)), (1140, 190, (232, 196, 120)), (1205, 150, (150, 170, 190))):
            g.rectangle([(x - 26) * k, y * k, (x + 26) * k, (y + 44) * k], fill=(250, 246, 236, 255))
            g.polygon(P(k, [(x - 32, y + 2), (x, y - 26), (x + 32, y + 2)]), fill=(*col, 255))
    c.layer(houses)
    route = bez((180, 600), (420, 700), (980, 60), (1120, 210), 80)
    c.layer(lambda g, k: [g.line(P(k, route[i:i + 2]), fill=(176, 92, 60, 255), width=int(3 * k)) for i in range(0, len(route) - 1, 2)])
    for x, y in ((180, 600), (1120, 214)):
        c.layer(lambda g, k, x=x, y=y: (g.polygon(P(k, [(x - 14, y - 26), (x + 14, y - 26), (x, y)]), fill=(64, 122, 84, 255)),
                                        g.ellipse([(x - 15) * k, (y - 44) * k, (x + 15) * k, (y - 14) * k], fill=(64, 122, 84, 255)),
                                        g.ellipse([(x - 6) * k, (y - 35) * k, (x + 6) * k, (y - 23) * k], fill=(240, 236, 222, 255))))
    _card_shadow(c, (250, 120, 1030, 600), r=18, alpha=0.18)
    _rrect(c, (250, 120, 1030, 600), 18, (251, 248, 238, 245), outline=(185, 173, 142, 255), width=2)
    c.grain()
    return c.done()
