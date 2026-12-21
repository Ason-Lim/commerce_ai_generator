"""처음 보는 문장 측정(2026-12-21)에서 놓친 세 유형 — 평가 문장이 아니라 바꿔 쓴 말로 본다.

1. '간식'이라는 말 없이 출출함·기분으로 시작 → 간식 찾기 (맛을 모르면 맛만 묻는다)
2. 개념 비교 뒤 '추천' → 말한 쪽 상품 찾기
3. 검색 관심의 이유·숫자 뜻 → 상품 검색 없이
"""

import pytest

from app.services.chat import food_compare, snack_find, taste_pref, trend_why
from tests.dialog_eval.world import World


@pytest.mark.parametrize(
    "say",
    [
        "출출한데 뭐 없을까",
        "입이 좀 궁금하네",
        "오후 되니까 당 땡긴다",
        "단 게 너무 땡겨요",
        "입 심심할 때 먹을 거 추천해줘",
    ],
)
def test_craving_starts_snack_find(sqlite_db, say):
    r = World(sqlite_db).ask(say)
    assert r["stage"] == "trend_snack_open" and not r["queries"], (r["stage"], r["queries"])


@pytest.mark.parametrize(
    "say",
    [
        "출출한데 라면 추천해줘",
        "출출한데 떡 먹고 싶어",
        "당 떨어졌는데 당뇨라 걱정이야",
        "입이 심심한데 저녁 뭐 먹지",
        "사과 추천해줘",
    ],
)
def test_craving_leaves_named_food_and_meals(say):
    assert not snack_find.craving(say)


@pytest.mark.parametrize(
    "say,want,avoid",
    [
        ("안 쫀득한 건 별로야", ["chewy"], []),
        ("안 고소한 거는 싫어", ["savory"], []),
        ("달콤한 건 패스", [], ["too_sweet"]),
        ("안 매운 건 별로", ["spicy"], []),
        ("달달한 건 좋은데 느끼한 건 노노", ["sweet"], ["greasy"]),
        ("안 매운 걸로", [], ["spicy"]),
    ],
)
def test_double_negation(say, want, avoid):
    got = taste_pref.read(say) or {}
    assert (got.get("want") or [], got.get("avoid") or []) == (want, avoid)


def test_allergy_in_snack_flow_is_not_swallowed(sqlite_db):
    w = World(sqlite_db)
    w.ask("출출한데 바삭한 거 없나")
    r = w.ask("땅콩 알러지 있어. 배송비까지 만 원 이하로")
    assert r["stage"] == "domain_health" and not r["queries"]


@pytest.mark.parametrize(
    "say,q",
    [("그럼 마가린 추천 부탁해요", "마가린"), ("좋아 버터로 골라줘", "버터"), ("마가린 말고 버터 추천해줘", "버터")],
)
def test_compare_then_recommend(sqlite_db, say, q):
    w = World(sqlite_db)
    w.ask("버터랑 마가린 차이가 뭐야?")
    r = w.ask(say)
    assert r["queries"] and all(q in x for x in r["queries"]), (r["stage"], r["queries"])


def test_compare_find_without_side_asks():
    assert food_compare.follow("그럼 추천 좀", {"a": "버터", "b": "마가린"}) == {"kind": "find"}
    assert food_compare.find_query({"detail": "딸기잼", "key": "잼"}, "스프레드") == "스프레드"
    assert food_compare.find_query({"detail": "딸기잼", "key": "잼"}, "잼") == "딸기잼"


def test_trend_why_talk_never_searches(sqlite_db):
    w = World(sqlite_db)
    r = w.ask("모링가 요즘 왜 이렇게 화제야?")
    assert r["stage"] == "twhy_why" and "모링가" in r["text"] and not r["queries"]
    for say, word in [
        ("그 방송 나와서 그런 거 아니야?", "겹친 것"),
        ("그러면 엄청 많이 팔렸겠네?", "판매량도"),
        ("세 배면 300퍼센트 증가한 거지?", "200%"),
        ("지난달 순위랑 평균 내면 되지 않아?", "기간이 같을 때만"),
    ]:
        r = w.ask(say)
        assert r["stage"].startswith("twhy_") and word in r["text"] and not r["queries"], (say, r["stage"])
    r = w.ask("이제 제품도 보여줘")
    assert r["queries"] and all("모링가" in q for q in r["queries"])


@pytest.mark.parametrize(
    "say",
    [
        "계란 가격 왜 이렇게 올랐어?",
        "혈당이 왜 올라?",
        "빵 반죽이 왜 안 부풀어?",
        "요즘 뜨는 간식 뭐 있어?",
        "네 배 큰 피자 추천해줘",
        "사과 추천해줘",
        "이 상품은 왜 추천했어?",
    ],
)
def test_trend_why_leaves_other_questions(say):
    assert trend_why.read(say, bare=True) is None


@pytest.mark.parametrize("say", ["김치찌개 레시피 알려줘", "육포", "고구마 말랭이", "라면 먹을 건데 뭐가 좋아?"])
def test_trend_why_lets_new_request_go(say):
    assert trend_why.follow(say) is None


def test_trend_why_find_without_name_asks_food(sqlite_db):
    w = World(sqlite_db)
    w.ask("찾는 사람이 늘면 많이 팔린다는 뜻이야?")
    r = w.ask("그럼 그 제품도 좀 보여줘")
    assert "식품 이름" in r["text"] and not r["queries"]


@pytest.mark.parametrize(
    "say,stage", [("뜨는 이유는 어떻게 알아?", "about_us"), ("요즘 혼웰식이 뜬다던데", "need_honwel")]
)
def test_trend_why_keeps_earlier_answers(sqlite_db, say, stage):
    assert World(sqlite_db).ask(say)["stage"] == stage


def test_dislike_words_read_by_rules():
    assert taste_pref.read("쫀득한 건 좋은데 매운 거는 질색") == {
        "want": ["chewy"], "avoid": ["spicy"], "strong": ["spicy"]}


@pytest.mark.parametrize(
    "say", ["요즘 모링가 왜 이렇게 떴어?", "근데 요새 모링가가 왜 유행이야?", "이번 주에 모링가 왜 난리야?"]
)
def test_trend_why_time_word_is_not_the_food(say):
    assert trend_why.read(say, bare=True) == {"kind": "why", "kw": "모링가"}
