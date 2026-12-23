"""받은 종합 세트 세 묶음(대화 90개, 182차례, 2026-12-23) — 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

이 문장들은 고치는 데 썼으므로 '처음 보는 문장'이 아니다. 여기서 통과해도 새 문장을 알아듣는 실력의 증거는 아니다.
사용자가 정한 기준대로 글자가 같은지가 아니라 방향(간 곳) · 순서(기준이 먼저) · 조건(지킨 것과 어긴 것)만 본다.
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
from tests.dialog_eval.regression.flows_1222b.measure_1222b import MORE as PREV2
from tests.dialog_eval.regression.flows_1222d.measure_1222d import MORE as PREV
from tests.dialog_eval.regression.flows_1223.measure_1223 import MORE, NAMES
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

HERE = Path(__file__).parent
SHELF = MORE + PREV + PREV2 + NEW + OLD
# 차례 → (stage, 답·상품에 있어야 할 말, 없어야 할 말)
WANT = {
    # 종합 세트 30장면
    "T-E02-1": ("shopping", "닭가슴살", "혼자\\*\\* 관련"),
    "T-E03-1": ("idea_fest", "팥죽", r"\d원"),
    "T-E05-1": ("broad_steady", "말씀드릴 수 없어요", "꾸준히 팔려요"),
    "T-E06-1": ("recipe_guide", None, "간단하게 요리"),
    "T-E07-1": ("shopping", "오늘 안에 받으실 수 있는지", None),
    "T-M01-2": ("list_hot_plain", "동지팥죽", r"달지 않은 쪽\*\*[^*]*곤약젤리"),
    "T-M02-2": ("list_pick_one", "수비드", None),
    "T-M04-2": ("list_home", "가정에서 드실 만한 것", "12kg"),
    "T-M05-1": ("wide_gift", "친구 선물", r"\d원"),
    "T-M05-2": ("wide_follow", "덜 단 것 · 3만원대", None),
    "T-M06-1": ("recipe_guide", None, "재료부터 요리"),
    "T-M06-2": ("shortage", "된장·두부**는 뺐어요", r"없는 재료[^\n]*\n[^\n]*두부"),
    "T-M08-1": ("list_team", "고르는 기준", "소시지"),
    "T-M08-2": ("talk_group", "10만원", None),
    "T-M09-2": ("brief", "억지로 넣지 않을게요", None),
    "T-M10-1": ("idea_mood", "따뜻한 국물", r"\d원"),
    "T-M10-2": ("idea_mood", "달지 않게", "호박죽"),
    "T-H01-3": ("list_menu_shop", "치킨", None),
    "T-H02-3": ("menu_pick", "스테이크", None),
    "T-H04-2": ("challenge_season", "제철이라서 보여 드린 것은 아니에요", None),
    "T-H04-3": ("list_home", None, "12kg"),
    "T-H05-3": ("shop_group", "넣지 않았어요", "대용량"),
    "T-H07-3": ("talk_group", "1인당 8,000원", None),
    "T-H07-4": ("list_two_use", "**단체용**", None),
    "T-H08-3": ("trend_snack", "억지로 넣지 않을게요", None),
    "T-H09-1": ("shopping", "밀키트", "주말에 밀키트"),
    "T-H09-2": ("list_kit_compare", "확인 필요", None),
    "T-H09-3": ("list_prep", "짐작해서 빼지는 않았고", None),
    "T-H10-4": ("list_menu_shop", "예산 8만원 이하", None),
    # 90차례
    "E01-2": ("meal_menu", "1명 · 국물 있게", None),
    "E03-2": ("meal_menu", "전자레인지만", "계란말이"),
    "E04-2": ("fcmp_sugar", "이름만으로는 정할 수 없어요", None),
    "E05-2": ("meal_menu", "2명 · 못 쓰는 것: 오븐", None),
    "E07-1": ("wide_gift", "친구 선물", None),
    "E07-2": ("wide_follow", "배송비까지 3만원 이하", None),
    "E08-1": ("shopping_hot", "검색이 크게 늘어난", "피부용"),
    "E10-2": ("idea_mood", "따뜻하게", None),
    "M01-3": ("course_plan", None, r"\d원"),
    "M02-2": ("list_add_on", None, None),
    "M02-3": ("list_real_meal", None, None),
    "M03-2": ("out_fixed", "**콩고물**", None),
    "M03-3": ("cond_one_line", "콩고물은 빼요", None),
    "M04-3": ("list_ends", "냉동 새우 물만두 370g", None),
    "M05-2": ("meal_menu", "미리 만들어 두기", "팬 하나"),
    "M05-3": ("meal_menu", "내일만 전날 준비 없이", None),
    "M06-2": ("list_made_here", "국내산으로 보지 않을게요", None),
    "M06-3": ("list_no_origin", "기본 추천에 넣지 않고", None),
    "M07-2": ("meal_menu", "2명", None),
    "M07-3": ("meal_compare", "하나만 고르면 스테이크", None),
    "M09-1": ("wide_gift", "두 분", None),
    "M09-3": ("wide_follow", "7만원 이하", None),
    "M10-1": ("shopping", "4인분", "소불고기"),
    "M10-2": ("list_chosen_take", "주문은 하지 않았어요", None),
    "M10-3": ("list_hold", "사지 않는 것", None),
    "H01-3": ("own_follow", None, r"\d원"),
    "H01-4": ("own_follow", "한 장씩의 무게", r"200\s*g|225"),
    "H02-1": ("fcmp_concept", "잼", r"\d원"),
    "H02-3": ("swap_amount", None, r"\d원"),
    "H02-4": ("swap_find", None, None),
    "H03-3": ("twhy_times", "300%", None),
    "H03-4": ("twhy_sum", None, "네 배"),
    "H04-4": ("challenge_facts", "정정할 부분", r"\d원"),
    "H05-3": ("cooking_tip", "**첫 번째 장**: 꺼냈음", "바로 소리"),
    "H05-4": ("cooking_tip", "팬에 있는 **두 번째 장**", "바로 소리"),
    "H06-2": ("dish_start", "2인분", None),
    "H06-3": ("dish_back", "12,000원", None),
    "H06-4": ("topics_list", "2인분 · 예산 미정", None),
    "H07-2": ("course_plan", "불 없이", r"\d원"),
    "H07-3": ("course_plan", "5명", None),
    "H07-4": ("course_meat", "냉장", r"양념\s*소|훈제"),
    "H08-2": ("talk_quote", "**591,000원**", None),
    "H08-3": ("talk_quote", "**649,500원**", None),
    "H08-4": ("talk_quote", "**17,000원까지**", None),
    "H09-2": ("talk_quote", "**2,490,000원**", None),
    "H09-3": ("talk_group", "승인하시기 전에는 대량 주문을 하지 않는", None),
    "H09-4": ("talk_sheet", "확인표", None),
    "H10-2": ("talk_quote", "**7박스, 42세트**", None),
    "H10-3": ("talk_quote", "**9박스, 54세트**", None),
    "H10-4": ("talk_quote", "차 2세트, 커피 2세트", None),
    # 한 번에 묻는 30개
    "S-E01-1": ("idea_rain_soup", None, r"kcal|\d원"),
    "S-E02-1": ("idea_quiet_snack", None, "뻥튀기"),
    "S-E03-1": ("idea_left", None, None),
    "S-E04-1": ("idea_light_night", None, "kcal"),
    "S-E05-1": ("idea_cake_drink", None, None),
    "S-E06-1": ("idea_fast_morning", None, None),
    "S-E07-1": ("idea_hot_food", None, "티라미수"),
    "S-E08-1": ("idea_fruit", None, None),
    "S-E09-1": ("idea_store_combo", None, None),
    "S-E10-1": ("idea_care_milk", "귀리 음료", None),
    "S-M01-1": ("idea_wine_finger", None, None),
    "S-M02-1": ("idea_care_nut_protein", "견과", r"\*\*[^*]*아몬드"),
    "S-M03-1": ("meal_menu", "에어프라이어", "팬 하나|냄비 하나"),
    "S-M04-1": ("idea_both_taste", None, None),
    "S-M05-1": ("idea_care_stomach", None, "김치찌개"),
    "S-M06-1": ("idea_use_all", "닭가슴살·양배추·토마토", None),
    "S-M07-1": ("idea_care_sugar_gift", None, r"\*\*[^*]*(?:한과|꿀|곶감)[^*]*\*\* —"),
    "S-M08-1": ("idea_wine_food", None, None),
    "S-M09-1": ("idea_vegan", None, None),
    "S-M10-1": ("idea_meal_prep", "보관", None),
    "S-H01-1": ("idea_crisp_light", None, None),
    "S-H02-1": ("idea_care_strict", None, None),
    "S-H03-1": ("idea_comfort", "술은 권해 드리지 않아서", None),
    "S-H04-1": ("idea_care_halal", None, None),
    "S-H05-1": ("idea_course", None, None),
    "S-H06-1": ("idea_week", None, None),
    "S-H07-1": ("idea_guest", None, None),
    "S-H08-1": ("idea_tight_budget", None, None),
    "S-H09-1": ("idea_care_padthai", None, None),
    "S-H10-1": ("idea_care_kidney", None, "김치찌개"),
}


def _scenes():
    for name in ("trend_30", "turns_90", "single_30"):
        yield from yaml.safe_load((HERE / f"{name}.yaml").read_text(encoding="utf-8"))["scenarios"]


SCENES = list(_scenes())


def test_every_want_has_a_turn():
    said = {f"{s['id']}-{n}" for s in SCENES for n in range(1, len(s["turns"]) + 1)}
    assert len(SCENES) == 90 and set(WANT) <= said


@pytest.mark.parametrize("sc", SCENES, ids=[s["id"] for s in SCENES])
def test_scene(sc, sqlite_db, monkeypatch, tmp_path):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    one = REPORT["items"][0]
    report = {**REPORT, "items": [{**one, "keyword": k} for k in NAMES]}  # 시험용 목록 — 숫자는 지어낸 값
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    w.s.trend_report = lambda: report
    w.s.recipe.resolver.provider = CATALOG
    plain = w.shop

    def shop(query, priority, session_id):
        for rx, items in SHELF:
            if re.search(rx, query):
                w.shop.calls.append(query)
                return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}
        return plain(query, priority, session_id)

    w.s.shopping = shop
    for n, t in enumerate(sc["turns"], 1):
        r = w.ask(t["say"])
        if want := WANT.get(f"{sc['id']}-{n}"):
            stage, has, no = want
            said = r["text"] + json.dumps(r.get("items") or [], ensure_ascii=False)
            where = f"{sc['id']}-{n} · {t['say']}"
            assert r["stage"] == stage, f"{where} {r['stage']} ≠ {stage} · {r['text'][:120]}"
            assert has is None or has in said, f"{where} '{has}' 없음 · {said[:400]}"
            assert no is None or not re.search(no, said), f"{where} '{no}' 있음 · {said[:600]}"
