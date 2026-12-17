"""맞히기 놀이 중의 뜻밖의 말 — 상품 검색으로 보내지 않고 받는다 (2026-12-17 사용자 요청). AI 는 부르지 않고 기록한 답을 쓴다."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.chat import guess, guess_talk
from app.services.nlu import llm_client
from tests.dialog_eval.world import World

SAVED = json.loads((Path(__file__).parent / "fixtures" / "guess_read_2026_12_17.json").read_text(encoding="utf-8"))


def state(**kw):
    return {"guess": {**guess._state("x"), "step": "guess", "last": "쿠키", "tries": 1, **kw}}


def say(text, reader=None, **kw):
    return guess.step(text, state(**kw), "s", reader=reader)


def recorded(sent):
    return SAVED["ai"][json.loads(sent)["문장"]]


@pytest.fixture
def play(sqlite_db):
    def run(*says):
        w = World(sqlite_db)
        return [w.ask(s) for s in says]

    return run


@pytest.mark.parametrize(
    "text, part",
    [
        ("바삭한 것보다 씹는 재미가 있었으면", "쫄깃한 쪽"),
        ("영화 주인공 된 기분으로 먹고 싶어", "근사한 한 끼"),
        ("그냥 그 느낌 있잖아", "못 잡았어요"),
        ("달콤하지만 단 건 싫어", "뜻일까요"),
        ("칼로리는 없고 배는 꽉 차는 거", "하나만 고른다면"),
        ("너는 뭐 먹고 싶은데?", "직접 먹지는 못하지만"),
        ("그건 말 안 할래", "넘길게요"),
        ("오늘 비트코인 전망 어때?", "먹을 것 담당"),
        ("너 몇 살이야?", "사람이 아니라"),
        ("틀리면 뭐 줄 건데?", "밥은 못 사 드리지만"),
        ("바보 아니야?", "감을 덜"),
        ("이 음식 칼로리 얼마야?", "음식이 정해져야"),
        ("기분 안 좋아", "그런 날이 있죠"),
        ("안녕", "안녕하세요"),
    ],
)
def test_unexpected_words_stay_in_the_game(play, text, part):
    got = play("내 마음을 맞춰봐", text)[1]
    assert got["stage"] == "guess" and not got["queries"] and part in got["text"]


def test_stop_and_new_request(play):
    got = play("내 마음을 맞춰봐", "그만하고 사과 찾아줘", "바삭한 과자 추천해 줘")
    assert got[1]["queries"] == ["사과"] and got[2]["queries"][0] == "바삭한 과자"


def test_clash_answer_is_used(play):
    got = play("내 마음을 맞춰봐", "달콤하지만 단 건 싫어", "너무 달지 않게", "내 조건 정리해 줘")
    assert "달콤한" in got[3]["text"] and "너무 달콤한 것은 말고" in got[3]["text"]
    got = play("내 마음을 맞춰봐", "달콤하지만 단 건 싫어", "단맛은 아예 빼 줘", "내 조건 정리해 줘")
    assert "달콤한 것 빼고" in got[3]["text"]


def test_facts_are_not_made_up():
    md = say("이 음식 칼로리 얼마야?")["md"]
    assert "쿠키" in md and not any(c.isdigit() for c in md)


def test_wandering_off_gets_one_easy_question():
    g, said = state(), []
    for t in ("오늘 주식 어때?", "축구 누가 이겼어?", "노래 불러줘"):
        out = guess.step(t, g, "s")
        g, said = {"guess": out["guess"]}, [*said, out["md"]]
    assert "담당" in said[0] and "하나만 빼 볼까요" in said[2] and "그냥 추천해 줘" in out["chips"]


def test_recorded_ai_reading():
    """실제 AI 답 33개 — 종류와 맛 낱말이 뜻에서 벗어나지 않는다."""
    bad = []
    for w in SAVED["want"]:
        what, tags = guess_talk.read(recorded, w["text"], None)
        ok = what is None or (what in w["kinds"] or what == "home" and "vague" in w["kinds"])
        if not ok or set(tags) & set(w["never"]) or (what == "hint" and w["any"] and not set(tags) & set(w["any"])):
            bad.append((w["text"], what, tags))
    assert len(bad) <= 1, bad


def test_ai_reading_is_our_guess_not_their_condition():
    out = say("입안에서 사르르 사라지는 거", recorded)
    assert "알아들었는데" in out["md"] and out["guess"]["want"] == {} and out["guess"]["lean"]["texture"] == ["soft"]


def test_ai_says_new_request_then_leave():
    assert say("양파 껍질 쉽게 까는 법", recorded)["kind"] == "close"


@pytest.mark.parametrize(
    "answer",
    [
        None,
        [],
        {},
        {"kind": "buy", "confidence": "high"},
        {"kind": "tease", "confidence": "low"},
        {"kind": "hint", "tags": "soft", "confidence": "high"},
    ],
)
def test_bad_ai_answers_fall_back(answer):
    out = say("에헤라 둥실둥실", lambda _t: answer)
    assert out["kind"] == "say"


def test_ai_down_falls_back():
    def boom(_t):
        raise TimeoutError

    assert "알아듣지 못했어요" in say("에헤라 둥실둥실", boom)["md"]


def test_rules_first_ai_only_for_the_rest():
    def never(_t):
        raise AssertionError("AI 를 부르지 않는다")

    for t in ("바삭한 거", "정답!", "완전 반대", "쿠키 찾아줘", "그만할래", "바보 아니야?", "모르겠어"):
        guess.step(t, state(), "s", reader=lambda x: never(x))


def test_customer_sentence_never_goes_to_deepseek():
    assert "guess_read" in llm_client.CUSTOMER_FAST_TASKS and llm_client.THINKING_BY_TASK["guess_read"] is False
