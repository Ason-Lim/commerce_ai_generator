"""처음 보는 문장이던 세 묶음(27대화 113차례, 2026-12-21 밤) — 2026-12-22 에 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

이 문장들은 고치는 데 썼으므로 더는 '처음 보는 문장'이 아니다. 여기서 통과해도 새 문장을 알아듣는 실력의 증거는 아니다.
장면마다 새 대화에서 차례대로 말하고, 고친 차례의 간 곳(stage)과 저장·답변의 최소한만 본다. 표에 없는 차례는 아직 못 하는 것이다.
"""

from __future__ import annotations

import re

import pytest
import yaml

from tests.dialog_eval import world as world_mod
from tests.dialog_eval.regression.flows_1221d.measure_1221d import CATALOG, HERE, REPORT, SHELF
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

# 차례 → (stage, 답에 있어야 할 말, 답에 없어야 할 말)
WANT = {
    "MEAL01-1": ("meal_menu", "월요일", None),
    "MEAL01-2": ("meal_menu", "계란 여섯 개", None),
    "MEAL01-3": ("meal_menu", "같은 요리 연속 없이", None),
    "MEAL01-4": ("meal_menu", "수요일만 3명", None),
    "MEAL01-5": ("meal_no_claim", "단정하지 않을게요", None),
    "MEAL01-6": ("meal_plan", "겹쳐 쓰는 재료", None),
    "PAIR01-1": ("meal_menu", "정하신 대로 두고", r"메인 \(하나"),
    "PAIR01-2": ("meal_menu", "불·도구 없이", "못 쓰는 것"),
    "PAIR01-3": ("meal_menu", "없는 재료: 드레싱", None),
    "PAIR01-4": ("meal_menu", "안 쓸 재료: 마요네즈", "없는 재료: 드레싱·소금"),
    "PAIR01-5": ("meal_menu", "느끼하지 않게", None),
    "PAIR01-6": ("meal_drop_one", "그대로 두고", None),
    "KIT01-1": ("shopping", None, None),
    "KIT01-4": ("told_ok_if", "빼기 쉬우면 괜찮은", None),
    "AM01-1": ("meal_menu", "10분 안쪽", None),
    "AM01-4": ("meal_menu", "차갑게", "데우지 않고"),
    "AM01-5": ("meal_menu", "내일만 전날 준비 없이", None),
    "AM01-6": ("meal_split_day", "내일만 예외", None),
    "BRUNCH01-1": ("meal_menu", "2명", None),
    "BRUNCH01-2": ("meal_label", "친구", None),
    "BRUNCH01-5": ("meal_menu", "3명", None),
    "FOOD01-2": ("price_total_budget", "7,000원 정도", None),
    "TRAD01-1": ("kimchi_plan", "이미 준비하셨다고", None),
    "TRAD01-2": ("kimchi_have", "마늘", None),
    "SCOPE01-1": ("meal_menu", "한 끼 3,000원", None),
    "SCOPE01-2": ("meal_menu", "2명 · 국물 있게", "짭짤한"),
    "SCOPE01-3": ("meal_menu", "브런치", "예산"),
    "SCOPE01-4": ("meal_menu", "한 끼 3,000원", None),
    "SCOPE01-5": ("meal_split", "저녁", None),
    "SCOPE01-6": ("meal_menu", "예산 3만원 이하", "짭짤한"),
    "DIV-01-1": ("meal_menu", "3끼", None),
    "DIV-01-2": ("meal_menu", "나머지는 그대로", None),
    "DIV-01-3": ("meal_shop", "주재료", None),
    "DIV-02-1": ("meal_menu", "수육", None),
    "DIV-02-2": ("meal_menu", "원재료명", None),
    "DIV-03-1": ("shopping", None, None),
    "DIV-05-3": ("shopping", "3만원 미만", None),
    "DIV-06-2": ("shopping", None, None),
    "DIV-06-3": ("cond_one_line", "3만원 이하", "5만원"),
    "meal_planning_basic-1": ("meal_menu", "저녁", None),
    "meal_planning_basic-2": ("meal_menu", "곁들임", None),
    "main_side_composition-1": ("meal_menu", "곁들임", None),
    "main_side_composition-2": ("meal_menu", "메인 고기", None),
    "main_side_composition-3": ("meal_menu", "2만원 이하 · 배송비 포함", None),
    "meal_kit_constraints-1": ("shopping", None, None),
    "trending_food-1": ("shopping_hot", None, None),
    "meal_kit_strict-1": ("shopping", None, None),
    "meal_kit_strict-3": ("item_strict", "없어요", None),
    "trend_to_traditional_switch-1": ("trend_snack", None, None),
    "full_meal_complex-1": ("meal_menu", "메인 1가지 + 곁들임 1가지", None),
    "full_meal_complex-2": ("meal_menu", "메인 고기", None),
    "full_meal_complex-3": ("meal_menu", "느끼하지 않게", None),
    "full_meal_complex-4": ("meal_menu", "예산 2만원 이하", None),
    "full_meal_complex-5": ("meal_split", "메인 고기", None),
    # 2026-12-22 둘째: 넓은 부탁(broad_ask.py)과 밀키트 견주기(kit_compare.py)
    "meal_kit_constraints-2": ("list_kit_compare", "조리 시간 표기 없음 → 확인 필요", None),
    "meal_kit_constraints-3": ("item_taste", None, None),
    "traditional_food-1": ("broad_traditional", "약과", None),
    "traditional_food-2": ("broad_follow", "장아찌", "식혜"),
    "traditional_food-3": ("broad_follow", "나트륨", None),
    "steady_seller-1": ("broad_steady", "판매량·재구매 자료를 받지 않아서", None),
    "trend_to_traditional_switch-2": ("broad_traditional", "유과", None),
    "trend_to_traditional_switch-3": ("shopping", None, None),
    "KIT01-3": ("list_kit_compare", "38,800원", None),
    "KIT01-6": ("list_kit_compare", "2팩", None),
    "EVER01-1": ("broad_steady", "일상에서 쓰기 좋은 후보", None),
    "EVER01-2": ("broad_follow", "같은 말이 아니에요", None),
    "EVER01-3": ("broad_follow", "하지 않을게요", None),
    "EVER01-4": ("broad_follow", "일상에서 쓰기 좋은 후보", None),
    "EVER01-5": ("broad_follow", "3가지 이상", "어묵"),
    "EVER01-6": ("broad_follow", "근거", None),
    "DIV-06-1": ("broad_diff", "찹쌀", None),
}
# 식품이 아닌 말 — 어느 차례에서도 이 말로 상품을 찾지 않는다
NOT_FOOD = re.compile(
    r"^(?:자취방?|유행|종류|장보기|전날|팬은?|평일|주말|월화수?|집들이?|어르신|어른|치아|캠핑|조리|구성|이유|계획|\S*이나|\S+든|부드러운 치아)$"
)
SCENES = [
    (sc, data.get("start"))
    for name in ("sets_10", "meals_v1", "diverse_v5")
    for data in [yaml.safe_load((HERE / f"{name}.yaml").read_text(encoding="utf-8"))]
    for sc in data.get("scenarios") or data["sets"]
]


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
    if start := sc.get("start") or start:
        w.ask(start)
    sid = sc.get("id") or sc["name"]
    for n, t in enumerate(sc["turns"], 1):
        r = w.ask(t["say"])
        bad = [q for q in r["queries"] if NOT_FOOD.match(q)]
        assert not bad, f"{sid}-{n} 식품이 아닌 말로 찾음: {bad}"
        if want := WANT.get(f"{sid}-{n}"):
            stage, has, no = want
            assert r["stage"] == stage, f"{sid}-{n} {r['stage']} ≠ {stage} · {t['say']} · {r['text'][:120]}"
            assert has is None or has in r["text"], f"{sid}-{n} '{has}' 없음 · {r['text'][:300]}"
            assert no is None or not re.search(no, r["text"]), f"{sid}-{n} '{no}' 있음 · {r['text'][:300]}"
