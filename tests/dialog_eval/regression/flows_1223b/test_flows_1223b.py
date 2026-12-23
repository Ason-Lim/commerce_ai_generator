"""특정 시나리오 12장면 28차례 (2026-12-23) — 고친 뒤의 고정 회귀. AI 없이 규칙만, 상품은 받은 자료의 가상 상품.

글자가 같은지가 아니라 간 곳 · 계산 · 지킨 조건 · '확인 필요'를 본다. 고치는 데 쓴 문장이라 처음 보는 문장의 실력은 아니다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from tests.dialog_eval.regression.flows_1223b.measure_1223b import MORE
from tests.dialog_eval.world import World

SCENES = yaml.safe_load((Path(__file__).parent / "core_12.yaml").read_text(encoding="utf-8"))["scenarios"]
TOOLS = r"틀 제조|체험 키트|반대기|엿기름 가루|약과 1kg"
# 차례 → (stage, 있어야 할 말들, 없어야 할 말)
WANT = {
    "T01-1": ("broad_traditional", ["유과", "식혜"], r"\d원"),
    "T01-2": ("shopping", ["'한과' 후보"], TOOLS),
    "T02-1": ("broad_steady", ["판매량", "말씀드릴 수 없어요", "**계란**"], r"\d+위|\d+개 판매"),
    "T03-1": ("broad_diff", ["한과의 한 종류", "튀겨 부풀리"], r"\d원"),
    "T04-1": ("shopping", ["밀키트"], None),
    "T04-2": ("list_kit_people", ["34,800원", "25,800원", "확인 필요"], None),
    "C01-2": ("shopping", ["'식혜' 후보"], TOOLS + "|수정과"),
    "C02-1": ("broad_steady", ["판매량"], None),
    "C03-1": ("broad_diff", ["한과의 한 종류"], None),
    "C04-2": ("list_kit_people", ["34,800원", "25,800원", "10분 (상품명 표기)"], None),
    "TRADITIONAL-2": ("shopping", ["'유과' 후보"], TOOLS),
    "TRADITIONAL-3": ("price_total_budget", ["20,000원 이하", "찹쌀 유과 300g"], TOOLS + "|선물세트 1kg"),
    "TRADITIONAL-4": ("list_others", ["**유과**", "20,000원 이하", "없어요"], "약과|떡"),
    "EVERYDAY-2": ("broad_follow", ["아침", "오트밀"], "어묵"),
    "EVERYDAY-3": ("broad_follow", ["아침", "덜 단", "전자레인지", "모든 제품을"], r"고구마|어묵|토스트"),
    "EVERYDAY-4": ("broad_follow", ["판매 근거로 고른 것**: 없어요", "활용도"], None),
    "HANGWA_YUGWA-2": ("broad_diff", ["아니에요", "유과도 한과의 한 종류", "튀기지 않아요"], r"\d원"),
    "HANGWA_YUGWA-3": ("broad_diff", ["만드는 법", "식감", "제품마다"], r"\d원|100g당"),
    "HANGWA_YUGWA-4": ("shopping", ["'유과' 후보"], TOOLS),
    "MEALKIT-2": ("list_kit_people", ["32,800원", "28,900원", "1kg이라는 무게만으로"], r"1kg\*\*\n- 인분: \d"),
    "MEALKIT-3": ("list_kit_people", ["2,800원 넘어요", "정할 수 없어요", "예산 안"], "33,000"),
    "MEALKIT-4": ("list_kit_people", ["28,900원으로 30,000원 이하", "남은 질문", "주문하지도 않았어요"], None),
}


@pytest.mark.parametrize("sc", SCENES, ids=[s["id"] for s in SCENES])
def test_scene(sc, sqlite_db):
    w = World(sqlite_db)
    plain = w.shop

    def shop(query, priority, session_id):
        for rx, items in MORE:
            if re.search(rx, query):
                w.shop.calls.append(query)
                return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}
        return plain(query, priority, session_id)

    w.s.shopping = shop
    for n, t in enumerate(sc["turns"], 1):
        before = len(w.shop.calls)
        r = w.ask(t["say"])
        stage, has, no = WANT.get(f"{sc['id']}-{n}", (None, [], None))
        said = r["text"] + json.dumps(r.get("items") or [], ensure_ascii=False)
        where = f"{sc['id']}-{n} · {t['say']} · {r['stage']} · {said[:700]}"
        assert stage is None or r["stage"] == stage, where
        assert all(x in said for x in has), where
        assert no is None or not re.search(no, said), where
        if stage in ("list_kit_people", "broad_diff", "broad_steady", "broad_follow", "broad_traditional"):
            assert len(w.shop.calls) == before, f"새로 찾음 · {where}"
