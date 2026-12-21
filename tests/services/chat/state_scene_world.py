"""2026-12-21 사용자 PDF 연속 대화(간식·홍화씨오일·스테이크·주제 전환)를 가짜 자료로 다시 돌리는 도우미."""

from __future__ import annotations

import re
import sqlite3

from tests.services.chat import test_recipe_discover as RD
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

STEAK = {
    "title": "기본 팬 스테이크",
    "summary": "소고기 등심을 센 불에 굽고 마늘 버터 향을 입혀 완성하는 기본 스테이크입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "소고기 등심", "amount": "300g"},
        {"name": "굵은소금", "amount": "1작은술"},
        {"name": "후추", "amount": "약간"},
        {"name": "식용유", "amount": "1큰술"},
        {"name": "버터", "amount": "20g"},
        {"name": "마늘", "amount": "3쪽"},
        {"name": "로즈메리(선택)", "amount": "약간"},
    ],
    "steps": [
        "두께 2~3cm의 소고기 등심을 꺼내 키친타월로 물기를 닦아 주세요.",
        "마늘을 칼로 으깨고 굵은소금과 후추를 고기에 뿌려 주세요.",
        "프라이팬을 센 불에서 1~2분 달군 뒤 식용유를 두르고 고기를 올려 주세요.",
        "2~3분 구워 갈색이 되면 집게로 뒤집어 반대쪽도 2~3분 구워 주세요.",
        "중약불로 줄이고 버터, 마늘, 로즈메리(선택)를 넣어 2~3분 더 구워 주세요.",
        "식품용 온도계로 중심 온도가 63℃ 이상인지 확인해 주세요.",
        "도마에 옮겨 5분간 두었다가 칼로 썰어 주세요.",
    ],
    "tools": ["프라이팬", "집게", "키친타월", "도마", "칼", "식품용 온도계"],
    "tips": [],
}
SNACKS = {
    "젤리": [_cp("비달 레옹 사우어 비타민C 파인애플 젤리, 12개, 80g", 9900, 901)],
    "약과": [_cp("맛의고수 이게약과지 호박약과 10p", 4190, 902), _cp("삼립 미니약과", 7600, 903)],
    "인절미": [_cp("서울마님 콩고물 인절미 (냉동)", 7360, 904)],
}
OIL = [_cp("홍화씨 오일 100% 유기농 냉압착 스틱", 14900, 911), _cp("홍화씨유 300ml 3개", 37600, 912)]


class Shop:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, query, priority, session_id):
        self.calls.append(query)
        for k, items in SNACKS.items():
            if k in query:
                return {"items": [dict(x) for x in items], "summary": "ok"}
        return {"items": [dict(x) for x in OIL] if "홍화씨" in query else [], "summary": "ok"}


def service(db, meaning_reader=None):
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
        return {"known": True, "what": "팬에 구운 소고기", "core_ingredients": ["소고기"], "method": "팬에 굽기"}

    disc = RD.D.Discovery(
        RD.D.NaverSearch("id", "secret", http_get=RD.FakeNaver({"blog": []})), RD.fake_llm, now=lambda: RD.NOW
    )
    ai = AI.AiRecipes(lambda _t: STEAK, db=db, statement_factory=str, model="test-model", identifier=identify)
    chat = RecipeChat(
        statement_factory=str,
        catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)),
        discovery=disc,
        ai_recipes=ai,
    )
    shop = Shop()
    s = ChatService(db, shopping=shop, recipe_chat=chat)
    s.meaning_reader = meaning_reader
    s.trend_report = lambda: {
        "items": [],
        "generated_at": "2026-12-21T06:00:00+09:00",
        "data_until": "2026-12-20",
    }
    return s, shop


class Talk:
    """한 대화 — 차례마다 (답, 새 검색 수, 저장된 상태)를 준다."""

    def __init__(self, db, **kw):
        self.s, self.shop = service(db, **kw)
        self.sid = None

    def say(self, text: str) -> dict:
        n = len(self.shop.calls)
        r = self.s.handle(self.sid, message=text)
        self.sid = r["session_id"]
        return {
            "stage": r["stage"],
            "text": words(r["blocks"]),
            "blocks": r["blocks"],
            "calls": self.shop.calls[n:],
            "products": [i["title"] for b in r["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]],
        }

    @property
    def state(self) -> dict:
        return self.s._load(self.sid)[0]

    @property
    def stock(self) -> dict:
        return self.s.recipe.stock_view(self.state, "recipe:" + self.sid, self.s.db) or {}


def words(blocks) -> str:
    out = []
    for b in blocks:
        d = b.get("data") or {}
        if b["type"] == "chips":
            continue
        out.append(d.get("md") or d.get("text") or "")
        if b["type"] == "conditions":
            out += [str(x) for x in d.get("items") or []]
    return re.sub(r"\*\*", "", "\n".join(x for x in out if x))
