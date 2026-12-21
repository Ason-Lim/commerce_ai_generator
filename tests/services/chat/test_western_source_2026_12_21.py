"""영어 원서(보스턴 쿠킹스쿨 쿡북 1918, 한글 번역) 레시피는 서양식 질문에만 연결한다 (2026-12-21)."""

from app.services.recipe_chat.catalog_store import RecipeCatalog, western_query, western_sources


def rec(i, name, source, ing="소고기", steps=("굽는다",)):
    return {
        "id": i,
        "name": name,
        "source": source,
        "ingredients": [{"name": ing, "amount": "1개"}],
        "steps": [{"text": t} for t in steps],
    }


RECIPES = [
    rec("e1", "김치찌개", "epis", "김치"),
    rec("e2", "푸딩", "foodsafety", "우유"),
    rec("f1", "쇠고기 스테이크 구이", "farmer_boston_1918"),
    rec("f2", "애플 파이 I", "farmer_boston_1918", "사과"),
    rec("f3", "찐 블루베리 푸딩", "farmer_boston_1918", "블루베리"),
    rec("f4", "김치찌개 비슷한 수프", "farmer_boston_1918", "김치"),
]
SOURCES = frozenset({"epis", "foodsafety"})


def cat(**kw):
    return RecipeCatalog(RECIPES, SOURCES, **kw)


def test_default_western_source_is_not_in_the_general_catalog():
    c = cat()
    assert {r["source"] for r in c.recipes} == {"epis", "foodsafety"}
    assert len(c.western) == 4
    assert c.get("f1")["name"] == "쇠고기 스테이크 구이"  # 카드·후속 질문은 번호로 찾는다


def test_all_sources_still_keeps_western_apart():
    c = RecipeCatalog(RECIPES, None)
    assert all(r["source"] != "farmer_boston_1918" for r in c.recipes)


def test_non_western_questions_do_not_show_it():
    c = cat()
    assert [r["id"] for r in c.search("김치찌개")] == ["e1"]  # 이름이 같아도 서양식 질문이 아니면 보이지 않는다
    assert [r["id"] for r in c.search("수프")] == []


def test_explicit_western_question_puts_translated_book_first():
    c = cat()
    assert c.search("양식 스테이크 레시피")[0]["id"] == "f1"
    assert c.search("미국식 애플파이 만드는 법")[0]["id"] == "f2"
    assert c.search("서양식 김치")[0]["source"] == "farmer_boston_1918"


def test_western_dish_name_only_adds_after_existing_candidates():
    ids = [r["id"] for r in cat().search("푸딩 만드는 법")]
    assert ids[0] == "e2" and "f3" in ids


def test_other_core_search_and_off_switch():
    assert cat().search("양식 스테이크", core="other") == []
    off = RecipeCatalog(RECIPES, SOURCES, western=frozenset())
    assert not off.western
    assert [r["id"] for r in off.search("양식 스테이크")] == []


def test_env_switch():
    assert western_sources({}) == frozenset({"farmer_boston_1918"})
    assert western_sources({"RECIPE_WESTERN_SOURCES": ""}) == frozenset()


def test_western_query_words():
    assert western_query("양식 스테이크 레시피") == ("mark", "스테이크 레시피")
    assert western_query("미국식 애플파이")[0] == "mark"
    assert western_query("김치찌개")[0] is None
    assert western_query("담양식 떡갈비")[0] is None  # '담양식'은 서양식이 아니다
    assert western_query("정통 김치찌개")[0] is None
