"""2026-12-10 사용자 PDF('냉동블루베리 2만원 안쪽으로 추천해 줘' → '블루베리 활용한 샐러드를 소개해 주세요' →
'샐러드 AI 제안 레시피를 만들기 전에… 생굴 샐러드인가요, 해산물 샐러드인가요?') + GPT 검토.

원인: 요리 이름이 '샐러드'만 남아(기준 재료 블루베리를 잃음) AI 확인 단계가 '샐러드' 공개 레시피(석화 샐러드)를 근거로
관련 없는 질문을 만들었고, 레시피가 없는 턴에 '위 추천 레시피와 …' 공공 레시피 참고(스트로베리 샐러드)가 붙었다.
검수 다섯 가지: ① 블루베리 기준 유지 ② 무관한 질문 차단 ③ 메뉴 번호와 상품 번호 분리 ④ 예산 범위 유지 ⑤ 메뉴 제안 ≠ 구매·보유.
"""

from __future__ import annotations

import json

import pytest

from app.services.recipe_chat import dish_ideas
from tests.services.chat import test_recipe_discover as RD
from tests.services.chat.test_la_galbi_2026_12_09 import ByQuery

DRAFT = {"title": "블루베리 리코타 샐러드", "summary": "잎채소에 블루베리와 리코타 치즈를 올린 샐러드", "servings": "1인분",
         "ingredients": [{"name": "잎채소", "amount": "50g"}, {"name": "냉동 블루베리", "amount": "50g"},
                         {"name": "리코타 치즈", "amount": "40g"}, {"name": "올리브유", "amount": "1큰술"}, {"name": "꿀", "amount": "1작은술"}],
         "steps": ["냉동 블루베리는 포장 안내대로 해동해요.", "잎채소를 씻어 물기를 빼요.",
                   "잎채소 위에 블루베리와 리코타 치즈를 올려요.", "볼에 올리브유와 꿀을 섞어 드레싱을 만들고 먹기 직전에 뿌려요."],
         "tools": ["볼"], "tips": []}


@pytest.fixture
def shopping():
    s = ByQuery()
    blue = [{"product_name": "냉동 블루베리 세척완료 1kg", "price": 9000, "product_url": "https://www.coupang.com/1", "is_coupang": True},
            {"product_name": "곰곰 냉동 블루베리 1kg", "price": 13700, "product_url": "https://www.coupang.com/2", "is_coupang": True}]
    s.table.update({"냉동블루베리": blue, "냉동 블루베리": blue, "블루베리": blue})
    return s


@pytest.fixture
def svc(sqlite_db, shopping):
    import sqlite3

    from app.services.chat.service import ChatService
    from app.services.recipe_chat import ai_recipe as AI
    from app.services.recipe_chat.service import RecipeChat

    raw = sqlite3.connect(sqlite_db.path)
    raw.executescript("CREATE TABLE IF NOT EXISTS recipe_easy_view (recipe_id TEXT, content_hash TEXT, prompt_version TEXT, "
                      "view_json TEXT, model TEXT, UNIQUE(recipe_id, content_hash, prompt_version));")
    raw.close()
    seen = []

    def identify(t):
        p = json.loads(t)
        seen.append(p)
        if p["요리"] in ("샐러드", "블루베리 요거트 샐러드"):    # 실제 사례: 관련 없는 재료를 묻는 질문
            return {"known": False, "what": "석화 샐러드", "core_ingredients": ["석화"], "question": "이 샐러드는 생굴 샐러드인가요, 해산물 샐러드인가요?"}
        return {"known": True, "what": "블루베리 샐러드", "core_ingredients": ["블루베리", "리코타 치즈"], "method": "섞어 소스 뿌리기"}

    disc = RD.D.Discovery(RD.D.NaverSearch("id", "secret", http_get=RD.FakeNaver({"blog": []})), RD.fake_llm, now=lambda: RD.NOW)
    ai = AI.AiRecipes(lambda _t: DRAFT, db=sqlite_db, statement_factory=str, model="m", identifier=identify)
    chat = RecipeChat(statement_factory=str, catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)), discovery=disc, ai_recipes=ai)
    s = ChatService(sqlite_db, shopping=shopping, recipe_chat=chat)
    s._seen_identify = seen
    return s


def test_detect_and_render():
    assert dish_ideas.detect("블루베리 활용한 샐러드를 소개해 주세요") == {"anchor": "블루베리", "kind": "샐러드"}
    assert dish_ideas.detect("블루베리로 만들 수 있는 샐러드 뭐 있어?")["anchor"] == "블루베리"
    for q in ("블루베리 샐러드 레시피", "블루베리 샐러드 추천해줘", "샐러드 소개해줘", "고등어 활용한 샐러드 소개해줘"):
        assert dish_ideas.detect(q) is None, q
    menu = dish_ideas.build("블루베리", "샐러드", "냉동", "seen")
    md = dish_ideas.render(menu)
    assert md.startswith("앞서 보신 **냉동블루베리**를 활용한다면") and "잎채소·블루베리·리코타 치즈" in md
    assert "세척·해동·가열 안내를 먼저 확인" in md and "고를 수 있는 **제안**" in md
    assert dish_ideas.with_anchor("샐러드", "블루베리 활용한 샐러드를 소개해 주세요") == "블루베리 샐러드"


def test_explore_then_pick(svc):
    sid = svc.handle(None, message="냉동블루베리 2만원 안쪽으로 추천해 줘")["session_id"]
    n_calls = len(svc.shopping.calls)
    res = svc.handle(sid, message="블루베리 활용한 샐러드를 소개해 주세요")
    md = RD.md(res)
    assert res["stage"] == "dish_ideas" and "앞서 보신 **냉동블루베리**를 활용한다면" in md
    assert "생굴" not in md and "해산물" not in md and "공공 레시피" not in md and "위 추천 레시피" not in md
    assert len(svc.shopping.calls) == n_calls                                  # ⑤ 구매를 자동 시작하지 않음
    state, _, _ = svc._load(sid)
    assert state["shown_menu"]["items"][1]["name"] == "블루베리 리코타 샐러드"
    assert "2만" not in md and "20000" not in json.dumps(state["shown_menu"])    # ④ 블루베리 상품 예산을 이어받지 않음
    res = svc.handle(sid, message="두 번째가 좋아")                              # ③ 메뉴의 두 번째 (상품 ② 아님)
    md = RD.md(res)
    assert "2번 **부드러운 치즈 샐러드**(잎채소·블루베리·리코타 치즈)로 정했어요. 아직 재료 상품을 고른 것은 아니에요." in md
    assert any(b["type"] == "recipe_card" for b in res["blocks"])
    assert "곰곰" not in md
    asked = svc._seen_identify[-1]
    assert asked["요리"] == "블루베리 리코타 샐러드" and "리코타 치즈" in asked["고객 설명"]


def test_recipe_request_keeps_anchor_and_drops_unrelated_question(svc):
    res = svc.handle(None, message="블루베리 활용한 샐러드 만드는 법 알려줘")
    md = RD.md(res)
    assert "생굴" not in md and "해산물" not in md
    assert all(p["요리"] != "샐러드" for p in svc._seen_identify)


def test_bare_kind_asks_for_ingredient(svc):
    res = svc.handle(None, message="샐러드 만드는 법 알려줘")
    md = RD.md(res)
    assert "어떤 재료로 만든 **샐러드**를 원하세요?" in md and "생굴" not in md
    assert svc._seen_identify == []


def test_unrelated_question_is_replaced(svc):
    res = svc.handle(None, message="블루베리 요거트 샐러드 만드는 법 알려줘")
    md = RD.md(res)
    assert res["stage"] == "recipe_ai_question" and "생굴" not in md and "해산물" not in md
    assert "**블루베리 요거트 샐러드**에 어떤 재료를 함께 넣고, 어떻게 만들고 싶으세요?" in md
    assert "공공 레시피" not in md and "위 추천 레시피" not in md                # 레시피 없는 턴에 참고 레시피를 붙이지 않음
