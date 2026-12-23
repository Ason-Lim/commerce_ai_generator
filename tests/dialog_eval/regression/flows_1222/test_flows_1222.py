"""처음 보는 문장이던 세 묶음(39대화 93차례, 2026-12-22) — 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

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
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

HERE = Path(__file__).parent
SHELF = NEW + OLD
# 차례 → (stage, 답에 있어야 할 말, 답에 없어야 할 말)
WANT = {
    # 1번 — 반대로 가거나 틀린 답
    "KIT-2": ("list_kit_compare", "고기 표기 있음", None),
    "KIT-3": ("list_kit_compare", "데워 먹는 제품", None),
    "KIT-4": ("list_kit_compare", "덜 손대는 쪽", "가격 낮은 순"),
    "meal_kit_strict-1": ("shopping", "1만 5천원 이하", None),
    "COMP-02-1": ("broad_traditional", "양갱", r"\*\*강정\*\*"),
    "COMP-12-3": ("list_unit_pick", "100g당", r"\*\*무염버터"),
    "COMP-11-1": ("shopping_hot", "맛있다는 뜻은 아니에요", "제일 먹거리 뭐야"),
    "mood_down-1": ("idea_mood", "따뜻한 국물", "볼 그릇|수프볼|식기"),      # 2026-12-23: 상품보다 어느 쪽이 편한지 먼저
    "HOT-1": ("shopping_hot", "검색이 크게 늘어난", None),
    # 2번 — 음식 이름이 없는 첫 마디
    "mood_up-1": ("occ_open", "방향이 다른", "식품 이름을 알려"),
    "COMP-08-1": ("occ_open", "축하드려요", None),
    "christmas-1": ("occ_open", "몇 분", None),
    "COMP-09-1": ("occ_open", "아이도 함께", None),
    "holiday-1": ("occ_open", "설과 추석", None),
    "COMP-10-1": ("occ_open", "준비 적게", "갈비찜"),
    "broad_request-1": ("occ_open", "국밥", None),
    "steady_then_taste-1": ("broad_steady", "일상에서 쓰기 좋은", None),
    "COMP-05-1": ("occ_open", "방향이 다른", None),
    "COMP-06-1": ("meal_menu", "데워 먹는 제품", None),
    "OPEN-1": ("occ_open", "한 끼와 간식", None),
    "OPEN-2": ("occ_facts", "느끼한 것", None),
    "OPEN-3": ("occ_facts", "국밥", r"\?"),
    "OPEN-4": ("occ_facts", "밥 쪽", "매운|우동"),
    "OPEN-5": ("occ_back_ask", "국물", None),
    "PRODUCT-1": ("broad_stock", "두부", None),
    "TODAY-1": ("meal_menu", "1명", None),
    "TODAY-2": ("meal_menu", "양파 반 개", None),
    "LOWMOOD-2": ("occ_open", "준비 적게", None),
    "HAPPY-1": ("occ_open", "축하드려요", "술|와인"),
    "HAPPY-2": ("occ_facts", "모두 합쳐", None),
    "CHRISTMAS-1": ("occ_open", "준비가 얼마나", None),
    "CHRISTMAS-2": ("occ_facts", "없는 도구: 오븐 · 메인 1가지", None),
    "HOLIDAY-1": ("occ_open", "설과 추석", None),
    "HOLIDAY-2": ("occ_facts", "6명 · 전 사기 · 국 직접", None),
    # 밀키트 첫 말의 인분·시간·설거지 (kit_first.py)
    "KIT-1": ("shopping", "설거지 적게**: 상품명에 적힌 상품이 없어", None),
    "COMP-03-1": ("shopping", "10분 안**: 상품명에 적힌 상품이 없어", "퇴근"),
    "meal_kit-1": ("shopping", "2인분**: 표기로 맞는 것 ① ② ③", None),
    # 3번 — 종류끼리 비교
    "STEADY-4": ("broad_compare", "실온에 두면 굳기", None),
    "similar_compare-1": ("kinds_compare", "단백질", None),
    "COMP-12-1": ("kinds_compare", "크림치즈", "나이프"),
    "COMP-12-2": ("kinds_compare", "포만감은 종류만으로", None),
    "PRODUCT-2": ("broad_compare", "두부조림", None),
    "TRAD-2": ("broad_compare", "한과", None),
    "HAPPY-3": ("kinds_compare", "2명", None),
    "CHRISTMAS-3": ("kinds_compare", "비워 뒀어요", None),
    "HOLIDAY-3": ("kinds_compare", "총중량을 맞춰", None),
    "LOWMOOD-3": ("kinds_compare", "수프", "치료"),
    "COMPARE-1": ("kinds_compare", "면류", None),
    "TODAY-3": ("meal_compare", "15분 안쪽", None),
    # 4번 — 넓은 부탁과 급상승 목록 뒤의 말
    "STEADY-2": ("broad_follow", "아침에 쓰실 것", "두부"),
    "STEADY-3": ("broad_follow", "기준을 바꿔서", None),
    "STEADY-5": ("broad_follow", "판매 근거로 고른 것**: 없어요", None),
    "steady_then_taste-2": ("broad_follow", "너무 단 것은 빼고", "고구마"),
    "TRAD-3": ("broad_follow", "찹쌀떡", "강정"),
    "TRAD-4": ("broad_follow", "말씀드리지 않을게요", None),
    "TRAD-5": ("shopping", "절편", None),
    "PRODUCT-3": ("broad_follow", "정하지 않을게요", None),
    "PRODUCT-4": ("broad_follow", "계란 여섯 개", None),
    "PRODUCT-5": ("shopping", "두부", "계란|달걀"),
    "HOT-2": ("hot_split", "서로 다른 숫자", None),
    "HOT-3": ("hot_meal", "한 끼로 드실 만한 음식이 없어요", None),
    "HOT-4": ("hot_compare", "부족해요", None),
    "HOT-5": ("hot_alt", "뜬다는 근거로 고른 것이 아니에요", None),
    "COMPARE-2": ("occ_facts", "매운 것·국물", None),
    "COMPARE-3": ("occ_facts", "남겨 둔 후보: 볶음밥", None),
    "COMPARE-4": ("occ_pantry", "식용유** 있음", None),
    "COMPARE-5": ("occ_back", "밥 쪽", None),
    "TODAY-4": ("meal_menu", "새로 사지 않기: 소스", "오늘은 사지 않는"),
    "TODAY-5": ("meal_menu", "계란 두 개", None),
    "LOWMOOD-4": ("occ_facts", "전자레인지", None),
    "HAPPY-4": ("occ_facts", "술 없이", None),
    "HAPPY-5": ("occ_facts", "곁들임 1가지", None),
    "CHRISTMAS-4": ("occ_deadline", "12월 24일", None),
    "CHRISTMAS-5": ("occ_sides", "구운 채소", None),
    "HOLIDAY-4": ("occ_facts", "빼기: 해물", "모둠전"),
    "HOLIDAY-5": ("occ_split", "미정", None),
}
# 식품이 아닌 말 — 어느 차례에서도 이 말로 상품을 찾지 않는다
NOT_FOOD = re.compile(
    r"^(?:몰라|기분|상차림|명절|크리스마스|완제품|혼밥\S*(?: .*)?|별로\S*|오늘|한 ?끼|방향.*|비슷한.*|그중.*|단품)$"
)


def _scenes():
    for name in ("message_15", "comprehensive_v6", "food_scenarios_v2"):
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
