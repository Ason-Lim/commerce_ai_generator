"""처음 보는 문장이던 세 묶음(대화 32개, 140차례, 2026-12-22) — 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

이 문장들은 고치는 데 썼으므로 더는 '처음 보는 문장'이 아니다. 여기서 통과해도 새 문장을 알아듣는 실력의 증거는 아니다.
고친 차례의 간 곳(stage)과 답·상품의 최소한만 본다. 표에 없는 차례는 아직 못 하는 것이다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from tests.dialog_eval import world as world_mod
from tests.dialog_eval.regression.flows_1221d.measure_1221d import CATALOG, REPORT
from tests.dialog_eval.regression.flows_1221d.measure_1221d import SHELF as OLD
from tests.dialog_eval.regression.flows_1222.measure_1222 import NEW
from tests.dialog_eval.regression.flows_1222b.measure_1222b import MORE as PREV
from tests.dialog_eval.regression.flows_1222d.measure_1222d import MORE
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

HERE = Path(__file__).parent
SHELF = MORE + PREV + NEW + OLD
# 차례 → (stage, 답·상품에 있어야 할 말, 없어야 할 말)
WANT = {
    # 1번 — 인원과 1인당·세트당·총예산
    "group_gift_30_50-2": ("talk_group", "28만원~40만원", None),
    "corporate_gift-2": ("talk_group", "150만원~200만원", None),
    "ultimate_curation_complex-4": ("talk_group", "40명", None),
    "GROUP30-1": ("talk_group", "30명", None),
    "GROUP30-2": ("talk_group", "60만원", None),
    "GROUP50-1": ("talk_group", "40명", None),
    "MST-09-1": ("talk_group", "13만 5천원", None),
    "MST-10-1": ("shop_group", "50개", None),
    "MST-10-2": ("shop_group", "세금계산서", None),
    # 2번 — 빼 달라는 것과 '검색은 끄고'
    "CURATE-3": ("out_fixed", "**떡** 빼기는 풀었어요", None),
    "CURATE-5": ("keep_rest", "바꾸지 않을게요", None),
    "TREND-1": ("twhy_why", "홍화씨오일", r"\d원"),
    "TREND-5": ("shopping", "국산 냉압착 홍화씨오일", r"캡슐 60정|마사지"),
    "TREND-6": ("twhy_why", "홍화씨오일", r"\d원"),
    "GIFT-6": ("out_fixed", "과일", None),
    "MST-01-3": ("mute_drink", "루이보스", r"\d원"),
    "MST-02-1": ("shopping", "무가당 그릭요거트 플레인 450g", "업소용 그릭"),
    "MST-02-2": ("shopping", "1만원 이하", "업소용 그릭"),
    "MST-02-3": ("shopping", "꾸덕한 그릭요거트 500g", "토핑 세트|딸기맛|업소용 그릭"),
    "MST-04-1": ("mute_cook", "온도계", r"\d원|\d+분"),
    "MST-04-3": ("shopping", "채끝살 구이용 450g", "업소용 냉동"),
    "MST-05-2": ("twhy_health", "홍화씨오일", r"\d원"),
    "MST-05-3": ("shopping", "국산 냉압착 홍화씨오일 180ml", "캡슐 60정|마사지"),
    "MST-08-2": ("shopping", "쇼핑백이 함께 오는지는", "강정 선물"),
    "MST-08-3": ("cond_one_line", "강정·엿을 뺀", "5만"),
}


def _scenes():
    for name in ("sets_10", "curation_gifts", "master"):
        data = yaml.safe_load((HERE / f"{name}.yaml").read_text(encoding="utf-8"))
        for sc in data.get("scenarios") or data["sets"]:
            yield sc, sc.get("start") or data.get("start")


SCENES = list(_scenes())


@pytest.mark.parametrize(("sc", "start"), SCENES, ids=[s.get("id") or s["name"] for s, _ in SCENES])
def test_scene(sc, start, sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    w.s.trend_report = lambda: REPORT
    w.s.recipe.resolver.provider = CATALOG
    plain = w.shop

    def shop(query, priority, session_id):
        for rx, items in SHELF:
            if re.search(rx, query):
                w.shop.calls.append(query)
                return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}
        return plain(query, priority, session_id)

    w.s.shopping = shop
    if start:
        w.ask(start)
    sid = sc.get("id") or sc["name"]
    for n, t in enumerate(sc["turns"], 1):
        r = w.ask(t["say"])
        if want := WANT.get(f"{sid}-{n}"):
            stage, has, no = want
            said = r["text"] + json.dumps(r.get("items") or [], ensure_ascii=False)
            assert r["stage"] == stage, f"{sid}-{n} {r['stage']} ≠ {stage} · {t['say']} · {r['text'][:120]}"
            assert has is None or has in said, f"{sid}-{n} '{has}' 없음 · {said[:300]}"
            assert no is None or not re.search(no, said), f"{sid}-{n} '{no}' 있음 · {said[:300]}"
