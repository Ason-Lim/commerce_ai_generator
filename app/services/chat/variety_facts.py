"""품종 산지 질문 ('감홍은 어디서 나와?') — 확인된 공식 자료 표(data/variety_facts.yaml)로만 답한다 (2026-12-09).

GPT 검토: 산지 긴 설명은 손님이 물었을 때만 · '전국 최대'·'생산량 대부분'은 공식 자료로 확인될 때만 · 산지를 검색 조건으로
넣지 않는다. 표에 없는 품종이면 None (평소 식품 질문 경로).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).resolve().parents[3] / "data" / "variety_facts.yaml"
ASK = re.compile(r"어디서\s*(?:나|재배|키우|생산|많이)|어디\s*(?:사과|산|지역)|산지|주산지|생산지|재배\s*지역|어느\s*지역|어디가\s*유명")


@lru_cache(maxsize=1)
def table() -> dict:
    import yaml

    try:
        return yaml.safe_load(PATH.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def find(text: str | None) -> tuple[str, str, dict] | None:
    """(식품, 품종, 사실) — 산지를 묻는 말이고 표에 있는 품종이 있을 때."""
    if not ASK.search(text or ""):
        return None
    flat = re.sub(r"\s+", "", text or "")
    for food, rows in table().items():
        if food.startswith("_"):
            continue
        for name, fact in (rows or {}).items():
            if name in flat:
                return food, name, fact
    return None


def render(food: str, name: str, fact: dict) -> str:
    src = (table().get("_sources") or {}).get(fact.get("source"), fact.get("source") or "")
    lines = [f"**{name} {food}** 산지예요 (공식 자료 기준)."]
    if fact.get("region"):
        lines.append(f"- 대표 산지: {fact['region']}")
    if fact.get("bred"):
        lines.append(f"- 품종: {fact['bred']}")
    if fact.get("story"):
        lines.append(f"- {fact['story']}")
    lines.append(f"\n출처: {src}. 다른 지역에서도 재배될 수 있고, 상품의 산지는 판매처 표시로 확인해 주세요. "
                 "자료의 수치는 그해 기준이라 지금과 다를 수 있어요.")
    return "\n".join(lines)
