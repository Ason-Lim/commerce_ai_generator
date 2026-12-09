"""AI 제안 레시피 단계의 식품 안전 문구 (2026-12-09 GPT 검토 'LA갈비').

- 색·육즙만으로 익었다고 판정하지 않는다 — '속살에 붉은 기가 없고 육즙이 맑으면 다 익은 것' 같은 문장은 온도계 확인으로 바꾼다
  (USDA FSIS: 색으로는 안전하게 익었는지 알 수 없다).
- 생고기를 물에 담그거나 양념에 재울 때는 냉장 조건을 밝힌다 ('찬물'만으로 냉장을 대신하지 않음).
- 생고기 세척은 물이 튀어 교차오염이 생길 수 있다 — 씻는 단계가 있으면 주변 식품·도구를 치우라고 덧붙인다.
AI 가 만든 단계(원문 아님)에만 쓴다. 공공 레시피 원문은 바꾸지 않는다.
"""

from __future__ import annotations

import re

_MEAT = r"(?:고기|갈비|LA갈비|소고기|쇠고기|돼지|목살|삼겹|닭|오리|양고기|스테이크|등심|안심|차돌|사태|양지|불고기)"
_DONE_BY_LOOK = re.compile(r"(?:붉은\s*기|핏기|분홍(?:빛|색)?)[^.]*?(?:없|사라지)[^.]*?(?:익|완성)|육즙이\s*맑[^.]*?(?:익|완성)")
_THERMO = ("가장 두꺼운 부분은 식품용 온도계로 재어 익었는지 확인해 주세요 — 색이나 육즙만으로는 안전하게 익었는지 알기 어려워요.")
_SOAK = re.compile(r"(?:찬물|물|양념|양념장|우유)에[^.]*?(?:담가|담궈|담근|재워|재운|재우)")
_COLD = re.compile(r"냉장")
_WASH = re.compile(r"(?:흐르는\s*)?(?:찬)?물에[^.]*?(?:씻어|헹궈|세척)")


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def step(text: str, *, meat: bool) -> str:
    """한 단계 문장을 안전 기준에 맞춘다. meat: 이 레시피에 생고기가 들어가는지."""
    if not meat or not text:
        return text
    out = []
    for s in _sentences(text):
        if _DONE_BY_LOOK.search(s):
            if _THERMO not in out:
                out.append(_THERMO)
            continue
        out.append(s)
    t = " ".join(out)
    if _SOAK.search(t) and not _COLD.search(t):
        t += " 담가 두거나 재우는 동안에는 냉장고에 넣어 주세요."
    if _WASH.search(t) and re.search(_MEAT, t):
        t += " 씻을 때 물이 튀지 않게 하고 주변 식품·도구는 치워 두세요 (생고기 세척은 꼭 필요한 과정은 아니에요)."
    return t


def has_meat(card: dict) -> bool:
    names = " ".join(str(i.get("name") or "") for i in card.get("ingredients") or [])
    return bool(re.search(_MEAT, f"{card.get('title') or ''} {names}"))


def apply(card: dict) -> dict:
    meat = has_meat(card)
    if not meat:
        return card
    steps = []
    for st in card.get("steps") or []:
        if isinstance(st, dict) and isinstance(st.get("text"), str):
            steps.append(dict(st, text=step(st["text"], meat=True)))
        else:
            steps.append(st)
    return dict(card, steps=steps)
