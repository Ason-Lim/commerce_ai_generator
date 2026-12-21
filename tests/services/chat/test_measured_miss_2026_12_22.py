"""2026-12-21 밤 처음 보는 세 묶음 측정에서 놓친 것 — 규칙만으로 확인한다 (AI 호출 없음)."""

from __future__ import annotations

import pytest

from app.services.chat import cond_say, guess, kimchi_plan, meal_set, meal_talk, pair_talk, search_gate
from app.services.chat.budget import parse_budget


# ── 1. 반대로 저장하던 것 ──────────────────────────────────────────────────────────
def test_budget_band_and_undone():
    b = parse_budget("2만 원대 이하 1병짜리만")
    assert b["min"] is None and b["max"] == 29_999
    assert parse_budget(b["label"])["max"] == 29_999  # 저장한 이름을 다시 읽어도 같다
    assert parse_budget("5만 원까지 올려볼까? 아니 방금 건 취소, 그냥 3만 원 이하로 유지")["max"] == 30_000


def test_already_bought_main():
    assert kimchi_plan.main_bought("절임배추는 이미 20kg 주문했어")
    plan = {"kimchi": "배추김치", "main": "절임배추", "main_kg": 20, "skip_main": True}
    assert "이미 준비하셨다고" in kimchi_plan.answer_text(dict(plan, said="절임배추는 벌써 20kg 샀어"), {})
    assert "이미 준비하셨다고" not in kimchi_plan.answer_text(dict(plan, said="절임배추 20kg 사서 김장하려고"), {})


def test_why_switch_picks_the_other():
    cards = [
        {"key": "a", "title": "겉절이 1kg", "price": 9000},
        {"key": "b", "title": "무말랭이 500g", "price": 12000},
    ]
    assert pair_talk.read("덜 추천한 쪽이 밀린 이유는 알겠는데 나는 그걸로 할게") == "why_switch"
    md, pair, show = pair_talk.answer("why_switch", {}, cards, {}, [])
    assert show == 1 and pair["chosen"] == "b" and "3,000원 낮기" in md
    assert "아직 견준 두 상품이 없어요" in pair_talk.answer("why_switch", {}, [], {}, [])[0]


def test_one_line_summary():
    assert (cond_say.read("올린 건 취소하고 원래대로 둘게. 지금까지 정한 최종 조건을 한 문장으로 정리해 줘") or {}).get(
        "kind"
    ) == "one_line"


# ── 2. 식품이 아닌 말로 찾지 않기 ─────────────────────────────────────────────────
@pytest.mark.parametrize("q", ["자취방", "유행", "종류", "전날", "평일", "어르신", "캠핑", "장보기"])
def test_not_food(q):
    assert search_gate.after(q)


@pytest.mark.parametrize("q", ["약과", "한과", "가지", "배", "무", "수육", "슈톨렌", "사과", "오이", "포도"])
def test_food_stays(q):
    assert not search_gate.after(q) and search_gate.tidy(q) == q


@pytest.mark.parametrize(
    ("text", "food"),
    [
        ("주말에 산에 가서 먹을 밀키트 찾아줘", "밀키트"),
        ("어른 셋이 먹을 샤브 키트 필요해", "샤브 키트"),
        ("평일 점심으로 라면 말고 두부 추천해 줘", "두부"),
        ("한과랑 약과 차이가 뭐야?", None),
        ("오늘은 그냥 그래", None),
    ],
)
def test_rescue(text, food):
    assert search_gate.rescue(text) == food


@pytest.mark.parametrize(
    ("q", "want"), [("간식이나", "간식"), ("빵과", "빵"), ("국수든", "국수"), ("고구마랑", "고구마")]
)
def test_tidy(q, want):
    assert search_gate.tidy(q) == want


@pytest.mark.parametrize(
    ("text", "food"),
    [
        ("너무 질긴 건 빼고 말랑한 떡이나 양갱 찾아줘", "양갱"),
        ("약과나 전통 다과 쪽으로", "약과"),
        ("아몬드 들어간 걸로 추천해줘", None),
        ("더 싼 걸로 보여줘", None),
        ("달달한 쪽으로", None),
    ],
)
def test_new_food_is_a_new_search(text, food):
    assert search_gate.new_food(text, "한과") == food


def test_denied_words_are_not_searched():
    assert search_gate.stray("반찬 소스만", "두 끼 먹을 양이면 돼. 반찬이나 소스만 파는 건 아니고.")


# ── 3. 놀이에서 빠져나오기 ───────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "away"),
    [
        ("요즘 뜨는 식품은 뭐야?", True),
        ("밀키트로 간단히 해결하고 싶어", True),
        ("내일 점심 메뉴 좀 짜줘", True),
        ("매콤한 게 당겨", False),
        ("너무 단 건 싫어", False),
        ("바삭한 거", False),
        ("그만할래", False),
        ("모르겠어", False),
    ],
)
def test_guess_away(text, away):
    assert guess.away(text) is away


# ── 4. 끼니 시작 · 메인과 곁들임 · 여러 끼 ───────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("내일 점심 한 끼만 가볍게 짜줘", True),
        ("목금토 저녁을 셋이 해결할 거야", True),
        ("토요일 셋이 브런치 먹을 거야", True),
        ("메인 하나에 곁들임 두 개로 부탁해", True),
        ("아침 대용으로 먹을 그래놀라 추천해줘", False),
        ("저녁에 먹을 밀키트 찾아줘", False),
        ("메인 요리에 곁들일 밀키트 사고 싶어", False),
    ],
)
def test_meal_start(text, ok):
    assert meal_talk.start(text) is ok


def _meal(*says: str) -> dict:
    m: dict = {}
    for s in says:
        m = meal_talk.merge(m, meal_talk.facts(s, m))
    return m


def test_main_and_sides_are_separate():
    m = _meal("메인은 생선으로 하고 곁들임은 채소로", "기름진 건 빼줘")
    md, _chips, rows = meal_talk.answer(m)
    assert "**메인 (하나 고르기)**" in md and "**곁들임" in md
    assert rows[0]["dish"] == "고등어구이" and not {r["dish"] for r in rows} & meal_set.GREASY


def test_fixed_main_stays():
    m = _meal("메인은 이미 수육으로 정했어. 곁들임만 세 가지, 네 명 먹어")
    md, _chips, rows = meal_talk.answer(m)
    assert m["main"] == "수육" and m["people"] == 4 and len(rows) == 3
    assert "정하신 대로" in md and "수육" not in {r["dish"] for r in rows}
    m = meal_talk.merge(m, meal_talk.facts("하나는 불 안 쓰고 하나는 팬으로 할래", m))
    assert not m.get("no_tools")  # 불을 못 쓴다는 말이 아니다
    tools = [r["tools"] for r in meal_talk.answer(m)[2]]
    assert [] in tools and any("팬" in t for t in tools)


def test_plan_swaps_only_one_meal():
    m = _meal("목금토 저녁을 둘이 해결할 거야")
    before = [r["dish"] for r in meal_talk.answer(m)[2]]
    assert m["days"] == ["목요일", "금요일", "토요일"] and len(set(before)) == 3
    m["slots"] = before
    after = [r["dish"] for r in meal_talk.answer(meal_set.swap("두 번째 끼니는 순한 걸로 바꿔줘", m))[2]]
    assert after[0] == before[0] and after[2] == before[2] and after[1] != before[1]
    m = meal_talk.merge(m, meal_talk.facts("금요일만 넷이야", m))
    assert m["people"] == 2 and m["day_people"] == {"금요일": 4}


def test_allergy_is_not_called_safe():
    assert "원재료명" in meal_set.allergy("손님이 새우 알레르기가 있어")
    assert meal_set.allergy("알레르기는 없어") == ""


def test_budget_is_not_claimed_to_fit():
    m = meal_talk.merge(_meal("메인 하나랑 곁들임 하나로 짜줘"), {"money": "2만원 이하"})
    assert "확인하지 못했어요" in meal_talk.answer(m)[0]
