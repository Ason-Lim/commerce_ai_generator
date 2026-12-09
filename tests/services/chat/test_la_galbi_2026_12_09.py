"""2026-12-09 GPT 검토 + 사용자 PDF 'LA갈비 요리법과 소스를 추천해 주세요'.

통과 기준
- '소스'를 그대로 찾지 않는다 — 표(dish_rules.yaml _recipe_shop)에 있는 요리는 시판 갈비 양념만(갈릭마요·케첩·양념된 고기 제외)
- 시판 양념과 직접 양념은 둘 중 하나 — 시판 양념을 고르면 양념 재료(배 등)는 함께 사라고 하지 않는다
- 주재료는 양념하지 않은 원육 ('LA갈비용 갈비' 0건 대신 'LA갈비 생갈비', 양념 LA갈비 제외)
- 앞 답에 양념된 LA갈비가 있었으면 레시피가 원육 기준이라고 먼저 밝힌다
- 액체 재료 '6큰술'은 필요량 90mL 로 견준다 · 색·육즙으로 익힘 판정 금지 · 담금은 냉장
"""

from __future__ import annotations

import pytest

from tests.services.chat import test_recipe_discover as RD
from tests.services.chat.test_recipe_discover import md

GALBI_DRAFT = {"title": "LA갈비", "summary": "배와 마늘이 들어간 달큰한 간장 양념에 재워 팬에 구워 내는 LA갈비입니다.",
               "servings": "4인분",
               "ingredients": [{"name": "LA갈비", "amount": "1kg"}, {"name": "진간장", "amount": "6큰술"},
                               {"name": "배", "amount": "200g"}, {"name": "다진 마늘", "amount": "3큰술"},
                               {"name": "물엿", "amount": "3큰술"}],
               "tools": ["볼", "믹서", "밀폐용기", "프라이팬", "집게"],
               "steps": ["찬물에 LA갈비를 담가 30분 두고 핏물을 빼 주세요.",
                         "배는 믹서에 곱게 갈고 볼에 진간장, 다진 마늘, 물엿과 섞어 주세요.",
                         "LA갈비를 양념에 버무려 밀폐용기에 담아 냉장에서 4시간 재워 주세요.",
                         "프라이팬을 중불로 달궈 집게로 뒤집어 가며 3~4분씩 구워 주세요.",
                         "가장 두꺼운 부분을 살짝 들춰 속살에 붉은 기가 없고 육즙이 맑으면 다 익은 것입니다."],
               "tips": ["센 불은 물엿이 금방 타요."]}


def _it(title, price):
    return {"product_name": title, "price": price, "product_url": f"https://www.coupang.com/vp/products/{abs(hash(title)) % 10**9}",
            "platform_name": "coupang"}


class ByQuery:
    def __init__(self):
        self.calls = []
        self.table = {
            "LA갈비": [_it("[산들해] 부드러운 양념 LA갈비 소갈비 구이용, 1세트, 1.6kg", 29800),
                      _it("삼형제갈비 LA갈비 (기름제거) 초이스등급, 1kg, 1개", 29900)],
            "LA갈비 양념": [_it("청정원 LA갈비양념", 3760), _it("샘표 조선LA갈비 양념", 9980),
                          _it("[산들해] 부드러운 양념 LA갈비 소갈비 구이용, 1세트, 1.6kg", 29800),
                          _it("오뚜기 갈릭마요 딥핑소스", 3300)],
            "LA갈비 생갈비": [_it("[로켓프레시] 미트엔조이 미국산 생LA갈비 구이용 (냉장), 1kg", 39800),
                           _it("[프리미엄] 윤상섭 양념LA갈비 (대용량), 1개, 1kg", 32200)],
            "진간장": [_it("해표 순알콩 진간장, 2개, 840ml", 5420)],
        }

    def __call__(self, query, priority, session_id):
        self.calls.append((query, priority, session_id))
        return {"items": list(self.table.get(query, [])), "summary": "ok"}


@pytest.fixture
def shopping():
    return ByQuery()


@pytest.fixture
def make_ai(sqlite_db, shopping):
    """test_recipe_discover.make_ai 와 같되, 요리 확인 결과가 LA갈비(굽는 요리)."""
    import sqlite3

    from app.services.chat.service import ChatService
    from app.services.recipe_chat import ai_recipe as AI
    from app.services.recipe_chat.service import RecipeChat

    raw = sqlite3.connect(sqlite_db.path)
    raw.executescript("CREATE TABLE IF NOT EXISTS recipe_easy_view (recipe_id TEXT, content_hash TEXT, prompt_version TEXT, "
                      "view_json TEXT, model TEXT, UNIQUE(recipe_id, content_hash, prompt_version));")
    raw.close()

    def build(draft=GALBI_DRAFT, **_kw):
        def identify(_text):
            return {"known": True, "what": "간장 양념에 재워 굽는 소갈비", "core_ingredients": ["LA갈비", "진간장"],
                    "method": "양념에 재워 팬에 굽기"}

        disc = RD.D.Discovery(RD.D.NaverSearch("id", "secret", http_get=RD.FakeNaver({"blog": []})), RD.fake_llm, now=lambda: RD.NOW)
        ai = AI.AiRecipes(lambda _t: draft, db=sqlite_db, statement_factory=str, model="test-model", identifier=identify)
        chat = RecipeChat(statement_factory=str, catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)), discovery=disc,
                          ai_recipes=ai)
        return ChatService(sqlite_db, shopping=shopping, recipe_chat=chat), []
    return build


def _titles(res):
    return [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]


def test_sauce_means_galbi_marinade_and_raw_meat(make_ai):
    svc, _ = make_ai(draft=GALBI_DRAFT, known=True, core=["LA갈비", "진간장", "배"])
    sid = svc.handle(None, message="LA갈비")["session_id"]                  # 앞 답: 양념 LA갈비가 섞인 상품 목록
    res = svc.handle(sid, message="LA갈비 요리법과 소스를 추천해 주세요")
    queried = [q for q, *_ in svc.shopping.calls]
    assert "소스" not in queried and "LA갈비 양념" in queried and "LA갈비 생갈비" in queried
    assert "배" not in queried                                               # 시판 양념이면 양념 재료는 사지 않음
    titles = _titles(res)
    assert "청정원 LA갈비양념" in titles and "샘표 조선LA갈비 양념" in titles
    assert not any("갈릭마요" in t or "양념 LA갈비" in t or "양념LA갈비" in t for t in titles)
    assert any("생LA갈비" in t for t in titles)
    text = md(res)
    assert "직접 양념하실 거면 시판 양념은 필요 없고" in text and "제품 라벨" in text
    assert "이미 양념된 제품" in text and "양념하지 않은 원육" in text


def test_recipe_steps_are_made_safe(make_ai):
    svc, _ = make_ai(draft=GALBI_DRAFT, known=True, core=["LA갈비", "진간장", "배"])
    res = svc.handle(None, message="LA갈비 레시피 알려줘")
    card = next(b["data"] for b in res["blocks"] if b["type"] == "recipe_card")
    steps = " ".join(s["text"] for s in card["steps"])
    assert "붉은 기가 없고 육즙이 맑으면 다 익은" not in steps and "식품용 온도계" in steps
    assert "담가 두거나 재우는 동안에는 냉장고에" in steps


def test_liquid_spoon_need_in_ml():
    from app.services.recipe_chat.service import _spoon_ml

    assert _spoon_ml("진간장", "6큰술") == (90, "계량스푼 1큰술 15mL 기준")
    assert _spoon_ml("설탕", "1큰술") is None and _spoon_ml("고추장", "2큰술") is None


def test_basic_seasoning_line_no_longer_contradicts():
    import inspect

    from app.services.recipe_chat import service

    src = inspect.getsource(service.RecipeChat._with_ingredient_products)
    assert "집에 있다고 보고 뺐어요" not in src and "'구매해야 돼요'를 눌러 주세요" in src


# ── 2차 검토 ('LA갈비 소스를 추천해 주세요' — 쇼핑 경로) ──────────────────────────
def test_shopping_sauce_keeps_only_la_galbi_marinade(sqlite_db):
    from app.services.chat.service import ChatService
    from app.services.recipe_chat.service import RecipeChat

    shop = ByQuery()
    shop.table["LA갈비 소스"] = [
        _it("청정원 LA갈비양념", 3760), _it("샘표 조선LA갈비 양념", 9980),
        _it("송돈델리 돼지갈비양념소스 업소용 대용량 돼지갈비소스 식자재 고기양념, 1개, 5L", 22900),
        _it("특제 비법소스의 풍부한 감칠맛 양념LA한입갈비 800g x 2팩", 33050)]
    shop.table["LA갈비 소스 1L"] = [_it("특제 비법소스의 풍부한 감칠맛 양념LA한입갈비 800g x 2팩", 33050)]
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    sid = svc.handle(None, message="LA갈비")["session_id"]                  # 앞 답: 양념 LA갈비가 섞인 목록
    res = svc.handle(sid, message="LA갈비 소스를 추천해 주세요")
    titles = _titles(res)
    assert set(titles) == {"청정원 LA갈비양념", "샘표 조선LA갈비 양념"}
    text = md(res)
    assert "LA갈비용으로 표시된 양념만 추천 후보로 두었어요" in text
    assert "다른 용도 양념·소스 1개" in text and "소스 단품이 아닌 상품 1개" in text
    assert "더 경제적인지는 비교하지 못했어요" in str(res["blocks"])
    assert "직접 양념할 **LA갈비용 양념** 기준으로 찾았어요" in text
