"""폐쇄몰 디자인 — 화면 형태 A·B·C · 제안서 템플릿 그림·색 · 첫 화면 문구 (2026-11-29 사용자: '폐쇄몰 생성 때 a, b, c 를 선택할 수 있게').

- A 표지형   : 낙찰 제안서 표지 그림을 첫 화면 전체에 — 휴대폰 중심, 코드 → 선물 → 배송지
- B 카탈로그형: 상품이 많을 때 — 넓은 화면, 분류 걸러보기, '내 선택' 칸
- C 단계형   : 생일·신규입사처럼 한 명씩 받을 때 — 한 화면에 한 단계, 카드 문구 확인

확정 전에는 몇 번이든 고칠 수 있다 (store.update_design, 고칠 때마다 기록). 디자인은 직원 화면 모양만 바꾸고
상품·코드·배송 규칙은 바꾸지 않는다.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

LAYOUTS = {
    "A": ("표지형", "제안서 표지 그림을 첫 화면에 그대로 — 휴대폰으로 코드 → 선물 → 배송지"),
    "B": ("카탈로그형", "상품이 많을 때 — 넓은 화면, 분류 걸러보기, '내 선택' 칸"),
    "C": ("단계형", "한 명씩 받는 선물(생일·입사) — 한 화면에 한 단계, 카드 문구 확인"),
}
ONE_BY_ONE = {"birthday", "newcomer", "retirement", "award", "longservice"}
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
OCC = re.compile(r"[a-z]{3,20}")


class DesignError(ValueError):
    pass


def suggest_layout(occasion: str | None, n_items: int = 0) -> str:
    if (occasion or "") in ONE_BY_ONE:
        return "C"
    return "B" if n_items > 8 else "A"


def check(d: dict | None, *, n_items: int = 0) -> dict:
    """디자인 값 다듬기 — 모르는 값은 기본으로, 잘못된 값은 DesignError."""
    d = dict(d or {})
    occ = str(d.get("occasion") or "general")
    if not OCC.fullmatch(occ):
        raise DesignError("템플릿(occasion)은 영문 소문자 id 예요 (예: promo, birthday)")
    layout = str(d.get("layout") or suggest_layout(occ, n_items)).upper()
    if layout not in LAYOUTS:
        raise DesignError("화면 형태(layout)는 A·B·C 중 하나예요")
    version = d.get("version") or "gpt"
    if version not in ("gpt", "claude"):
        raise DesignError("템플릿 안(version)은 gpt(1안)·claude(2안) 중 하나예요")
    accent = str(d.get("accent") or "")
    if accent and not HEX.fullmatch(accent):
        raise DesignError("주색(accent)은 #RRGGBB 꼴이에요")

    def txt(k: str, n: int) -> str:
        return re.sub(r"[ \t]+", " ", str(d.get(k) or "")).strip()[:n]

    return {"layout": layout, "occasion": occ, "version": version, "accent": accent.upper() if accent else "",
            "headline": txt("headline", 60), "subline": txt("subline", 120), "card_message": txt("card_message", 300),
            **({"bid_id": txt("bid_id", 80)} if d.get("bid_id") else {})}


def hero_path(d: dict) -> Path | None:
    """제안서 템플릿 표지 그림 (1안 GPT · 2안 Claude). 없으면 다른 안, 그래도 없으면 None."""
    try:
        from app.admin.b2b import proposal_occasions as P
    except Exception:  # noqa: BLE001
        return None
    oid = d.get("occasion") or "general"
    first, second = (P.gpt_bg, P.claude_bg) if d.get("version") != "claude" else (P.claude_bg, P.gpt_bg)
    for f in (first, second):
        try:
            p = f(oid)
        except Exception:  # noqa: BLE001
            p = None
        if p and Path(p).exists():
            return Path(p)
    return None


def _lum(rgb: tuple[int, int, int]) -> float:
    def ch(v: float) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_white(rgb: tuple[int, int, int]) -> float:
    return 1.05 / (_lum(rgb) + 0.05)


def _darken_to(rgb: tuple[int, int, int], target: float = 4.8) -> tuple[int, int, int]:
    r, g, b = rgb
    for _ in range(60):
        if contrast_white((r, g, b)) >= target:
            break
        r, g, b = int(r * 0.92), int(g * 0.92), int(b * 0.92)
    return r, g, b


@lru_cache(maxsize=64)
def _image_accent(path: str, _mtime: int) -> str | None:
    try:
        from PIL import Image

        im = Image.open(path).convert("RGB").resize((64, 36))
    except Exception:  # noqa: BLE001
        return None
    px = list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())
    # 채도가 있는 쪽을 무겁게 — 흰 벽·회색 바닥보다 그림의 주인공 색
    def sat(p):
        return max(p) - min(p)
    px.sort(key=sat, reverse=True)
    top = px[: max(20, len(px) // 3)]
    avg = tuple(sum(p[i] for p in top) // len(top) for i in range(3))
    return "#%02X%02X%02X" % _darken_to(avg)


def accent_of(d: dict) -> str:
    if d.get("accent"):
        r, g, b = (int(d["accent"][i:i + 2], 16) for i in (1, 3, 5))
        return "#%02X%02X%02X" % _darken_to((r, g, b), 4.5)    # 흰 글자가 읽히게 (4.5:1)
    p = hero_path(d)
    if p:
        got = _image_accent(str(p), p.stat().st_mtime_ns)
        if got:
            return got
    try:
        from app.admin.b2b import proposal_occasions as P

        o = P.get(d.get("occasion"))
        if o:
            r, g, b = (int(o.base[i:i + 2], 16) for i in (1, 3, 5))
            return "#%02X%02X%02X" % _darken_to((r, g, b))
    except Exception:  # noqa: BLE001
        pass
    return "#1F6B45"


def soft(hex_: str, k: float = 0.88) -> str:
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(int(v + (255 - v) * k) for v in (r, g, b))


def public(d: dict | None, *, title: str | None = None, client: str | None = None) -> dict:
    """직원 화면에 줄 디자인 — 그림 주소는 /corp/{slug}/hero.jpg (있을 때만)."""
    d = check(d or {})
    acc = accent_of(d)
    eyebrow = tagline = ""
    try:
        from app.admin.b2b import proposal_occasions as P

        o = P.get(d["occasion"])
        if o:
            eyebrow, tagline = o.eyebrow, o.tagline
    except Exception:  # noqa: BLE001
        pass
    return {"layout": d["layout"], "layout_name": LAYOUTS[d["layout"]][0], "occasion": d["occasion"], "version": d["version"],
            "accent": acc, "accent_soft": soft(acc), "eyebrow": eyebrow,
            "headline": d["headline"] or " ".join(x for x in (client, title) if x) or "임직원 선물",
            "subline": d["subline"] or tagline or "회사에서 받은 코드로 선물 하나를 골라 주세요.",
            "card_message": d["card_message"], "hero": hero_path(d) is not None}


@lru_cache(maxsize=32)
def _hero_bytes(path: str, _mtime: int) -> bytes:
    import io

    from PIL import Image

    im = Image.open(path).convert("RGB")
    im.thumbnail((1600, 900))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True)
    return buf.getvalue()


def hero_jpeg(d: dict) -> bytes | None:
    p = hero_path(check(d or {}))
    return _hero_bytes(str(p), p.stat().st_mtime_ns) if p else None
