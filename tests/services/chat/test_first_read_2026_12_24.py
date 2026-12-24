"""첫 문장부터 말뜻을 읽는 시험판 (chat/first_read.py) — 규칙 쪽 검사. AI 는 정해 둔 답으로 대신한다."""

import json

import pytest

from app.services.chat import first_read as fr
from app.services.nlu.llm_client import LLMConfigError
from tests.dialog_eval.regression.flows_1221d.measure_1221d import World


def _ok(**kw):
    return {"confidence": "high", **kw}


def test_words_not_in_the_sentence_are_dropped():
    got, how = fr.validate(
        _ok(act="find", who="동생", place="대기실", avoid=["견과류"], people=6, kinds=["미니 약과", "간식"]),
        "동생 공연 끝나고 대기실에 먹을 거 좀 놓으려고요",
    )
    assert how == "find" and got["who"] == "동생" and got["place"] == "대기실"
    assert got["avoid"] == [] and got["people"] is None and got["kinds"] == ["미니 약과"]


def test_kinds_never_hold_what_was_refused():
    got, _ = fr.validate(
        _ok(act="find", avoid=["초콜릿"], kinds=["초콜릿 쿠키", "소주", "누룽지"]), "초콜릿만 싫어. 씹을 거 없나"
    )
    assert got["kinds"] == ["누룽지"]


@pytest.mark.parametrize(
    ("expr", "value"),
    [("12*3*2", 72), ("10*2500/4", 6250), ("2*3*2-2", 10), ("__import__('os')", None), ("9**9", None), ("1/0", None)],
)
def test_we_do_the_sums(expr, value):
    got = fr._expr(expr)
    assert (got[1] if got else None) == value


@pytest.mark.parametrize(
    "out",
    [None, {}, {"act": "nope"}, {"act": "find", "confidence": "low"}, _ok(act="other"), _ok(act="write", draft="http://a.b 보세요"),
     _ok(act="cook", have=["밥"], ideas=[]), _ok(act="compare", pair=["보리차", "옥수수차"], say="보리차는 혈당에 좋은 효과가 있어요")],
)  # fmt: skip
def test_unsure_or_unsafe_reading_goes_the_old_way(out):
    assert fr.validate(out, "밥이랑 보리차 옥수수차 이야기")[0] is None


@pytest.mark.parametrize(
    "say", ["밀키트 2만 원 이하로 찾아줘", "과자 추천해줘", "2번으로 할게", "네", "새우 알레르기가 있어서 새우는 빼줘"]
)
def test_ai_is_not_called(say):
    assert not fr.worth(say, {})


@pytest.mark.parametrize("say", ["동생 공연 끝나고 대기실에 먹을 거 좀 놓으려고요", "쌀이랑 간장 달걀뿐이야"])
def test_ai_is_called(say):
    assert fr.worth(say, {})


def test_model_is_chosen_by_settings_only():
    env = {"OPENAI_API_KEY": "k", "CUSTOMER_LLM_PROVIDER": "openai"}
    assert fr.client(env).provider == "openai"
    c = fr.client({**env, "FIRST_READ_PROVIDER": "ollama", "FIRST_READ_MODEL": "gemma-test"})
    assert (c.provider, c._model_name()) == ("ollama", "gemma-test")
    with pytest.raises(LLMConfigError):
        fr.client({**env, "FIRST_READ_PROVIDER": "deepseek"})


def _world(db, *outs):
    w, rows = World(db), iter(outs)
    w.asked = []

    def ask(text):
        w.asked.append(json.loads(text))
        return next(rows)

    w.s.first_reader = ask
    return w


def test_conditions_stay_through_small_talk(sqlite_db):
    w = _world(
        sqlite_db,
        _ok(act="find", new=True, who="동생", place="공연 끝나고 대기실", kinds=["미니 약과", "쿠키"]),
        _ok(act="change", who="스태프", people=6, drop=["드릴 분: 동생"], kinds=["쿠키"]),
        _ok(act="chat"),
    )
    w.ask("동생 공연 끝나고 대기실에 먹을 거 좀 놓으려고요")
    w.ask("아 동생은 먼저 간대요 남아 있는 스태프 여섯 명이 먹을 거예요")
    r = w.ask("근데 오늘 날씨 너무 춥다")
    st = w.s._load(w.sid)[0]
    assert r["stage"] == "fr_chat" and not r["queries"]
    assert (
        st["cond_who"]["who"] == "스태프"
        and st["talk_read"]["people"] == 6
        and st["talk_read"]["place"] == "공연 끝나고 대기실"
    )
    assert "드릴 분: 동생" in w.asked[1]["지금 조건"]["조건"]


def test_broken_ai_falls_back(sqlite_db):
    w = World(sqlite_db)

    def boom(_t):
        raise TimeoutError

    w.s.first_reader = boom
    say = "동생 공연 끝나고 대기실에 먹을 거 좀 놓으려고요"
    assert w.ask(say)["stage"] == World(sqlite_db).ask(say)["stage"]
