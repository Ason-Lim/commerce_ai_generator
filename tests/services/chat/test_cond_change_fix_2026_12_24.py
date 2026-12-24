"""PR 300을 실제 AI로 재며 찾은 세 가지 (2026-12-24) — 바라는 것을 빼기로 읽음, 유제품의 치즈, '달지 않은'을 상품 이름으로 찾음."""

import pytest

from app.services.chat import follow_ai, out_say, want_food

CTX = {"앞 답": "상품 목록을 보여 줌", "보여 준 상품 수": 3, "조건": []}


def _ask(word):
    return lambda _t: {"relation": "follow", "op": "exclude", "word": word, "confidence": "high"}


@pytest.mark.parametrize(
    ("say", "word", "ok"),
    [
        ("국물 있는 거로 먹고 싶은데, 너무 맵지 않았으면 좋겠어.", "국물", False),
        ("새우 들어간 게 좋아. 매운 건 빼줘", "새우", False),
        ("국물 있는 건 빼줘", "국물", True),
        ("견과류 들어간 건 말고 보여줘", "견과류", True),
        ("땅콩, 새우는 빼줘", "땅콩", True),
        ("얼큰한 종류는 사양할게", "얼큰한", True),
    ],
)
def test_exclude_only_what_was_refused(say, word, ok):
    got, _how = follow_ai.read(_ask(word), say, CTX)
    assert (got == {"op": "exclude", "word": word}) if ok else got is None


@pytest.mark.parametrize(
    ("name", "out"),
    [
        ("체다 치즈볼 과자 100g", True),
        ("우유 식빵", True),
        ("버터 쿠키", True),
        ("땅콩버터 500g", False),
        ("버터넛 스쿼시", False),
        ("쌀과자 200g", False),
        ("밀크씨슬 차", False),
    ],
)
def test_dairy_covers_cheese_and_milk(name, out):
    assert bool(out_say._rx("유제품").search(name)) is out


@pytest.mark.parametrize("say", ["너무 달지 않은 걸로", "달지 않은 걸로", "너무 맵지 않은 걸로"])
def test_not_sweet_is_a_condition_not_a_name(say):
    got = want_food.conditions_only(say)
    assert got and got["taste"].get("avoid")
