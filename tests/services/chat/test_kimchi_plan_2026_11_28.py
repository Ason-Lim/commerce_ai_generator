"""2026-11-28 (사용자 PDF): '쪽파로 김장하려는데 4인 가족이면 얼마나 사고 양념 재료는 뭐가 필요해?'에 쪽파 상품만 나왔다.

양·양념을 먼저 설명하고(AI 정리 표시), 재료별 상품(쪽파 + 고춧가루·멸치액젓·마늘)을 보여 준다.
"""

from __future__ import annotations

import pytest

from app.services.chat import kimchi_plan as kp
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp, md

ASK = "쪽파로 김장하려는데 4인 가족이면 얼마나 사고 양념 재료는 뭐가 필요해?"


@pytest.mark.parametrize(
    ("text", "kimchi", "main", "people"),
    [
        (ASK, "파김치", "쪽파", 4),
        ("파김치 담그려면 양념 뭐 필요해?", "파김치", "쪽파", None),
        ("김장하려는데 배추 몇 포기 사야 해?", "배추김치", "절임배추", None),
        ("3인 가족 김장 양념 재료 알려줘", "배추김치", "절임배추", 3),
        ("총각무로 김치 담글 건데 재료 뭐 필요해", "총각김치", "총각무", None),
        ("깍두기 담그려면 무 몇 개 사야해", "깍두기", "무", None),
    ],
)
def test_detect(text, kimchi, main, people):
    p = kp.detect(text)
    assert (p["kimchi"], p["main"], p["people"]) == (kimchi, main, people)


@pytest.mark.parametrize(
    "text", ["김장용 절임배추 추천해 줘", "파김치 추천해 줘", "쪽파 2kg 얼마나 해?", "쪽파 추천해 줘"]
)
def test_not_kimchi_plan(text):
    assert kp.detect(text) is None


def test_validated_drops_unknown_and_bad_lines():
    got = kp.validated(
        {
            "main_amount": "쪽파 2~3kg(4~6단)",
            "main_note": "두세 달 먹을 양",
            "seasonings": [
                {"name": "고춧가루", "amount": "1.5컵(약 150g)"},
                {"name": "설탕", "amount": "2큰술"},  # 표에 없는 양념
                {"name": "마늘", "amount": "5,000원어치"},  # 가격
                {"name": "멸치액젓", "amount": "1컵"},
            ],
            "tips": ["쪽파는 뿌리를 다듬어요", "면역에 좋아요"],
        },
        {"kimchi": "파김치"},
    )
    assert got["amounts"] == {"고춧가루": "1.5컵(약 150g)", "멸치액젓": "1컵"}
    assert got["tips"] == ["쪽파는 뿌리를 다듬어요"]
    assert kp.validated({"main_amount": "넉넉히"}, {"kimchi": "파김치"})["main_amount"] is None


def _shop():
    return ByQuery(
        {
            "쪽파": [_cp("싱싱한 남도 보성 흙쪽파 1단(약 1kg), 1kg, 1개", 8740, 1), _cp("국내산 깐쪽파", 2680, 2)],
            "고춧가루": [_cp("국산 고춧가루 500g", 19900, 3), _cp("고추장 500g", 5000, 4)],
            "멸치액젓": [_cp("하선정 멸치액젓 800g", 4980, 5)],
            "깐마늘": [_cp("국산 깐마늘 1kg", 9900, 6)],
        }
    )


def _reader(payload):
    assert "파김치" in payload and "쪽파" in payload and "4" in payload
    return {
        "main_amount": "쪽파 2~3kg(4~6단)",
        "main_note": "두세 달 먹을 양",
        "seasonings": [{"name": "고춧가루", "amount": "1.5컵"}, {"name": "멸치액젓", "amount": "1컵"}],
        "tips": ["쪽파는 액젓에 30분쯤 절여요"],
    }


def _lists(res):
    return [b for b in res["blocks"] if b["type"] == "product_list"]


def test_answer_then_products_per_ingredient(sqlite_db):
    shop = _shop()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), kimchi_reader=_reader)
    res = svc.handle(None, message=ASK)
    assert res["stage"] == "kimchi_plan"
    assert shop.calls == ["쪽파", "고춧가루", "멸치액젓", "깐마늘"]
    text = md(res)
    # 설명이 상품보다 먼저
    first_list = next(i for i, b in enumerate(res["blocks"]) if b["type"] == "product_list")
    first_amount = next(i for i, b in enumerate(res["blocks"]) if "쪽파 2~3kg" in str(b.get("data")))
    assert first_amount < first_list
    assert "**파김치**를 4인 가족 기준으로" in text and "고춧가루 · 1.5컵" in text and "- 마늘" in text
    assert "양은 AI 가 정리했어요" in text and "쪽파는 액젓에 30분쯤 절여요" in text
    titles = [i["title"] for b in _lists(res) for i in b["data"]["items"]]
    assert "국산 고춧가루 500g" in titles and "고추장 500g" not in titles  # 상품명에 재료 이름이 있어야
    assert "하선정 멸치액젓 800g" in titles and "국산 깐마늘 1kg" in titles
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "파김치 만드는 법" in chips and "생강 추천해 줘" in chips
    assert "쿠팡 파트너스" in text  # 고지


def test_no_ai_still_lists_seasonings_and_products(sqlite_db):
    shop = _shop()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str))
    res = svc.handle(None, message=ASK)
    text = md(res)
    assert "양은 지금 정리하지 못했어요" in text and "- 멸치액젓" in text
    assert len(_lists(res)) >= 3


class _Recipe:
    def __init__(self, image=None):
        self.title, self.image, self.image_large, self.source_name = "파김치", image, None, "농식품정보누리 레시피"


class _Found:
    def __init__(self, recipe):
        self.kind, self.recipe = "card", recipe


class _RecipeService:
    """레시피 찾기·대표 이미지만 흉내 (사진이 있으면 그 사진, 없으면 AI 예시 이미지)."""

    def __init__(self, image=None, ai=True):
        self.resolver = self
        self._recipe, self._ai, self.asked = _Recipe(image), ai, []

    def find(self, text):
        self.asked.append(text)
        return _Found(self._recipe)

    def hero(self, recipe, db, start=True):
        if not self._ai:
            return "pending", None
        return "ready", {
            "src": "/api/recipe/image?id=epis-87",
            "kind": "ai",
            "label": "AI 생성 예시 이미지 · 실제 결과와 다를 수 있어요",
        }


def _svc(sqlite_db, rs):
    svc = ChatService(sqlite_db, shopping=_shop(), recipe_chat=RecipeChat(statement_factory=str), kimchi_reader=_reader)
    svc.recipe = rs
    return svc


def test_image_comes_before_explanation(sqlite_db):
    rs = _RecipeService()
    res = _svc(sqlite_db, rs).handle(None, message=ASK)
    kinds = [b["type"] for b in res["blocks"]]
    img = kinds.index("dish_image")
    assert img < next(i for i, b in enumerate(res["blocks"]) if "4인 가족 기준" in str(b.get("data")))
    data = res["blocks"][img]["data"]
    assert rs.asked == ["파김치"] and data["kind"] == "ai" and "AI 생성 예시 이미지" in data["caption"]


def test_source_photo_with_credit(sqlite_db):
    res = _svc(sqlite_db, _RecipeService(image="https://example.org/pa.jpg")).handle(None, message=ASK)
    data = next(b["data"] for b in res["blocks"] if b["type"] == "dish_image")
    assert data["kind"] == "source" and "출처 농식품정보누리" in data["caption"]


def test_no_image_yet_still_answers(sqlite_db):
    res = _svc(sqlite_db, _RecipeService(ai=False)).handle(None, message=ASK)
    assert "dish_image" not in [b["type"] for b in res["blocks"]] and res["stage"] == "kimchi_plan"


def test_compare_chip_per_ingredient_opens_compare_table(sqlite_db):
    """2026-11-28: 재료마다 '○○ 상품 비교' 칩 — 후보 2개 이상인 재료만, 누르면 새 검색 없이 비교 표."""
    shop = _shop()
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str), kimchi_reader=_reader)
    res = svc.handle(None, message=ASK)
    chips = [c for b in res["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "쪽파 상품 비교" in chips
    assert "멸치액젓 상품 비교" not in chips  # 후보 1개
    calls = len(shop.calls)
    cmp = svc.handle(res["session_id"], message="쪽파 상품 비교")
    assert len(shop.calls) == calls
    assert "product_compare" in [b["type"] for b in cmp["blocks"]]
