"""시험 PDF 7~12 연속 대화 회귀 (flows_pdf7_12.yaml) — 차례별 기대 + 모든 차례 공통 검사.

공통 검사 (2026-12-19 GPT 구조 제안의 평가 항목 중 우리가 자동으로 잴 수 있는 것):
- 식품 이름이 아닌 말로 검색하지 않았는가 (search_gate.after)
- '정확히 알아듣지 못했어요'로 답하지 않았는가
- 바로 앞 차례와 같은 답을 되풀이하지 않았는가
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from app.services.chat import cat_talk, search_gate, trend_snack
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp

SPEC = yaml.safe_load((Path(__file__).parent / "flows_pdf7_12.yaml").read_text(encoding="utf-8"))
PRODUCTS = {
    q: [_cp(title, price, 9000 + i * 10 + j) for j, (title, price) in enumerate(rows)]
    for i, (q, rows) in enumerate(SPEC["products"].items())
}


@pytest.mark.parametrize("flow", SPEC["flows"], ids=[f["id"] for f in SPEC["flows"]])
def test_flow(flow, sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    monkeypatch.setattr(cat_talk, "_part", lambda: {})  # 트렌드·순위 자료 없음 — 지어내지 않는지도 함께 본다
    monkeypatch.setattr(trend_snack, "gather", lambda *a, **k: {"foods": []})
    w = World(sqlite_db)
    prev = None
    for n, t in enumerate(flow["turns"], 1):
        r = w.ask(t["say"])
        where = f"{flow['id']} #{n} '{t['say']}' → {r['stage']}: {r['text'][:160]}"
        # 공통 검사
        assert not any(search_gate.after(q) for q in r["queries"] or []), (
            f"식품 아닌 말로 검색: {r['queries']} — {where}"
        )
        assert r["stage"] != "follow_unclear", f"알아듣지 못함 — {where}"
        assert r["text"] != prev, f"같은 답 되풀이 — {where}"
        prev = r["text"]
        # 차례별 기대
        if "stage" in t:
            assert r["stage"].startswith(t["stage"]), f"stage {t['stage']} 기대 — {where}"
        if t.get("search") is False:
            assert not r["queries"], f"검색하지 않아야 함: {r['queries']} — {where}"
        if t.get("search") is True:
            assert r["queries"], f"검색해야 함 — {where}"
        for s in t.get("has") or []:
            assert s in r["text"], f"'{s}' 있어야 함 — {where}"
        for s in t.get("lacks") or []:
            assert s not in r["text"], f"'{s}' 없어야 함 — {where}"


@pytest.mark.parametrize(
    ("text", "blocked"),
    [
        ("그럼 다른 하나로 할게.", True),
        ("마음에 드는 게 없네.", True),
        ("지금 정한 것부터 정리해 줘.", True),
        ("예산은 총 사만 원.", True),
        ("상품 검색은 말고 재료 목록만", True),
        ("과자 추천해 줘", False),
        ("사과추천해줘", False),
        ("한라봉 추천해줘", False),
        ("누룽지", False),
        ("가지 2개 있어", False),
    ],
)
def test_search_gate_before(text, blocked):
    assert search_gate.before(text) is blocked


@pytest.mark.parametrize(
    ("query", "blocked"), [("총 .", True), ("정한", True), ("다른", True), ("재료 목록", True), ("과자", False)]
)
def test_search_gate_after(query, blocked):
    assert search_gate.after(query) is blocked
