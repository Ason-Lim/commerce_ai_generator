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


# ── 첫 측정(2026-12-24)에서 찾은 문제 ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("say", "avoid", "got_avoid", "got_keep"),
    [
        ("손에 안 묻는 걸로 부탁해요", ["손에 안 묻는 걸로"], [], ["손에 안 묻는"]),
        ("새콤한 것만 보고 싶어", ["새콤한 것"], [], []),
        ("오이 들어간 거 빼고 볼래", ["오이 들어간 거"], ["오이"], []),
        ("삼만원 말고 2만원 밑으로", ["2만원 밑으로"], [], []),
    ],
)
def test_wishes_are_not_refusals(say, avoid, got_avoid, got_keep):
    got, _ = fr.validate(_ok(act="change", avoid=avoid), say)
    assert (got["avoid"], got["keep"]) == (got_avoid, got_keep)


@pytest.mark.parametrize(
    ("say", "drop", "left"),
    [
        ("오이도 빼줘", ["'가지' 빼기"], []),
        ("가지는 꼭 빼줘", ["'가지' 빼기"], []),
        ("가지는 넣어도 돼", ["'가지' 빼기"], ["가지"]),
        ("가지전은 괜찮고 다른 가지는 빼줘", ["'가지전' 빼기", "'가지' 피하기"], ["가지전"]),
        ("동생 말고 언니 줄 거야", ["드릴 분: 동생"], ["동생"]),
        ("예산은 상관없어", ["예산 3만원 이하"], []),
    ],
)
def test_conditions_are_let_go_only_when_said(say, drop, left):
    assert fr.validate(_ok(act="change", drop=drop), say)[0]["drop"] == left


@pytest.mark.parametrize(
    ("row", "words"),
    [
        ({"count": "7*3", "pack": 12, "pack_won": 8000}, ["21개", "2묶음", "3개 남아요", "16,000원"]),
        ({"count": "6", "each_won": 3000, "split": 4}, ["6개", "18,000원", "4,500원"]),
        ({"cap_won": 30000, "pack": 12, "pack_won": 8000}, ["3묶음", "36개", "6,000원 남아요"]),
        ({"count": "5*2", "each_won": 2500, "cap_won": 20000}, ["25,000원", "5,000원 모자라요"]),
    ],
)
def test_packs_and_money_are_counted_by_us(row, words):
    md = fr.calc_md(fr.validate(_ok(act="calc", **row), "셈해 줘")[0])
    assert all(w in md for w in words), md


def test_wish_beside_a_budget_is_read():
    state = {"want_food": {"food": "양갱"}}
    assert fr.worth("손 안 더러워지는 걸로 삼만원까지요", state)
    assert not fr.worth("3만 원 이하로", state) and not fr.worth("너무 달지 않은 걸로", state)


def test_echoed_request_is_not_a_draft():
    say = "옆집에 떡 돌린다고 문 앞에 붙일 쪽지 짧게"
    assert fr.validate(_ok(act="write", draft=say), say)[0] is None
    assert fr.validate(_ok(act="write", draft="떡 맛있게 드세요!"), say)[0]["draft"]
    assert fr.validate(_ok(act="write", draft="토요일에 귤 가져갈게요."), "모임에 토요일에 귤 가져갈게요라고 쓸 말")[0]


def test_sentence_made_by_rules_is_not_read():
    token = fr.SAID.set("혼자 먹을 거라 조금만 있으면 돼")
    try:
        assert not fr.worth("작은 구성부터 상황에 어울리게 골라 주세요", {})
    finally:
        fr.SAID.reset(token)


def test_degree_words_are_not_food():
    from app.services.chat import out_say

    assert out_say.words("너무 단 건 빼고요") == [] and out_say.words("냄새 강하게 나는 것도 빼 주세요") == []


def test_tools_told_later_are_not_searched(sqlite_db):
    w = _world(
        sqlite_db,
        _ok(act="cook", have=["감자"], ideas=[{"name": "감자조림", "how": "감자를 소금으로 간해 졸인다"}]),
        _ok(act="cook", tools=["찜기"]),
    )
    w.ask("새로 사지 말고 감자로 때우고 싶은데 뭐가 되려나")
    r = w.ask("아 찜기는 쓸 수 있어 그걸로 되려나")
    assert r["stage"] == "fr_cook" and not r["queries"]


# ── 둘째 측정에서 찾은 문제 ─────────────────────────────────────────────────────────────────────────────────────────


def test_only_food_and_the_named_food_first():
    got, _ = fr.validate(_ok(act="find", kinds=["디퓨저", "양갱"]), "돌잔치 답례로 뭐가 좋지")
    assert got["kinds"] == ["양갱"]
    got, _ = fr.validate(_ok(act="find", kinds=["쌀국수"], avoid=["건더기"]), "우동 먹고 싶은데 건더기는 말고")
    assert got["kinds"][0] == "우동" and got["named"]


def test_refusal_written_as_a_wish_is_moved():
    got, _ = fr.validate(
        _ok(act="change", keep=["국물 흐르거나", "촉촉한"]), "국물 흐르거나 뜨거운 건 눈치 보여. 촉촉한 걸로 호두 빼고"
    )
    assert got["avoid"] == ["국물 흐르거나"] and got["keep"] == ["촉촉한"]


def test_pantry_follows_what_ran_out():
    m = {"have": ["가지 두 개", "애호박 조금", "참치 한 캔"]}
    assert fr.pantry(m, [], ["다 떨어졌네"], "애호박 보니까 다 떨어졌네") == (["가지 두 개", "참치 한 캔"], ["애호박"])
    assert fr.pantry(m, ["참치랑 가지만"], [], "참치랑 가지만 쓸게")[0] == m["have"]


def test_religion_is_not_a_hospital_matter():
    say = "절에 다녀서 고기는 안 먹어"
    assert fr.validate(_ok(act="health", avoid=["고기"], kinds=["두부"]), say)[0]["act"] == "find"
    assert fr.validate(_ok(act="health", kinds=["두부"]), "수술 앞두고 뭐 먹지")[0]["act"] == "health"


def test_changed_price_keeps_the_count():
    state = {"talk_read": {"calc": {"count": "8", "count_unit": "줄", "each_won": 3000, "split": 4}}}
    got, _ = fr.validate(_ok(act="calc", count="3500", count_unit="원"), "한 줄에 삼천오백이래", state)
    assert fr.sums(got) | {} == {"n": 8, "won": 28000, "share": 7000}
    got, _ = fr.validate(_ok(act="calc", cap_won=20000), "이만 원이면 하나에 얼마까지 돼", state)
    assert fr.sums(got)["each_most"] == 2500


def test_plain_conditions_reuse_the_kinds_without_ai(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야간 근무", kinds=["쿠키", "약과"]))
    w.ask("야간 근무 때 책상에 두고 집어 먹을 게 필요해")
    r = w.ask("가격은 3만 원까지 괜찮아.")
    st = w.s._load(w.sid)[0]
    assert r["stage"] == "shopping" and "쿠키" in "".join(r["queries"]) and len(w.asked) == 1
    assert st["buy_conds"]["budget"] and st["talk_read"]["place"] == "야간 근무"
