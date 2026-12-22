"""처음 보는 문장이던 이어지는 대화 14장면(2026-12-21) — 고친 뒤의 고정 회귀. AI 없이 규칙만으로 답한다.

장면마다 새 대화에서 차례대로 이어 말하고, 간 곳(stage)·기억한 조건·실행·답변의 최소한만 본다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from app.services.chat import search_gate
from app.services.recipe_chat.catalog_store import StaticCatalog, load_json
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

HERE = Path(__file__).parent
CATALOG = StaticCatalog(load_json(HERE.parents[3] / "var/recipes/recipes.json"))
KIND = {
    "trend": r"trend_snack|shopping_hot|cat_list",
    "taste": r"trend_snack|snack|shopping|brief|item_taste",
    "budget": r"trend_snack|shopping|brief|follow_budget|buy_|price_|budget",
    "strict": r"trend_snack|brief|talk_|cond_|item_strict",
    "summary": r"summary|cond_|consult|conds",
    "unsure": r"unsure|card_question|consult",
    "other": r"trend_snack",
    "compare": r"fcmp|explain|compare|twhy_oil",
    "recommend": r"shopping|trend_snack|brief|fcmp_find|snack|dish|buy_|recipe_where",
    "shop": r"shopping|brief|buy_",
    "trend_reason": r"twhy_why|cat_why_up",
    "health": r"domain_health|twhy_health",
    "knowledge": r"twhy_(?:health|storage)",
    "attribute": r"item_(?:oil|big)|follow|card_question|sort",
    "pick_one": r"pick|item_best|consult",
    "recipe": r"recipe|cook|dish",
    "multi": r"twhy|cat_why_up|fcmp|shopping|brief",
    "find": r"twhy_find|shopping|brief",
    "put_off": r"told_later",
    "how_much": r"topics_how_much",
    "topics": r"topics_list",
    "serve": r"item_frame",
    "dish_back": r"dish_back",
}
FOODS_HERE = re.compile(
    r"^(?:(?:국산 (?:냉압착 )?)?홍화씨 ?오일|홍화씨유|잼|스프레드|고소한 스프레드|저당 (?:과일 )?잼|스테이크용 소고기)$"
)
CLAIM = re.compile(r"콜레스테롤|혈당|염증|골밀도|관절|뼈에|혈관|심혈관|당뇨에|항산화")
REPORT = {
    "generated_at": "2026-12-21T06:00:00+09:00",
    "data_until": "2026-12-20",
    "items": [{"keyword": "홍화씨오일", "status": "surging", "ratio_recent": 10.71, "onset": "2026-12-02"}],
}
OIL = [
    _cp("홍화씨유 300ml 3개, 3개, 300ml", 37600, 801),
    _cp("바른정성 국내 냉압착 제조 홍화씨오일 100%", 20800, 802),
    _cp("국산 저온압착 홍화씨유 홍화씨 기름 오일, 180ml, 5개", 112660, 803),
    _cp("국산 냉압착 홍화씨오일 180ml, 1개", 19800, 804),
]
JAM = [
    _cp("저당 딸기잼 280g", 6900, 811),
    _cp("로우슈가 블루베리잼 300g", 8900, 812),
    _cp("잼 유리병 공병 200ml 10개", 7900, 813),
    _cp("사과 5kg 잼용 생과일", 19900, 814),
]
SPREAD = [
    _cp("피스타치오 스프레드 200g", 9900, 821),
    _cp("아몬드 스프레드 250g 무가당", 8500, 822),
    _cp("땅콩 스프레드 1kg 대용량", 11900, 823),
]
BEEF = [
    _cp("한우 채끝 스테이크 200g 2팩 냉장", 39800, 831),
    _cp("미국산 등심 스테이크 500g 두께 2.5cm", 18900, 832),
    _cp("업소용 냉동 등심 2kg", 45900, 833),
]
SHELF = ((r"홍화씨", OIL), (r"스프레드", SPREAD), (r"잼", JAM), (r"스테이크|채끝|등심|소고기", BEEF))
SCENES = [
    pytest.param(sc, id=f"{p.stem}-{sc['id']}")
    for p in sorted(HERE.glob("*.yaml"))
    for sc in yaml.safe_load(p.read_text(encoding="utf-8"))["scenes"]
]


def _flat(d, out):
    """상태 어디에 있든 취향·예산을 모은다 (간식 조건·구매 조건·요청서가 칸을 따로 쓴다)."""
    if isinstance(d, dict):
        for k, v in d.items():
            if k in ("want", "avoid") and isinstance(v, list):
                out.setdefault(k, set()).update(x for x in v if isinstance(x, str))
            elif k in ("cap", "budget", "total", "max") and v:
                out.setdefault("cap", set()).add(json.dumps(v, ensure_ascii=False, default=str).replace(",", ""))
            elif k == "strict" and v:
                out["strict"] = True
            _flat(v, out)
    return out


def _wrong(t: dict, r: dict, got: dict, prev: list[str]) -> list[str]:
    said = r["text"] + " " + " ".join(map(str, r["conds"]))
    names = [i["title"] for i in r["items"]]
    cap = t.get("cap")
    money = [str(cap)] + ([f"{cap // 10000}만원"] if cap and cap % 10000 == 0 else [])
    if cap and cap > 10000 and cap % 10000 and cap % 1000 == 0:
        money.append(f"{cap // 10000}만 {cap % 10000 // 1000}천원")
    checks = {
        "간 곳": bool(re.search(KIND[t["expect"]], r["stage"])),
        "취향": all(set(t.get(k) or []) <= got.get(k, set()) for k in ("want", "avoid")),
        "예산": not cap or any(m in x for x in got.get("cap", ()) for m in money),
        "엄격": not t.get("strict") or bool(got.get("strict")),
        "검색 안 함": not (t.get("no_search") and r["queries"]),
        "카드 없음": not (t.get("no_items") and names),
        "검색어": all(any(k in q for q in r["queries"]) for k in t.get("must_query") or []),
        "검색어 오염": not any(k in q for q in r["queries"] for k in t.get("must_not_query") or []),
        "제외": not any(k in x for x in names for k in t.get("must_exclude") or []),
        "가격": not t.get("max_price") or all((i["price"] or 0) <= t["max_price"] for i in r["items"]),
        "대상": not t.get("topic") or t["topic"] in said + " ".join(names + r["queries"]),
        "중복 없음": not (t.get("no_repeat") and set(prev) & set(names)),
        "할 말": all(x in said for x in t.get("must_say") or []),
        "금지 말": not any(x in said for x in t.get("must_not_say") or []),
        "효능 단정": not CLAIM.search(said),
        "식품 아닌 말 검색": not any(
            not FOODS_HERE.match(q) and (search_gate.after(q) or not search_gate.known_food(q)) for q in r["queries"]
        ),
    }
    return [k for k, ok in checks.items() if not ok]


@pytest.mark.parametrize("sc", SCENES)
def test_flow(sqlite_db, monkeypatch, sc):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    w.s.trend_report = lambda: REPORT
    w.s.recipe.resolver.provider = CATALOG
    plain = type(w.shop).__call__

    def shop(query, priority, session_id):
        if query not in w.shop.table:
            for rx, items in SHELF:
                if re.search(rx, query):
                    w.shop.calls.append(query)
                    return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}
        return plain(w.shop, query, priority, session_id)

    w.s.shopping = shop
    if sc.get("start"):
        w.ask(sc["start"])
    prev: list[str] = []
    wrong = []
    for t in sc["turns"]:
        r = w.ask(t["say"])
        st = w.s._load(w.sid)[0]
        got = _flat({k: st.get(k) for k in ("tsnack", "buy_conds", "brief")}, {})
        if not t.get("later") and (bad := _wrong(t, r, got, prev)):
            wrong.append((t["say"], r["stage"], bad, r["queries"]))
        prev = [i["title"] for i in r["items"]] or prev
    assert not wrong, wrong
