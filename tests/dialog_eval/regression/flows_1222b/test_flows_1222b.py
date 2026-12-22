"""처음 보는 문장이던 고난도 세 묶음(10대화 67차례, 2026-12-22) — 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

이 문장들은 고치는 데 썼으므로 더는 '처음 보는 문장'이 아니다. 여기서 통과해도 새 문장을 알아듣는 실력의 증거는 아니다.
장면마다 새 대화에서 차례대로 말하고, 고친 차례의 간 곳(stage)과 저장·답변의 최소한만 본다. 표에 없는 차례는 아직 못 하는 것이다.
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
from tests.dialog_eval.regression.flows_1222b.measure_1222b import MORE
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

HERE = Path(__file__).parent
SHELF = MORE + NEW + OLD
# 차례 → (stage, 답에 있어야 할 말, 답에 없어야 할 말)
WANT = {
    # 1번 — 거꾸로 가는 답
    "christmas_constraint_to_product-0": ("domain_chitchat", None, "찾지 못했어요"),
    "HARD3-01-2": ("menu_facts", "불 쓰는 일은 간단하게", "쓸 도구: [^·]*불"),
    "trend_to_filling_meal-3": ("hot_meal", "한 끼", None),
    "trend_to_filling_meal-4": ("hot_budget", "배송비까지 2만원 이하", "홍화씨"),
    "TREND-9": ("hot_budget", "배송비까지", "홍화씨오일 180"),
    # 4·5번 — 급상승 목록 뒤 (이 시험의 가짜 자료에는 한 끼가 없다)
    "TREND-4": ("hot_facts", "2명", "식품 이름을 알려"),
    "TREND-5": ("hot_groups", "**면류**: 늘어난 목록에는 없음", None),
    "TREND-6": ("hot_facts", "빼기: 매운 것", None),
    "TREND-7": ("hot_facts", "맵기 미확인", None),
    "TREND-8": ("hot_alt", "인기가 없다는 뜻도 아니에요", None),
    "TREND-10": ("hot_facts", "소스만 파는 것은 빼고 2명", None),
    "TREND-11": ("hot_why", "아직 확인하지 못한 것", "홍화씨오일 180"),
    "TREND-12": ("hot_end", "처음 보신 늘어난 목록", None),
    "HARD3-03-3": ("hot_criteria", "한 끼가 되는지", None),
    "HARD3-03-4": ("list_hot_steady", "소고기국밥 1인분", "우동|제육덮밥 소스"),
    "HARD3-03-5": ("hot_diff", "소고기국밥 1인분", None),
    # 2번 — 견주던 두 메뉴
    "steak_pasta_compare_constraint-2": ("menu_facts", "깊은 팬", "식품 이름을 알려"),
    "steak_pasta_compare_constraint-3": ("menu_pick", "고르지 않은 쪽", None),
    "steak_pasta_compare_constraint-4": ("list_menu_shop", "밀키트", None),
    "mixed_ultra-1": ("occ_open", "요즘 검색이 늘어난 것", None),
    "mixed_ultra-2": ("menu_facts", "4명", None),
    "mixed_ultra-3": ("kinds_compare", "말씀하신 도구로 보면", None),
    "mixed_ultra-4": ("list_menu_shop", "부채살", "케이크"),
    "HARD3-02-2": ("menu_facts", "팬 하나로 끝내기", None),
    "HARD3-02-3": ("list_menu_shop", "억지로 채우지 않았어요", "29,900"),
    "HARD3-02-4": ("menu_less_menu", "바꿔 둘게요", None),
    "HARD3-02-5": ("menu_summary", "예산 2만원 이하", "1만 5천"),
    "PAN-1": ("kinds_compare", "2명", None),
    "PAN-2": ("menu_facts", "없는 도구: 전자레인지·냄비", None),
    "PAN-3": ("menu_steps", "팬 깊이", None),
    "PAN-4": ("menu_facts", "아직 없는 것", "있는 재료"),
    "PAN-5": ("menu_facts", "부채살 두 조각 400g", None),
    "PAN-6": ("menu_facts", "아직 정하지 않은 것", None),
    "PAN-7": ("menu_facts", "설거지 적은 것 먼저", None),
    "PAN-8": ("menu_pick", "버터 없이", None),
    "PAN-9": ("menu_facts", "와인", None),
    "PAN-10": ("menu_order", "식용유를 두르고", r"\d+분"),
    "PAN-11": ("menu_no_time", "고기 두께", r"\d+분"),
    "PAN-12": ("menu_summary", "제가 가정한 것", None),
    # 3번 — 크리스마스 메뉴
    "christmas_constraint_to_product-3": ("menu_pick", "치킨", None),
    "christmas_constraint_to_product-4": ("list_menu_shop", "순살치킨", None),
    "HARD3-01-3": ("menu_narrow", "앞서 말씀하신", r"1명"),
    "HARD3-01-4": ("list_menu_shop", "50,000원 이하", "업소용 [^대]"),
    "HARD3-01-5": ("list_menu_check", "알레르기 성분 **확인 못 함**", None),
    "CHRISTMAS-3": ("menu_facts", "통닭", None),
    "CHRISTMAS-4": ("menu_compare", "설거지", None),
    "CHRISTMAS-5": ("menu_choose", "스테이크", None),
    "CHRISTMAS-6": ("menu_facts", "나머지 3명", None),
    "CHRISTMAS-7": ("menu_facts", "불 없이", None),
    "CHRISTMAS-8": ("list_menu_shop", "전체 장보기", None),
    "CHRISTMAS-9": ("list_menu_shop", "냉장", "양념 부채살|익힌"),
    "CHRISTMAS-10": ("list_menu_packs", "34,800원", None),
    "CHRISTMAS-11": ("menu_facts", "5명", None),
    "CHRISTMAS-12": ("menu_summary", "아직 확인하지 못한 것", None),
}
# 식품이 아닌 말 — 어느 차례에서도 이 말로 상품을 찾지 않는다
NOT_FOOD = re.compile(
    r"^(?:몰라|기분|상차림|명절|크리스마스|완제품|혼밥\S*(?: .*)?|별로\S*|오늘|한 ?끼|방향.*|비슷한.*|그중.*|단품|갈게|도와줄래|메뉴로|팬 하나|쪽|안쪽)$"
)


def _scenes():
    for name in ("sets_4", "hard3", "turns_12"):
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
        bad = [q for q in r["queries"] if NOT_FOOD.match(q)]
        assert not bad, f"{sid}-{n} 식품이 아닌 말로 찾음: {bad}"
        if want := WANT.get(f"{sid}-{n}"):
            stage, has, no = want
            said = r["text"] + json.dumps(r.get("items") or [], ensure_ascii=False)
            assert r["stage"] == stage, f"{sid}-{n} {r['stage']} ≠ {stage} · {t['say']} · {r['text'][:120]}"
            assert has is None or has in said, f"{sid}-{n} '{has}' 없음 · {said[:300]}"
            assert no is None or not re.search(no, said), f"{sid}-{n} '{no}' 있음 · {said[:300]}"
