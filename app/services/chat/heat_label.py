"""맵기 표기 읽기 — 상품명·상세 글에 적힌 GHU·SHU·'N단계 맵기' (2026-12-19 사용자 결정).

근거
- 식품 표시 의무 항목·영양정보에는 맵기나 캡사이신 함량이 없다. 그래서 판매자가 스스로 적은 값만 읽는다.
- 고추장에는 GHU(고추장 매운맛 단위)가 있고, KS 5단계로 나눈다 (한국소비자원 소비자24 표):
  1단계 순한맛 30 미만 · 2단계 덜매운맛 30~45 · 3단계 보통매운맛 45~75 · 4단계 매운맛 75~100 · 5단계 매우매운맛 100 이상.
- GHU와 스코빌 지수(SHU)는 다른 척도라 서로 바꾸지 않는다.
- 떡볶이·라면·소스의 'N단계'는 회사가 정한 단계다. '이 회사 기준'이라고 붙이고 다른 회사 제품과 견주지 않는다.

읽은 값은 판매자 표기일 뿐 — 확인된 사실로 쓰지 않고, 순위·거르기에 쓰지 않는다.
"""

from __future__ import annotations

import re

KS_GHU = [(30, "1단계 순한맛"), (45, "2단계 덜매운맛"), (75, "3단계 보통매운맛"), (100, "4단계 매운맛")]
KS_TOP = "5단계 매우매운맛"

_NUM = r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
_GHU = re.compile(rf"GHU\s*[:：]?\s*{_NUM}|{_NUM}\s*GHU", re.I)
_SHU = re.compile(rf"{_NUM}\s*SHU|SHU\s*[:：]?\s*{_NUM}|스코빌\s*(?:지수)?\s*[:：]?\s*{_NUM}", re.I)
# '1단계 이유식'·'3단계 필터'를 맵기로 읽지 않게 — 맵기·매운 말이 붙은 단계만
_STAGE = re.compile(
    r"(?:맵기|매운\s*맛?|매움|spicy)\s*(?:단계\s*)?[:：]?\s*(\d)\s*단계|(\d)\s*단계\s*(?:맵기|매운\s*맛?|매움)"
    r"|(?:맵기|매운\s*맛?)\s*(?:단계\s*)?(\d)\s*/\s*(\d)",
    re.I,
)


def _f(s: str | None) -> float | None:
    return float(s.replace(",", "")) if s else None


def ks_level(ghu: float) -> str:
    return next((name for top, name in KS_GHU if ghu < top), KS_TOP)


def read(text: str | None) -> dict | None:
    """{'ghu': 80.0, 'shu': 2000.0, 'stage': 4, 'of': 5} 중 적힌 것만. 하나도 없으면 None."""
    t = text or ""
    out: dict = {}
    if m := _GHU.search(t):
        out["ghu"] = _f(m[1] or m[2])
    if m := _SHU.search(t):
        out["shu"] = _f(m[1] or m[2] or m[3])
    if m := _STAGE.search(t):
        out["stage"] = int(m[1] or m[2] or m[3])
        if m[4]:
            out["of"] = int(m[4])
    return out or None


def _n(v: float) -> str:
    return f"{v:,.0f}" if v == int(v) else f"{v:g}"


def say(got: dict | None) -> str | None:
    """'GHU 80 → KS 고추장 기준 4단계 매운맛' 같은 한 줄. 판매자 표기 그대로."""
    if not got:
        return None
    parts = []
    if "ghu" in got:
        parts.append(f"GHU {_n(got['ghu'])} → KS 고추장 기준 **{ks_level(got['ghu'])}**")
    if "shu" in got:
        parts.append(f"스코빌 {_n(got['shu'])} SHU")
    if "stage" in got:
        of = f"/{got['of']}" if got.get("of") else ""
        parts.append(f"맵기 {got['stage']}{of}단계 (이 회사 기준)")
    return " · ".join(parts)


NO_CROSS = "회사마다 단계 기준이 달라 다른 회사 제품의 단계와는 견주지 않았어요. GHU와 스코빌 수치도 서로 다른 척도라 바꿔 견주지 않아요."
