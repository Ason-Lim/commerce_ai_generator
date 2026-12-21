"""측정기 (2026-12-21 밤, PR 248 뒤) — 새로 받은 세 묶음을 새 대화에서 차례대로 말하고 답·상태·실행만 적는다. 앱 코드는 고치지 않는다.

앞 측정기(ai_1221c)와 다른 점: 식품 지식 답·분야 판단 해석기도 OpenAI 로 붙였고, 가짜 상품 목록을 이번 묶음의 식품만큼 넓혔다.
저장은 모두 시험용 임시 폴더(tests/conftest.py). 묶음 맨 위의 start 는 장면마다 먼저 말한다 (NO_START=1 이면 뺀다).
실행: HELDOUT_REAL_LLM=1 ADHOC_FILE=... ADHOC_OUT=... uv run pytest tests/dialog_eval/regression/flows_1221d/measure_1221d.py -q -s
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import yaml
from dotenv import dotenv_values

from app.services.recipe_chat.catalog_store import StaticCatalog, load_json
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.test_heldout import _RealReader
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS, _ship

# 실제 리포트에는 늘 있는 칸(blog·rank_trend)을 빈 채로 둔다 — 없으면 '요즘 뜨는 식품'에서 가짜 자료 때문에 멈춘다
REPORT = {
    "generated_at": "2026-12-21T06:00:00+09:00",
    "data_until": "2026-12-20",
    "items": [
        {
            "keyword": "홍화씨오일",
            "status": "surging",
            "ratio_recent": 10.71,
            "onset": "2026-12-02",
            "blog": {},
            "rank_trend": {},
            "google": {},
            "cross": {"agree": [], "checked": []},
            "ask": "",
            "series": [{"date": "2026-12-19", "value": 60.0}, {"date": "2026-12-20", "value": 96.0}],
        }
    ],
}
OIL = [
    _cp("홍화씨유 300ml 3개, 3개, 300ml", 37600, 801),
    _cp("바른정성 국내 냉압착 제조 홍화씨오일 100%", 20800, 802),
    _cp("뼈에좋은 국산 저온압착 홍화씨유 홍화씨 기름 오일, 180ml, 5개", 112660, 803),
    _cp("국산 냉압착 홍화씨오일 180ml, 1개", 19800, 804),
]
SPREAD = [
    _cp("피스타치오 스프레드 200g", 9900, 821),
    _cp("아몬드 스프레드 250g 무가당", 8500, 822),
    _cp("땅콩 스프레드 1kg 대용량", 11900, 823),
]
HERE = Path(__file__).resolve().parent
CATALOG = StaticCatalog(load_json(HERE.parents[3] / "var/recipes/recipes.json"))


SHELF_BASE = (
    (r"홍화씨", OIL),
    (
        r"팬케이크|핫케이크",
        [
            _ship("냉동 미니 팬케이크 20개입 데워먹는", 8900, 901, 3000),
            _cp("핫케이크 믹스 1kg", 4500, 902),
            _cp("팬케이크 메이플시럽 세트", 14900, 903),
        ],
    ),
    (r"피스타치오", [_cp("피스타치오 스프레드 200g", 9900, 821), _cp("볶음 피스타치오 500g 통견과", 15900, 904)]),
    (r"스프레드", SPREAD),
    (
        r"딸기잼|잼",
        [
            _cp("딸기잼 500g", 5900, 905),
            _cp("저당 딸기잼 280g", 6900, 811),
            _cp("잼 유리병 공병 200ml 10개", 7900, 813),
        ],
    ),
    (r"화과자", [_cp("화과자 선물세트 12구", 18900, 906), _cp("냉동 화과자 10개입", 13900, 907)]),
    (
        r"채끝|스테이크|등심|부채살|소고기",
        [
            _cp("한우 채끝 스테이크 200g 2팩 냉장", 39800, 831),
            _cp("호주산 채끝살 구이용 450g", 21900, 834),
            _cp("미국산 등심 스테이크 500g 두께 2.5cm", 18900, 832),
            _cp("업소용 냉동 등심 2kg", 45900, 833),
        ],
    ),
    (
        r"밀키트|전골|찌개|부대",
        [
            _cp("국내산 한돈 김치찌개 밀키트 2인분 냉장", 13900, 911),
            _cp("소고기 밀푀유나베 밀키트 3~4인분", 24900, 912),
            _cp("해물탕 밀키트 2인분", 15900, 913),
            _cp("부대찌개 소스 1kg", 8900, 914),
        ],
    ),
    (
        r"간편식|도시락|덮밥|컵밥|즉석|죽",
        [
            _cp("전자레인지용 제육덮밥 도시락 300g 1개", 4900, 921),
            _cp("컵밥 김치참치 뜨거운물 조리 10개", 21900, 922),
            _cp("냉동 볶음밥 210g 전자레인지", 3500, 923),
            _cp("소고기죽 285g 바로 먹는", 3900, 924),
        ],
    ),
    (
        r"쿠키",
        [
            _ship("버터쿠키 개별포장 20개입", 15900, 931, 3000),
            _cp("초코칩 쿠키 18개입", 12900, 932),
            _ship("쫀득쿠키 6개입", 9800, 933, 0),
        ],
    ),
    (r"약과", [_ship("찹쌀약과 개별포장 20개입", 17900, 934, 0), _cp("미니약과 1kg 대용량 박스", 9900, 935)]),
    (r"젤리", [_ship("과일젤리 개별포장 24개입", 11900, 936, 3000)]),
    (r"떡|인절미", [_ship("쫄깃한 찹쌀떡 개별포장 18개입", 16900, 937, 3000), _cp("콩고물 인절미 500g", 7900, 938)]),
    (r"크래커|비스킷", [_cp("바삭한 크래커 20입", 8900, 939)]),
    (
        r"샌드위치|베이글|식빵|빵",
        [_cp("냉동 치즈 베이글 샌드위치 5개입", 13900, 941), _cp("통밀 식빵 420g", 3900, 942)],
    ),
    (r"부침가루", [_cp("부침가루 1kg", 2900, 951)]),
    (
        r"올리브오일|올리브유",
        [_cp("엑스트라버진 올리브유 500ml", 15900, 961), _cp("올리브오일 유리 오일병 디스펜서", 9900, 962)],
    ),
    (r"아보카도", [_cp("아보카도 오일 500ml", 14900, 963)]),
)
SHELF = (
    (r"양갱", [_ship("수제 양갱 선물세트 12구", 24900, 1001, 3000), _cp("팥양갱 50g 10개", 8900, 1002)]),
    (
        r"떡|인절미|전통 ?간식",
        [
            _ship("전통 떡 선물세트 꿀떡 인절미 24구", 28900, 1003, 0),
            _cp("견과 강정 선물세트", 25900, 1004),
            _cp("쫄깃한 찹쌀떡 18개입", 16900, 937),
        ],
    ),
    (r"한과|유과|강정", [_cp("한과 유과 선물세트 800g", 27900, 1005), _cp("찹쌀유과 300g", 7900, 1006)]),
    (
        r"전골|샤브",
        [
            _cp("소고기 버섯전골 밀키트 4인분", 32900, 1011),
            _ship("밀푀유나베 밀키트 2인분", 17900, 1012, 3000),
            _cp("전골 육수 소스 500g", 5900, 1013),
        ],
    ),
    (
        r"캠핑|어묵탕|감바스",
        [_cp("어묵탕 밀키트 4인분 냉장", 18900, 1014), _cp("냉동 감바스 밀키트 2인분", 13900, 1015)],
    ),
    (
        r"무말랭이|명이|장아찌|쌈무|무쌈|파채|곁들임",
        [
            _cp("명이나물 장아찌 500g", 13900, 1021),
            _cp("무말랭이 무침 500g 멸치액젓", 8900, 1022),
            _cp("쌈무 350g 3개", 5900, 1023),
        ],
    ),
    (r"김치|겉절이", [_cp("보쌈김치 1kg 새우젓", 15900, 1024), _cp("겉절이 1kg", 13900, 1025)]),
    (r"수육|보쌈", [_cp("국내산 돼지 앞다리 수육용 1kg", 15900, 1026), _cp("즉석 보쌈 수육 500g", 18900, 1027)]),
    (r"제육|돼지", [_cp("양념 제육볶음 600g", 11900, 1028), _cp("한돈 앞다리살 불고기용 600g", 9900, 1029)]),
    (r"반찬|밑반찬", [_cp("밑반찬 세트 5종 진미채 콩자반", 19900, 1031), _cp("깻잎장아찌 300g", 6900, 1032)]),
    (r"참치", [_cp("참치캔 100g 10개", 19900, 1033)]),
    (r"어묵", [_cp("사각어묵 300g 3개", 7900, 1034)]),
    (r"스팸|햄", [_cp("스팸 200g 6개", 21900, 1035)]),
    (r"조미김|도시락 ?김|^김$", [_cp("도시락김 5g 16봉", 6900, 1036)]),
    (r"계란|달걀", [_cp("무항생제 대란 30구", 8900, 1037)]),
    (r"두부", [_cp("국산콩 두부 300g 2모", 4900, 1038)]),
    (r"닭가슴살|닭", [_cp("냉장 닭가슴살 1kg", 9900, 1039)]),
    (
        r"컵누들|파스타|국수|샐러드",
        [
            _cp("컵누들 37.8g 15개", 15900, 1041),
            _cp("냉장 토마토 파스타 2인분 팬조리", 8900, 1042),
            _cp("파스타 소스 600g", 4900, 1043),
        ],
    ),
    (r"통조림|프로틴|시리얼|그래놀라", [_cp("그래놀라 500g", 8900, 1044), _cp("프로틴바 50g 12개", 17900, 1045)]),
    (r"절임배추|배추", [_cp("해남 절임배추 20kg", 45900, 1051)]),
    (r"젓갈|액젓|새우젓", [_cp("새우젓 500g", 9900, 1052)]),
    *SHELF_BASE,
)


def _others(main) -> dict:
    """운영 서버가 함께 쓰는 나머지 짧은 해석기(이어지는 말·유행·맞히기·상품 낱말) — 모두 OpenAI 로만, 저장 없이."""
    from dotenv import dotenv_values

    from app.services.chat import follow_ai, guess_talk, trend_read
    from app.services.chat.service import SHOP_KEYWORD_PROMPT
    from app.services.nlu.llm_client import LLMClient

    env = {
        **os.environ,
        **dotenv_values(Path(__file__).resolve().parents[4] / ".env"),
        "CUSTOMER_LLM_PROVIDER": "openai",
    }

    def make(prompt, task):
        c = LLMClient(prompt, provider="deepseek", env=env, timeout=20.0, task=task, thinking=False)
        c.fallback = None
        assert c.provider == "openai", c.provider

        def ask(text):
            main.calls += 1
            try:
                return c.chat_json(text, temperature=0)
            except Exception as e:
                main.errors.append(f"{task}:{type(e).__name__}")
                raise

        return ask

    return {
        "follow_reader": make(follow_ai.PROMPT, "follow_read"),
        "trend_reader": make(trend_read.PROMPT, "trend_read"),
        "guess_reader": make(guess_talk.PROMPT, "guess_read"),
        "keyword_extractor": make(SHOP_KEYWORD_PROMPT, "shop_keyword"),
    }


KEEP = (
    "mode",
    "topic_now",
    "topic_conds",
    "buy_conds",
    "servings",
    "recipe_facts",
    "recipe_id",
    "dish_ctx",
    "check_label",
    "pending",
)


def _state(st: dict) -> dict:
    out = {k: st[k] for k in KEEP if st.get(k)}
    if (ts := st.get("tsnack")) and ts.get("conds"):
        out["snack"] = ts["conds"]
    if b := st.get("brief"):
        out["brief"] = {
            k: v for k, v in b.items() if k not in ("cards", "picks", "seen", "shown", "pool", "rows") and v
        }
    for k in ("twhy", "fcmp"):
        if st.get(k):
            out[k] = {a: b for a, b in st[k].items() if a in ("kw", "a", "b", "use", "quiet", "found")}
    return out


def _more(main) -> dict:
    """운영 서버가 쓰는 식품 지식 답·분야 판단도 OpenAI 로만 (결과 저장은 시험용 임시 파일)."""
    from app.services.chat import domain, food_tips
    from app.services.nlu.llm_client import LLMClient

    env = {
        **os.environ,
        **dotenv_values(Path(__file__).resolve().parents[4] / ".env"),
        "CUSTOMER_LLM_PROVIDER": "openai",
    }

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

    return {
        "food_tips": make(food_tips.PROMPT, "food_knowledge", 0.2),
        "domain_reader": make(domain.AI_PROMPT, "cs_domain", 0),
    }


def test_adhoc(sqlite_db, monkeypatch):
    data = yaml.safe_load(Path(os.environ["ADHOC_FILE"]).read_text(encoding="utf-8"))
    reader = _RealReader() if os.environ.get("HELDOUT_REAL_LLM") == "1" else None
    extra = {**_others(reader), **_more(reader)} if reader else {}
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    rows = []
    for sc in data.get("scenarios") or data["sets"]:
        w = World(sqlite_db)
        w.s.trend_snack_foods = lambda: FOODS
        w.s.trend_report = lambda: REPORT
        w.s.recipe.resolver.provider = CATALOG
        w.s.meaning_reader = reader
        for name, fn in extra.items():
            setattr(w.s, name, fn)
        plain = type(w.shop).__call__

        def shop(query, priority, session_id, _w=w, _plain=plain):
            for rx, items in SHELF:
                if re.search(rx, query):
                    _w.shop.calls.append(query)
                    return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}
            return _plain(_w.shop, query, priority, session_id)

        w.s.shopping = shop
        sid = sc.get("id") or sc["name"]
        turns = list(sc["turns"])
        start = sc.get("start") or data.get("start")
        if start and os.environ.get("NO_START") != "1":
            turns.insert(0, {"say": start, "start": True})
        n = 0
        for t in turns:
            n += not t.get("start")
            row = {
                "id": f"{sid}-{n}",
                "say": t["say"],
                "expect": {k: v for k, v in t.items() if k not in ("say", "id")},
            }
            try:
                r = w.ask(t["say"])
            except Exception as e:  # noqa: BLE001 — 답을 못 낸 것도 결과다
                rows.append({**row, "stage": f"ERROR {type(e).__name__}: {e}"})
                continue
            st = w.s._load(w.sid)[0]
            state = _state(st)
            if st.get("meal"):
                state["meal"] = st["meal"]
            rows.append(
                {
                    **row,
                    "stage": r["stage"],
                    "queries": r["queries"],
                    "conds": r["conds"],
                    "text": r["text"],
                    "state": state,
                    "items": [f"{i['rank']}. {i['title']} {i['price']}" for i in r["items"]],
                }
            )
    Path(os.environ["ADHOC_OUT"]).write_text(
        json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    if reader:
        print(f"\nAI 호출 {reader.calls} · 오류 {len(reader.errors)} {reader.errors}")
        assert reader.calls and not reader.errors
