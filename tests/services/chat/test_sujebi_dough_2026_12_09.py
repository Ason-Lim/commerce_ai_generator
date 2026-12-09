"""2026-12-09 사용자 PDF '수제비 반죽 만드는 법' + GPT 검토.

- '수제비 반죽 만드는 법' → 전체 레시피·장보기를 다시 만들지 않고 반죽만 (앞서 연 레시피의 배합이 있으면 그 배합)
- '수제비와 칼국수 차이' → 성형 방식이 가장 분명한 차이 · 고정 물 비율·어원 풀이 없음
- 수제비 밀키트: 국물·양념이 든 상품끼리만 견주고, 반죽·면 단품은 따로(접힘)
"""

from __future__ import annotations

from app.services.recipe_chat import dough_guide
from tests.services.chat.test_season_variety import ByQuery, _svc, it, md


class _Entry:
    ingredients = [{"name": "수제비용 중력분", "amount": "160g"}, {"name": "물", "amount": "1.3L"}]

    def step_texts(self):
        return ["볼에 수제비용 중력분 160g, 소금 반 작은술, 물 90mL를 넣고 5분 정도 치대 보세요.",
                "냄비에 물 1.2L, 국물용 멸치를 넣고 끓이세요."]


def test_dough_rules():
    assert dough_guide.asks("수제비 반죽 만드는 법") == "수제비"
    assert dough_guide.asks("칼국수 반죽은 어떻게 해?") == "칼국수"
    assert dough_guide.asks("수제비 만드는 법") is None
    assert dough_guide.asks_difference("수제비와 칼국수 차이가 뭐야")
    a = dough_guide.answer("수제비", _Entry())
    assert "앞서 안내한 **수제비 반죽**은 **중력분 160g에 물 90mL**" in a and "뜯어 넣으세요" in a
    assert "같은 반죽으로 두 가지를 만들 수도 있어요" in a
    b = dough_guide.answer("칼국수")
    assert "예시 배합" in b and "밀대로 1~2mm" in b and "여분의 덧가루를 털어" in b
    d = dough_guide.difference()
    assert "반죽을 어떻게 넣느냐" in d and "정해진 비율은 없어요" in d
    assert "순우리말" not in d and "50~55" not in d


def test_dough_question_does_not_make_a_new_recipe(sqlite_db):
    shop = ByQuery({})
    res = _svc(sqlite_db, shop).handle(None, message="수제비 반죽 만드는 법")
    assert res["stage"] == "recipe_dough"
    assert not any(b["type"] == "recipe_card" for b in res["blocks"]) and shop.calls == []
    assert "**수제비 반죽** 만드는 법이에요" in md(res)


def test_difference_question(sqlite_db):
    res = _svc(sqlite_db, ByQuery({})).handle(None, message="수제비와 칼국수 차이가 뭐야?")
    assert res["stage"] == "recipe_dough" and "손으로 얇게 늘려 뜯어" in md(res)


def test_mealkit_compares_kits_only(sqlite_db):
    shop = ByQuery({"수제비": [it("다림식품 생수제비, 1kg, 1개", 5300), it("옛맛지기 생면 수제비 쫄깃쫄깃, 3개, 1kg", 15900),
                              it("칠갑농산 들깨 수제비 2인분, 435g, 2개", 12740),
                              it("얼큰 김치 수제비 밀키트 2인분 800g", 9900)]})
    res = _svc(sqlite_db, shop).handle(None, message="수제비, 비 오는 날 집에서 끓여 먹을 밀키트 추천해 줘")
    lists = {b["data"].get("title"): b["data"] for b in res["blocks"] if b["type"] == "product_list"}
    plain = next(d for t, d in lists.items() if t and t.startswith("반죽·면 단품"))
    assert plain.get("collapsed")
    assert {i["title"] for i in plain["items"]} == {"다림식품 생수제비, 1kg, 1개", "옛맛지기 생면 수제비 쫄깃쫄깃, 3개, 1kg"}
    main = [i["title"] for t, d in lists.items() if d is not plain for i in d["items"]]
    assert main and all("생수제비" not in m and "생면" not in m for m in main)
    assert "국물·양념이 함께 든 상품 2개끼리만 견줬어요" in md(res)
