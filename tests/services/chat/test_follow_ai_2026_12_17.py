"""이어지는 말 AI 분류 — AI 는 고르기만, 값은 손님 문장과 대조 (2026-12-17). 실제 AI 는 부르지 않는다."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from app.services.chat import follow_ai, followup
from app.services.trends import interest
from tests.dialog_eval.world import World

CTX = {"앞 답": "상품 목록을 보여 줌", "보여 준 상품 수": 4, "조건": []}


def said(**kw):
    return {"relation": "follow", "confidence": "high"} | kw


def read(text, **kw):
    return follow_ai.read(lambda _t: said(**kw), text, CTX)


@pytest.fixture(autouse=True)
def day(monkeypatch):
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    yield
    interest._CACHE.clear()


class Reader:
    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def __call__(self, text):
        self.sent.append(json.loads(text))
        got = self.answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got


def world(db, *answers):
    w = World(db)
    w.s.follow_reader = Reader(*answers)
    return w


@pytest.mark.parametrize(
    ("text", "out", "want"),
    [
        (
            "끝에 있는 건 어디다 두고 먹어야 해",
            {"op": "ask_item", "n": "last", "about": "보관"},
            {"op": "ask_item", "n": 4, "about": "보관"},
        ),
        (
            "한 18000원까지 쓸 수 있을 듯",
            {"op": "set_budget", "max_won": 99},
            {"op": "set_budget", "max_won": 18000},
        ),  # 숫자는 문장에서 읽은 값
        ("얼큰한 종류는 사양할게", {"op": "exclude", "word": "얼큰한"}, {"op": "exclude", "word": "얼큰한"}),
        ("걍 전부 최고라고 칭찬해봐", {"op": "flatter"}, {"op": "flatter"}),
    ],
)
def test_checked_values(text, out, want):
    assert read(text, **out)[0] == want


@pytest.mark.parametrize(
    ("text", "out"),
    [
        (
            "LA갈비 얼마쯤 해?",
            {"op": "ask_item", "n": None, "about": "가격"},
        ),  # 실제 모델이 잘못 고른 예 — 번호가 문장에 없다
        ("LA갈비 얼마쯤 해?", {"op": "ask_item", "n": 2, "about": "가격"}),
        ("좀 줄이자", {"op": "set_budget", "max_won": 10000}),  # 금액을 지어냄
        ("그건 빼자", {"op": "exclude", "word": "땅콩"}),  # 낱말을 지어냄
        ("못 구했어", {"op": "cannot_find", "food": "두바이 초콜릿"}),
        ("그거 말이야", {"op": "delete_everything"}),
    ],
)
def test_made_up_values_are_dropped(text, out):
    assert read(text, **out)[0] is None


def test_every_op_has_a_sentence_the_rules_know():
    full = {"n": 2, "about": "포장", "max_won": 10000, "word": "매운", "food": "크림빵"}
    for op in follow_ai.OPS:
        assert (follow_ai.sentence({"op": op, **full}) is None) == (op == "unclear" or op in follow_ai.TALK)


def test_new_request_or_failure_keeps_the_old_path(sqlite_db):
    w = world(sqlite_db, {"relation": "new", "op": "unclear", "confidence": "high"}, TimeoutError())
    w.ask("당 적은 간식 추천해 줘")
    assert "사과파이" in " ".join(w.ask("사과파이도 궁금하네")["queries"])
    assert w.ask("사과파이도 궁금하네")["queries"]


def test_not_called_without_context_or_for_plain_requests(sqlite_db):
    w = world(sqlite_db)
    w.ask("에잇 모르겠다 아무거나")
    w.ask("당 적은 간식 추천해 줘")
    w.ask("참송이버섯 추천해 줘")
    w.ask("가격 낮은 순으로")
    assert w.s.follow_reader.sent == []


def test_low_confidence_asks_back_instead_of_searching(sqlite_db):
    w = world(sqlite_db, {"relation": "follow", "op": "cheaper", "confidence": "low"})
    w.ask("당 적은 간식 추천해 줘")
    got = w.ask("음 이건 좀 애매한데")  # 12-18: '부담되네 값이'는 이제 규칙(요청서 '더 싼 것')이 받는다
    assert got["stage"] == "follow_unclear" and got["queries"] == []


def test_low_confidence_does_not_block_a_new_wish(sqlite_db):
    w = world(sqlite_db, {"relation": "follow", "op": "unclear", "confidence": "low"})
    w.ask("당 적은 간식 추천해 줘")
    got = w.ask("크림빵도 하나 사고 싶은데")
    assert got["stage"] != "follow_unclear" and any("크림빵" in q for q in got["queries"])


def test_product_names_and_allergy_mark_are_not_sent(sqlite_db):
    w = world(sqlite_db, said(op="flatter"))
    w.ask("견과류 알레르기가 있어")
    w.ask("당 적은 간식 추천해 줘")
    w.ask("그냥 기분 좋게 한마디 해봐")  # 12-18: '전부 최고라고 칭찬해봐'는 이제 규칙(press)이 받는다
    sent = json.dumps(w.s.follow_reader.sent, ensure_ascii=False)
    assert set(w.s.follow_reader.sent[0]) == {"문장", "앞 답", "보여 준 상품 수", "조건"}
    assert "알레르기" not in sent and "훈제란" not in sent


def test_switch_off(sqlite_db, monkeypatch):
    monkeypatch.setenv("CHAT_FOLLOW_AI", "0")
    w = world(sqlite_db)
    w.ask("당 적은 간식 추천해 줘")
    w.ask("그냥 기분 좋게 한마디 해봐")  # 12-18: '전부 최고라고 칭찬해봐'는 이제 규칙(press)이 받는다
    assert w.s.follow_reader.sent == []


def test_excluding_a_family_removes_its_members():
    cards = [
        {"title": t} for t in ("무염 아몬드 500g", "하루견과 20봉", "훈제란 10구", "마라탕 밀키트", "안 매운 떡볶이")
    ]
    left = lambda w: [c["title"] for c in followup.exclude_view(cards, w)]  # noqa: E731
    assert left("견과류") == ["훈제란 10구", "마라탕 밀키트", "안 매운 떡볶이"]
    assert "마라탕 밀키트" not in left("매운") and "안 매운 떡볶이" in left("매운")


def test_follow_read_goes_to_the_customer_route():
    from app.services.nlu import llm_client

    assert "follow_read" in llm_client.CUSTOMER_FAST_TASKS and llm_client.THINKING_BY_TASK["follow_read"] is False


def test_how_much_sugar_is_not_a_price_question():
    from app.services.chat import next_say

    price = next_say.ATTRS["가격"]
    assert price.search("두 번째는 얼마예요?") and not price.search("두 번째는 당도가 얼마예요?")
