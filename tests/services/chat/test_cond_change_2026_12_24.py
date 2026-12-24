"""이어지는 말에서 바뀐 조건만 고치고 나머지는 지킨다 (cond_change.py) — 2026-12-24 사용자 요청."""

from __future__ import annotations

import pytest

from app.services.chat import cond_change, cond_state


@pytest.fixture
def w(sqlite_db):
    from tests.dialog_eval.world import World

    return World(sqlite_db)


def _state(w) -> dict:
    return w.s._load(w.sid)[0]


def _lines(w) -> str:
    return " / ".join(cond_state.lines(_state(w)))


SEEING = {
    "turns": [{"stage": "shopping"}],
    "cond_hist": [{"food": "밀키트"}],
    "want_food": {"food": "밀키트", "taste": {}},
    "buy_conds": {"budget": "3만원 이하"},
}


@pytest.mark.parametrize(
    ("text", "ops"),
    [
        ("예산만 올려줘", {"ask_budget": "up"}),
        ("예산은 상관없어", {"no_budget": True}),
        ("유과로 바꿔줘", {"food": "유과"}),
        ("아니 그냥 떡으로 할래", {"food": "떡"}),
        ("사골 곰탕으로 볼게. 근데 3만 원 넘지 않게.", {"food": "사골 곰탕"}),
        ("같은 조건으로 양갱 찾아줘", {"food": "양갱"}),
        ("친구 선물로 바꿀래", {"who": "친구"}),
        ("새우는 빼고 예산은 40,000원까지 올려 줘", {"budget": True}),
        ("아까 예산으로 되돌려줘", {"old_budget": True}),
        ("방금 말한 조건 취소해 줘", {"undo": True}),
        ("조건 다 지우고 처음부터 다시", {"reset": True}),
        ("지금까지 조건만 다시 말해줘", {"show": True}),
    ],
)
def test_reads_only_what_changed(text, ops):
    assert cond_change.read(text, SEEING)["ops"] == ops


@pytest.mark.parametrize(
    "text",
    [
        "가격 낮은 순으로 보여줘",
        "2번으로 할게",
        "두 번째로 할래",
        "작은 걸로 바꿔줘",
        "사진으로 보여줘",
        "국내산으로 바꿔줘",
        "무료배송으로 보여줘",
        "레시피로 보여줘",
        "다른 걸로 보여줘",
        "선물용으로 바꿔줘",
        "그건 빼고 보여줘",
        "조건은 그대로 두고 왜 비싼지 알려줘",
        "유과로 바꾸면 얼마야?",
        "전라도식으로 할게",
        "너무 비싼 건 싫고, 배송비 포함 2만 원 안쪽으로",
    ],
)
def test_other_words_are_left_to_their_own_path(text):
    assert cond_change.read(text, SEEING) is None


def test_nothing_to_change_in_a_new_conversation():
    assert cond_change.read("유과로 바꿔줘", {}) is None


def test_budget_raise_without_a_number_is_asked_then_applied(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("견과류는 빼줘")
    r = w.ask("예산만 올려줘")
    assert r["stage"] == "cond_ask_budget" and not r["queries"] and "1만원" in r["text"] and "견과류" in r["text"]
    r = w.ask("만 오천 원")
    assert r["queries"] == ["과자"]
    assert "예산 1만 5천원 이하" in _lines(w) and "'견과류' 빼기" in _lines(w)


def test_only_the_food_changes(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("견과류는 빼줘")
    r = w.ask("젤리로 바꿔줘")
    assert r["queries"] == ["젤리"]
    assert all(x in _lines(w) for x in ("'젤리'", "예산 1만원 이하", "'견과류' 빼기"))


def test_going_back_opens_the_conditions_of_that_talk(w):
    w.ask("유과 만 오천 원 이하로 찾아줘")
    r = w.ask("그건 잠깐 두고 혼자 먹을 밀키트 찾아줘")
    assert "접어 두었어요" in r["text"] and "예산" not in _lines(w)
    r = w.ask("아까 유과 얘기로 돌아가자")
    assert r["queries"] == ["유과"]
    assert "예산 1만 5천원 이하" in _lines(w) and "혼자" not in _lines(w)


def test_excluded_food_stays_out_after_moving_and_coming_back(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("그건 잠깐 두고 밀키트 찾아줘")
    w.ask("새우는 빼줘")
    w.ask("아까 과자로 다시 가자")
    assert "'새우' 빼기" in _lines(w) and "'과자'" in _lines(w)


def test_back_to_something_never_seen_is_asked(w):
    w.ask("과자 만 원 이하로 찾아줘")
    r = w.ask("아까 양갱 얘기로 돌아가자")
    assert r["stage"] == "cond_back_unknown" and not r["queries"] and "과자" in r["text"]


def test_a_new_person_does_not_inherit_the_taste(w):
    w.ask("부모님 드릴 한과 3만 원 이하 찾아줘")
    w.ask("너무 달지 않은 걸로")
    w.ask("친구 선물로 바꿀래")
    got = _lines(w)
    assert "드릴 분: 친구" in got and "예산 3만원 이하" in got and "'한과'" in got and "단 " not in got


def test_taste_can_be_allowed_again(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("단 건 싫어")
    assert "너무 단" in _lines(w)
    w.ask("단맛은 조금 있어도 돼")
    assert "너무 단" not in _lines(w) and "예산 1만원 이하" in _lines(w)


def test_budget_goes_back_and_goes_away(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("2만 원으로 바꿔줘")
    w.ask("아까 예산으로 되돌려줘")
    assert "예산 1만원 이하" in _lines(w)
    w.ask("예산은 상관없어")
    assert "예산" not in _lines(w) and "'과자'" in _lines(w)


def test_undo_takes_back_only_the_last_change(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("견과류는 빼줘")
    r = w.ask("방금 말한 조건 취소해 줘")
    assert "견과류**도 다시" in r["text"]
    assert "견과류" not in _lines(w) and "예산 1만원 이하" in _lines(w)


def test_reset_clears_everything(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("견과류는 빼줘")
    r = w.ask("조건 다 지우고 처음부터 다시")
    assert not r["queries"] and _lines(w) == ""


def test_summary_tells_food_and_taste(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("바삭한 걸로")
    r = w.ask("지금까지 조건만 다시 말해줘")
    assert all(x in r["text"] for x in ("과자", "1만원 이하", "바삭"))


def test_history_keeps_no_customer_sentence(w):
    w.ask("과자 만 원 이하로 찾아줘")
    w.ask("새우 알레르기가 있어서 새우는 빼줘")
    w.ask("젤리로 바꿔줘")
    hist = str(_state(w)["cond_hist"])
    assert "알레르기" not in hist and "찾아줘" not in hist


def test_searching_without_dairy_looks_for_the_snack(w):
    r = w.ask("유제품 없는 간식 찾아줘")
    assert r["queries"] == ["과자", "견과류", "떡 간식"] and "'유제품' 빼기" in _lines(w)
