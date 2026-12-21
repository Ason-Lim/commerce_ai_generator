"""2026-12-21 밤 — 끼니 대화의 재료·도구·인원 기억, 스테이크 레시피에 붙은 예산 말. 문장은 새로 썼다 (측정 문장 아님)."""

from __future__ import annotations

import pytest

from app.services.chat import meal_talk, search_gate, topics
from app.services.recipe_chat.service import dish_sentence
from tests.services.chat.state_scene_world import Talk


def _facts(text, m=None):
    return meal_talk.merge(m or {}, meal_talk.facts(text, m or {}))


# ── 요리 이름에 예산·인원 말이 섞이지 않는다 ─────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("파스타 2인분 레시피. 예산은 나중에 정할게.", "파스타 레시피."),
        ("그럼 갈비찜 네 명 레시피 알려줘. 돈은 아직 모르겠어.", "갈비찜 레시피 알려줘."),
        ("닭갈비 레시피 알려줘", "닭갈비 레시피 알려줘"),
        ("볶음밥 레시피 알려줘. 새우 있어.", "볶음밥 레시피 알려줘. 새우 있어."),
    ],
)
def test_dish_sentence_keeps_only_the_dish(text, want):
    assert dish_sentence(text) == want


def test_choosing_is_only_a_recipe_choice():
    p = {"type": "choose_recipe", "words": ["스테이크"], "options": [["r1", "안심 스테이크"]]}
    assert topics.choosing({"pending": p}) == "스테이크"
    assert topics.choosing({"pending": dict(p, type="else")}) is None
    assert topics.choosing({}) is None


# ── 사실 읽기 ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_people_words():
    assert _facts("어른 셋에 아이 둘 저녁")["people"] == 5
    assert _facts("나까지 여섯 명이야")["people"] == 6
    assert _facts("이모가 한 명 더 온대", {"people": 3})["people"] == 4


def test_have_use_ok_skip_are_different():
    m = _facts("냉장고에 계란 네 개랑 식은밥 있어")
    assert m["have"] == ["계란", "밥"] and m["amount"]["계란"] == "네 개"
    m = _facts("두부는 넣을래", m)
    assert m["use"] == ["두부"] and "두부" not in m["have"]
    m = _facts("치즈는 괜찮아", m)
    assert "치즈" not in m["have"]
    m = _facts("두부는 빼고", m)
    assert m["skip"] == ["두부"] and not m.get("use")


def test_only_tools_and_flavor():
    m = _facts("오븐은 없고 토스터만 있어")
    assert m["tools"] == ["토스터"] and m["only_tools"] and "오븐" in m["no_tools"]
    assert all(set(r["tools"]) <= {"토스터"} for r in meal_talk.menu(m))
    assert _facts("단맛보다 담백한 쪽")["flavor"] == "담백"


@pytest.mark.parametrize("text", ["저녁 간편식 찾아줘", "점심은 뭐가 유명해?", "김치찌개 레시피", "아침은 싫어"])
def test_start_leaves_other_asks(text):
    assert not meal_talk.start(text)


def test_start_with_conditions_first():
    assert meal_talk.start("주말 점심은 셋이고 팬 쓸 수 있어")


# ── 대화 ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_meal_conversation_remembers(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("일 끝나고 셋이서 먹을 저녁 뭐 만들지? 냉장고에 계란 네 개랑 식은밥 있어")
    assert r["stage"] == "meal_menu" and "3명" in r["text"] and "계란 네 개" in r["text"]
    r = t.say("밥솥이랑 팬만 있고 전자레인지는 없어")
    assert "있는 도구는 밥솥·팬만" in r["text"] and "3명" in r["text"]
    r = t.say("냉장고에 어묵도 있는데 언제 뜯었는지 모르겠어")
    assert r["stage"] == "meal_old" and "확인해 드릴 수 없어요" in r["text"] and "쓸지 보류: 어묵" in r["text"]
    r = t.say("이모가 한 명 더 온대")
    assert "4명으로 바꿨어요" in r["text"]
    r = t.say("지금 몇 명 기준이야?")
    assert r["stage"] == "meal_how_many" and "4명" in r["text"]
    first = t.say("있는 거 없는 거 나눠서 적어줘")
    assert first["stage"] == "meal_split" and "어묵" in first["text"]
    r = t.say("다른 메뉴는 없어?")
    assert r["stage"] == "meal_menu" and "계란볶음밥" not in r["text"]
    assert r["calls"] == []


def test_other_meal_does_not_carry_people(sqlite_db):
    t = Talk(sqlite_db)
    t.say("오늘 아침 뭐 먹지? 둘이 먹을 거야. 닭고기 있어")
    r = t.say("저녁은 국물 있는 걸로")
    assert r["stage"] == "meal_menu" and "저녁" in r["text"] and "2명" not in r["text"] and "닭" in r["text"]


def test_lunchbox_safety_and_unknown_note(sqlite_db):
    t = Talk(sqlite_db)
    t.say("내일 싸 갈 도시락 메뉴 좀 짜줘")
    r = t.say("실온에 둬도 괜찮은 거지?")
    assert r["stage"] == "meal_room" and "아니에요" in r["text"]
    r = t.say("버스로 사십 분쯤 가야 해")
    assert r["stage"] == "meal_note" and r["calls"] == []
    r = t.say("계란 들어간 어묵이면 안 되는데 확인해줘")
    assert r["stage"] == "meal_label" and "원재료명" in r["text"]


def test_product_ask_leaves_the_meal(sqlite_db):
    t = Talk(sqlite_db)
    t.say("오늘 저녁 뭐 해 먹지? 두부 있어")
    assert not t.say("젤리 추천해줘")["stage"].startswith("meal_")


def test_each_meal_keeps_its_own_conditions(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("평일 점심은 혼자고 전자레인지로 되는 걸로")
    assert r["stage"] == "meal_menu" and "1명" in r["text"]
    r = t.say("저녁은 넷이고 국물 있는 걸로")
    assert "저녁 · 4명" in r["text"] and "전자레인지만" not in r["text"] and "찌개" in r["text"]
    r = t.say("점심만 안 맵게 바꾸고 저녁으로 이어가")
    assert "저녁 · 4명" in r["text"] and "안 맵게" not in r["text"]
    r = t.say("다시 점심으로 돌아가")
    assert (
        r["stage"] == "meal_menu"
        and "점심 · 1명" in r["text"]
        and "안 맵게" in r["text"]
        and "국물 있게" not in r["text"]
    )
    r = t.say("끼니별로 조건 정리해줘")
    assert r["stage"] == "meal_split" and "저녁 · 4명" in r["text"] and "점심 · 1명" in r["text"]
    assert r["calls"] == []


@pytest.mark.parametrize("q", ["내 추측", "큰 김치 통", "새 밥솥"])
def test_clean_query_one_letter_word_does_not_crash(q):
    assert search_gate.clean_query(q) in (True, False)


# ── '셋이'·'넷이' (병합 뒤 실제 서버에서 찾은 빈틈) ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "n"),
    [
        ("이따 점심 셋이 뭐 만들어 먹지?", 3),
        ("넷이 뭘 먹으면 좋을까 저녁에", 4),
        ("둘이 간단히 먹을 아침 메뉴", 2),
        ("다섯이 같이 먹을 저녁", 5),
        ("여섯이서 모이는 저녁 뭐 하지", 6),
    ],
)
def test_counting_words_for_people(text, n):
    assert meal_talk.facts(text)["people"] == n


@pytest.mark.parametrize(
    "text", ["메뉴 셋이 다 별로야", "둘 다 좋아", "셋 중에 뭐가 나아?", "하나 더 보여줘", "계란 하나 더 있어"]
)
def test_counting_words_that_are_not_people(text):
    assert "people" not in meal_talk.facts(text, {"people": 2})


def test_more_and_less_with_counting_words(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("이따 저녁 셋이 뭐 만들어 먹지? 계란 있어")
    assert "저녁 · 3명" in r["text"]
    assert "저녁 · 5명" in t.say("둘이 더 온대")["text"]
    assert "저녁 · 4명" in t.say("하나 빠졌어")["text"]
