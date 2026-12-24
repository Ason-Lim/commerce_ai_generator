"""찾던 식품을 기억하고 피하겠다는 식품은 찾지 않는다 (want_food.py), '고소했으면'은 맛이다 — 2026-12-23 새 문장 측정."""

from __future__ import annotations

import pytest

from app.services.chat import domain, want_food


@pytest.fixture
def w(sqlite_db):
    from tests.dialog_eval.world import World

    return World(sqlite_db)


@pytest.mark.parametrize(
    "text",
    [
        "그렇다고 밍밍한 건 말고 고소했으면.",
        "고소했으면 좋겠어",
        "더 고소할 것 같은 걸로",
        "이거 고소할까?",
        "고소하고 바삭한 과자",
    ],
)
def test_nutty_taste_is_not_a_lawsuit(text):
    assert not domain.DISPUTE.search(text)


@pytest.mark.parametrize(
    "text", ["판매자를 고소할 거예요", "쿠팡 고소했어요", "고소하겠습니다", "고소장 낼 거야", "사기로 고소했습니다"]
)
def test_real_lawsuit_is_still_a_dispute(text):
    assert domain.DISPUTE.search(text)


@pytest.mark.parametrize(
    ("text", "out"),
    [
        ("견과류는 싫고, 덜 달고 짭짤한 걸로 바꿔줘.", ["견과류"]),
        ("떡은 말고 다른 걸로.", ["떡"]),
        ("달콤하고 쫀득한 간식 찾아줘. 크림 많은 건 싫어.", ["크림"]),
        ("쿠키 보여줘 초콜릿 들어간 건 전부 빼고", ["초콜릿"]),
        ("견과 자체는 좋은데 조각 씹히는 건 별로야.", []),
        ("견과류 싫은 건 아니야", []),
        ("짜고 매운 건 별로야", []),
        ("배가 싫다는 건 아닌데 칼 꺼내기가 귀찮아.", []),
        ("늦게까지 과제하는데 한 번에 많이 말고 조금씩 먹을 거 찾아줘.", []),
    ],
)
def test_split_reads_what_to_avoid(text, out):
    assert want_food.split(text)[0] == out


@pytest.mark.parametrize("text", ["프레첼 만 원 이하로", "초콜릿 말고 사탕 찾아줘", "만 원 이하면 얼마나 돼?"])
def test_new_food_or_question_is_not_a_condition(text):
    assert want_food.conditions_only(text) is None


def test_food_is_kept_when_nothing_was_found(w):
    assert w.ask("단백질 간식 찾아줘")["queries"] == ["단백질 간식"]
    r = w.ask("만 원 안쪽으로")
    assert r["queries"] == ["단백질 간식"] and "1만원 이하" in r["text"]
    r = w.ask("퍽퍽한 건 빼줘")
    assert r["queries"] == ["단백질 간식"] and "1만원 이하" in r["text"] and "퍽퍽한 것 피하기" in r["text"]


def test_tastes_add_up(w):
    w.ask("저녁 간식 추천해줘")
    w.ask("단 건 별로고 바삭한 게 좋아")
    r = w.ask("그중에서도 기름진 느낌은 싫어")
    assert all(x in r["text"] for x in ("저녁 간식", "바삭", "너무 단 것", "느끼한 것"))


def test_avoided_food_is_not_searched(w):
    w.ask("배송비 포함해서 1만 5천 원 이하로 사무실에서 먹을 간식 찾아줘.")
    r = w.ask("견과류는 싫고, 덜 달고 짭짤한 걸로 바꿔줘.")
    assert r["queries"] and not any("견과" in q for q in r["queries"])
    assert not any("견과" in i["title"] or "아몬드" in i["title"] for i in r["items"])
    assert w.ask("프레첼로 보여줘. 아까 말한 예산 안에서.")["queries"] == ["프레첼"]  # 12-24: 조사를 떼고 앞의 조건을 지킨다


def test_avoided_food_without_a_topic_is_asked_back(w):
    w.ask("오늘 저녁 뭐 먹지")
    r = w.ask("샐러드 말고 따뜻한 음식으로.")
    assert not any("샐러드" in q for q in r["queries"])


def test_sweet_typo_is_avoided(w):
    w.ask("단백질 간식 찾아줘")
    r = w.ask("달달한건뺴고")
    assert "너무 단 것은 피하기" in r["text"] and not any("달콤" in q for q in r["queries"])


def test_dairy_free_snack_goes_on(w):
    assert w.ask("유제품 없는 간식")["queries"] == ["간식"]  # 12-24: 유제품은 빼기로 적고 간식을 찾는다
    assert w.ask("치즈 들어간 거 왜 나와. 유제품 빼라니까")["queries"] == ["간식"]
    r = w.ask("같은 조건으로 달달한 것만")
    assert r["queries"][-1] == "간식" and "'유제품' 빼기" in r["text"]


def test_excluded_ingredient_is_kept_for_the_next_turn(w):
    w.ask("과자 추천해줘. 견과류 들어간 건 빼")
    r = w.ask("달달한 쪽으로")
    assert "'견과류' 빼기" in r["text"] and "달콤" in r["text"]


def test_allergy_is_never_written_down(w):
    for text in ("단백질 간식 찾아줘", "견과류 알레르기 있어서 견과류는 빼줘", "만 원 안쪽으로"):
        w.ask(text)
        st = w.s._load(w.sid)[0]
        # 2026-12-24 사용자 결정: 빼 달라고 한 식품 이름은 그 대화 동안 적어 두고, 알레르기라는 말은 남기지 않는다
        assert "알레르기" not in str(st) and "견과" not in str(st.get("want_food") or {})
    assert st["buy_conds"]["out"] == ["견과류"]
