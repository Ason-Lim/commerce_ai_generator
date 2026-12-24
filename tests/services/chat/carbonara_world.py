"""레시피를 이어서 묻는 대화(홈파티 메뉴 → 까르보나라 → 치즈 차이)를 가짜 자료로 돌리는 도우미 (2026-12-24)."""

from __future__ import annotations

import sqlite3

from tests.services.chat import test_recipe_discover as RD
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

CARBONARA = {
    "title": "까르보나라",
    "summary": "계란 노른자와 치즈를 면의 남은 열로 섞어 만드는 파스타입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "스파게티 면", "amount": "200g"},
        {"name": "계란 노른자", "amount": "3개"},
        {"name": "페코리노 로마노", "amount": "50g"},
        {"name": "베이컨", "amount": "100g"},
        {"name": "후추", "amount": "약간"},
        {"name": "소금", "amount": "1작은술"},
    ],
    "steps": [
        "볼에 계란 노른자와 간 페코리노 로마노, 후추를 넣고 섞어 주세요.",
        "프라이팬에 베이컨을 넣고 중약불에서 7~10분 볶아 기름을 내 주세요.",
        "냄비에 물과 소금을 넣고 끓여 스파게티 면을 8분 삶고 면수를 한 컵 남겨 주세요.",
        "프라이팬의 불을 끄고 스파게티 면을 넣어 베이컨 기름과 섞어 주세요.",
        "불을 끈 상태에서 계란 노른자 섞은 것을 넣고 면수를 조금씩 부어 농도를 맞춰 주세요.",
        "그릇에 담고 후추를 뿌려 바로 드세요.",
    ],
    "tools": ["볼", "프라이팬", "냄비", "그릇"],
    "tips": ["불을 끄고 섞어야 계란이 덩어리지지 않아요."],
}


class Shop:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        return {"items": [_cp(f"{query} 200g", 9900, 901), _cp(f"{query} 500g", 15900, 902)], "summary": "ok"}


def service(db, **kw):
    from app.services.chat.service import ChatService
    from app.services.recipe_chat import ai_recipe as AI
    from app.services.recipe_chat.service import RecipeChat

    raw = sqlite3.connect(db.path)
    raw.executescript(
        "CREATE TABLE IF NOT EXISTS recipe_easy_view (recipe_id TEXT, content_hash TEXT, prompt_version TEXT, "
        "view_json TEXT, model TEXT, UNIQUE(recipe_id, content_hash, prompt_version));"
    )
    raw.close()

    def identify(_t):
        return {
            "known": True,
            "what": "계란과 치즈로 만드는 파스타",
            "core_ingredients": ["스파게티 면", "계란"],
            "method": "삶아 섞기",
        }

    ai = AI.AiRecipes(lambda _t: CARBONARA, db=db, statement_factory=str, model="test-model", identifier=identify)
    chat = RecipeChat(statement_factory=str, catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)), ai_recipes=ai)
    shop = Shop()
    return ChatService(db, shopping=shop, recipe_chat=chat, **kw), shop
