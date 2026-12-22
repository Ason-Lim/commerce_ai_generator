"""측정기 (2026-12-22, PR 253 뒤) — 새로 받은 세 묶음을 새 대화에서 차례대로 말하고 답·상태·실행만 적는다. 앱 코드는 고치지 않는다.

앞 측정기(regression/flows_1221d)를 그대로 쓰고 세 가지만 더했다: 이번 묶음에 나오는 식품의 가짜 상품, 실제 급상승 리포트(읽기만),
운영 서버가 쓰는 요리 뜻 읽기·메뉴 짜기 AI(OpenAI). 저장은 모두 시험용 임시 폴더.
food_scenarios_v2.yaml 은 expect 가 {reply_example, must, must_not} 이라 채점하지 않고 그대로 옮겨 적는다 (뜻 채점은 따로 읽고 한다).
실행: HELDOUT_REAL_LLM=1 ADHOC_FILE=... ADHOC_OUT=... uv run pytest tests/dialog_eval/regression/flows_1222/measure_1222.py -q -s
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import dotenv_values

from tests.dialog_eval.regression.flows_1221d import measure_1221d as base
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import _ship

ROOT = Path(__file__).resolve().parents[4]
NEW = (
    (
        r"요거트|요구르트",
        [
            _cp("무가당 그릭요거트 플레인 450g", 8900, 1101),
            _cp("그릭요거트 딸기맛 100g 8개", 11900, 1102),
            _cp("업소용 그릭요거트 플레인 2kg", 19900, 1103),
            _cp("설탕무첨가 그릭요거트 500g", 9900, 1104),
        ],
    ),
    (
        r"땅콩버터|피넛버터",
        [
            _cp("무가당 땅콩버터 100% 땅콩 300g", 8900, 1111),
            _cp("100% 땅콩버터 크런치 무설탕 500g", 12900, 1112),
            _cp("달콤한 땅콩버터 스프레드 340g", 5900, 1113),
            _cp("업소용 땅콩버터 3kg", 25900, 1114),
        ],
    ),
    (r"크림치즈", [_cp("크림치즈 200g", 4900, 1115)]),
    (r"버터", [_cp("무염버터 450g", 9900, 1116), _cp("버터 나이프", 5900, 1117)]),
    (
        r"떡국|사골",
        [_cp("떡국떡 1kg", 5900, 1121), _cp("사골곰탕 육수 500g 5개", 9900, 1122)],
    ),
    (
        r"모둠전|동그랑땡|부침개|(?:^|\s)전(?:$|\s)|명절|차례|제수",
        [
            _cp("냉동 모둠전 5종 800g", 17900, 1123),
            _cp("동그랑땡 1kg 냉동", 9900, 1124),
            _cp("해물동태전 500g", 8900, 1125),
        ],
    ),
    (r"잡채|갈비", [_cp("잡채 밀키트 2인분", 9900, 1126), _cp("LA갈비 양념 1kg 냉동", 35900, 1127)]),
    (
        r"크리스마스|케이크",
        [_cp("크리스마스 딸기 케이크 2호 냉동", 27900, 1131), _cp("케이크 상자 10개", 8900, 1132)],
    ),
    (
        r"스테이크 ?밀키트|파스타 ?밀키트",
        [_cp("찹스테이크 밀키트 2인분", 16900, 1133), _cp("토마토 파스타 밀키트 2인분", 9900, 1134)],
    ),
    (r"치킨", [_cp("냉동 순살치킨 1kg 에어프라이어", 13900, 1135)]),
    (
        r"국물|순두부|부대찌개|밀키트",
        [
            _cp("부대찌개 밀키트 2인분 냉장", 12900, 1141),
            _cp("순두부찌개 밀키트 2인분", 9900, 1142),
            _cp("매운 해물탕 밀키트 3인분", 19900, 1143),
            _ship("소불고기 밀키트 고기 채소 포함 2인분", 13900, 1144, 3000),
            _cp("부대찌개 소스 1kg", 8900, 1145),
        ],
    ),
    (r"수프|스프(?!레드)", [_cp("양송이 수프 160g 전자레인지", 2900, 1151), _cp("수프 볼 그릇 2개", 9900, 1152)]),
    (
        r"감자칩|스낵|과자",
        [_cp("감자칩 오리지널 짭짤한 110g", 2900, 1161), _cp("김부각 바삭한 50g 5봉", 9900, 1162)],
    ),
    (r"김부각|프레첼", [_cp("김부각 바삭한 50g 5봉", 9900, 1162), _cp("프레첼 짭짤한 300g", 5900, 1163)]),
    (
        r"단백질|훈제란|훈제 ?계란|두부바|소시지",
        [
            _cp("훈제란 20구", 9900, 1171),
            _cp("닭가슴살 소시지 100g 10개", 15900, 1172),
            _cp("두부바 90g 10개", 14900, 1173),
        ],
    ),
    (r"식혜|수정과", [_cp("전통 식혜 1.5L 2개", 9900, 1181)]),
    (r"주먹밥|볶음밥|혼밥", [_cp("냉동 볶음밥 210g 5개", 14900, 1182), _cp("냉동 주먹밥 100g 10개", 12900, 1183)]),
)


def _recipe_readers(main, svc) -> None:
    """운영 서버가 요리 쪽에 붙이는 짧은 AI — OpenAI 로만, 다른 AI 로 넘어가지 않게."""
    from app.services.nlu.llm_client import LLMClient
    from app.services.recipe_chat import intent, menu_plan

    env = {**os.environ, **dotenv_values(ROOT / ".env"), "CUSTOMER_LLM_PROVIDER": "openai"}

    def make(prompt, task, temp):
        c = LLMClient(prompt, provider="deepseek", env=env, timeout=40.0, task=task, thinking=False)
        c.fallback = None
        assert c.provider == "openai", f"{task}: {c.provider}"

        def ask(text):
            main.calls += 1
            try:
                return c.chat_json(text, temperature=temp)
            except Exception as e:
                main.errors.append(f"{task}:{type(e).__name__}")
                raise

        return ask

    svc.recipe.intent_reader = make(intent.INTENT_PROMPT, "chat_intent", 0)
    svc.recipe.shop_terms = make(intent.SHOP_TERMS_PROMPT, "shop_terms", 0)
    svc.recipe.menu_picker = make(menu_plan.MENU_PROMPT, "menu_plan", 0.2)


def test_adhoc(sqlite_db, monkeypatch):
    report = json.loads((ROOT / "var/trends/surge_2026-12-22.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(base, "SHELF", NEW + base.SHELF)
    monkeypatch.setattr(base, "REPORT", report)
    made = {}
    reader_cls, world_cls = base._RealReader, base.World

    def reader():
        made["r"] = reader_cls()
        return made["r"]

    def world(db):
        w = world_cls(db)
        if made.get("r"):
            _recipe_readers(made["r"], w.s)
        return w

    monkeypatch.setattr(base, "_RealReader", reader)
    monkeypatch.setattr(base, "World", world)
    base.test_adhoc(sqlite_db, monkeypatch)
