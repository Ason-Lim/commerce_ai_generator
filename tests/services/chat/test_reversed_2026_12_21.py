"""2026-12-21 — 손님이 말한 것과 반대로 적거나 답하던 여덟 가지와 비슷한 말투 (told_now.py 외)."""

from __future__ import annotations

import pytest

from app.services.chat import budget, domain, talk_gate, told_now
from app.services.chat.service import _said_out
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS

COOKIES = [
    world_mod._cp("초코칩 쿠키 10개입", 6900, 601),
    world_mod._cp("버터쿠키 20개입", 15900, 602),
    world_mod._cp("쫀득쿠키 6개입", 9800, 603),
]


@pytest.fixture
def chat(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS, "쿠키": COOKIES})
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    return w


def state(w):
    return w.s._load(w.sid)[0]


# ── 알레르기가 아니라는 말 ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        "우유는 맛이 싫어. 알레르기는 아니야.",
        "알레르기나 유당 문제는 아니에요",
        "알러지 있는 건 아닌데 새우는 별로야",
        "알레르기 때문은 아니고 그냥 싫어",
        "난 알레르기 없어. 쿠키 추천해줘",
    ],
)
def test_denied_allergy_is_not_health(text):
    got = domain.by_rules(text)
    assert got is None or got.domain != "health"


@pytest.mark.parametrize(
    "text",
    [
        "땅콩 알레르기 있어",
        "알레르기 아니야?",
        "혹시 알레르기 아닐까",
        "알레르기 없는 과자 추천",
        "알레르기가 아니라고 장담 못 해",
    ],
)
def test_real_allergy_stays_health(text):
    assert domain.by_rules(text).domain == "health"


def test_denied_allergy_leaves_no_caution(chat):
    r = chat.ask("달걀은 먹는데 우유는 맛이 싫어. 알레르기는 아니야.")
    st = state(chat)
    assert not st.get("check_label") and st["buy_conds"]["avoid"] == ["우유"] and not r["queries"]
    assert "알레르기가 있다고" not in chat.ask("쿠키 추천해줘")["text"]


# ── 올리고 내리는 예산 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "won"),
    [
        ("가격만 천 원 올려", 11000),
        ("예산 이천 원 올리고", 12000),
        ("5천원 더 쓸 수 있어", 15000),
        ("2천원만 낮춰줘", 8000),
        ("2천원 추가해도 돼", 12000),
        ("만 오천까지 올려도 돼", 15000),
    ],
)
def test_relative_budget(text, won):
    said, ask = told_now.budget_step(text, {"buy_conds": {"budget": "1만원 이하"}})
    assert not ask and budget.parse_budget(said)["max"] == won


def test_relative_budget_without_base_asks(chat):
    r = chat.ask("예산 천 원 올려줘")
    assert "얼마까지" in r["text"] and not (state(chat).get("buy_conds") or {}).get("budget")


def test_relative_budget_in_snack_talk(chat):
    chat.ask("단맛 있고 쫀쫀한 간식 좀. 택배비까지 만 원.")
    chat.ask("가격만 천 원 올려. 다른 조건은 손대지 말고.")
    assert state(chat)["tsnack"]["conds"]["cap"] == 11000


@pytest.mark.parametrize(
    ("text", "won"),
    [
        ("10만 원짜리 묶음 말고 2만 5천 원 안쪽으로", 25000),
        ("5만원은 부담되고 3만원 이하", 30000),
        ("3만원 이하", 30000),
        ("천오백 원 이하", 1500),
    ],
)
def test_rejected_amount_is_not_the_budget(text, won):
    assert budget.parse_budget(text)["max"] == won


# ── 전자레인지 ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text", ["전자레인지는 점검 중이라 못 써", "전자레인지 고장났어", "렌지가 없어", "전자레인지 말고"]
)
def test_no_microwave(text):
    c = talk_gate.remember(text, {"heat_only": True})
    assert c["no_microwave"] and "heat_only" not in c


@pytest.mark.parametrize(
    "text", ["전자레인지만 있고 가스레인지는 없어", "전자레인지밖에 없어", "전자레인지에 돌리면 돼"]
)
def test_microwave_is_available(text):
    c = talk_gate.remember(text, {"no_microwave": True})
    assert c["heat_only"] and "no_microwave" not in c


# ── 인원·1인당 금액 ──────────────────────────────────────────────────────────────────────────────────────────────
def test_people_follow_the_talk():
    c: dict = {}
    for text, n in [
        ("친구 네 명이 와. 나까지 다섯 명 저녁이야", 5),
        ("그런데 한 명은 해산물을 안 좋아해", 5),
        ("손님 한 명 더 온대. 인원만 바꿔줘", 6),
        ("두 명은 못 온대", 4),
    ]:
        c = talk_gate.remember(text, c)
        assert c["people"] == n, text


def test_more_people_without_a_base_is_not_claimed(chat):
    r = chat.ask("손님 한 명 더 온대")
    assert "모두 몇 명" in r["text"] and not (state(chat).get("buy_conds") or {}).get("people")


def test_per_person_budget():
    c = talk_gate.remember("동호회 열여덟 명이 하나씩 먹을 건데 인당 천오백 원 넘기면 안 돼", {})
    assert c["budget"] == "27,000원 이하" and c["unit_cap"]["won"] == 1500
    assert talk_gate.remember("두 명 더 온대", c)["budget"] == "30,000원 이하"
    assert "budget" not in talk_gate.remember("아침 다섯 번 먹을 걸 사고 싶어. 한 번에 이천 원 정도", {})
    cards = [{"title": "쿠키 6개입", "price": 9800}, {"title": "쿠키 20개입", "price": 15900}]
    assert "**넘어요.**" in talk_gate.packs_md(cards, 18, c["budget"])
    assert "넘어요" not in talk_gate.packs_md(cards, 18)


# ── 지우지 마 · 나중에 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text", ["비교 기록은 지우지 마", "우선 후보 지정은 취소. 비교 기록은 지우지 마.", "후보 목록은 삭제하지 말아줘"]
)
def test_keep_is_not_a_deletion_request(chat, text):
    assert domain.by_rules(text) is None or domain.by_rules(text).domain != "privacy"
    r = chat.ask(text)
    assert "접수" not in r["text"] and not r["queries"]


@pytest.mark.parametrize("text", ["내 기록 지워줘", "대화 기록 지워줘", "제 정보 삭제해 주세요"])
def test_real_deletion_request_stays_privacy(text):
    assert domain.by_rules(text).domain == "privacy"


def test_later_is_not_answered_now(chat):
    names = {"홍화씨오일": "홍화씨오일"}
    got = told_now.later("홍화씨오일 관심 늘어난 이유도 나중에 볼 주제로 남겨둬. 지금 조사하지는 마.", names)
    assert got == {"name": "홍화씨오일", "goal": "왜 뜨는지"}
    assert told_now.later("홍화씨오일 왜 떠?", names) is None
    st = told_now.remember(dict(got, kind="later"), {})
    assert st["later"] == [got]


# ── 빼 달라는 재료 ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "query", "out"),
    [
        ("쿠키나 약과로. 초콜릿 들어간 건 싹 빼고", "쿠키", ["초콜릿"]),
        ("견과류 빼고 과자", "과자", ["견과류"]),
        ("사과 말고 배 추천", "배", []),
        ("껍질 없는 새우", "새우", []),
        ("설탕 없는 잼", "잼", []),
    ],
)
def test_said_out(text, query, out):
    assert _said_out(text, query) == out


@pytest.mark.parametrize(
    "text",
    [
        "쿠키 추천해 줘. 초콜릿 들어간 건 싹 빼고.",
        "초콜릿 뺀 쿠키 찾아줘",
        "초콜릿이 안 들어간 쿠키 추천해줘",
        "쿠키 보여줘 초콜릿 들어간 건 전부 빼고",
    ],
)
def test_excluded_food_is_not_recommended(chat, text):
    r = chat.ask(text)
    titles = [i["title"] for i in r["items"]]
    assert titles and not any("초코" in t for t in titles) and r["queries"] == ["쿠키"]
