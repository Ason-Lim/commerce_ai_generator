"""제철 질문 시험 세트 (2026-12-05) — 설계 claude/season_query_cases_2026-12-05.md.

`season_cases.jsonl` 한 줄 = 합성 문장 하나 (origin: synthetic, 손님 문장 아님).
  domain      분야 판단 규칙(`domain.by_rules`) 결과. 규칙이 모르면 food.
  search_has  `shopping_terms` 첫 검색어에 모두 들어감
  search_not  첫 검색어에 하나도 안 들어감
`gap: true` 는 아직 고치지 않은 빈틈 — xfail(strict) 이라 고치는 순간 실패하므로 그때 false 로 바꾼다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.chat import domain as D
from app.services.chat.service import shopping_terms

FILE = Path(__file__).with_name("season_cases.jsonl")
CASES = [json.loads(line) for line in FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
KEYS = {"domain", "search_has", "search_not"}


def test_cases_are_synthetic_and_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    for c in CASES:
        assert c["origin"] == "synthetic" and len(c["turns"]) == 1
        assert c["expect"] and set(c["expect"]) <= KEYS, c["id"]
        assert c.get("domain", c["expect"].get("domain", "food")) in D.DOMAINS
        assert isinstance(c["gap"], bool)


def _param(c):
    marks = [pytest.mark.xfail(strict=True, reason="알려진 빈틈")] if c["gap"] else []
    return pytest.param(c, id=c["id"], marks=marks)


@pytest.mark.parametrize("case", [_param(c) for c in CASES])
def test_season_case(case):
    text, exp = case["turns"][0], case["expect"]
    if "domain" in exp:
        d = D.by_rules(text)
        assert (d.domain if d else "food") == exp["domain"]
    if "search_has" in exp or "search_not" in exp:
        search = shopping_terms(text)[0]
        for w in exp.get("search_has", []):
            assert w in search
        for w in exp.get("search_not", []):
            assert w not in search
