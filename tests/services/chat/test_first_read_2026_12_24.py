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
    for other in ("deepseek", "anthropic"):  # 손님 문장은 OpenAI(와 우리 기계의 ollama)로만
        with pytest.raises(LLMConfigError):
            fr.client({**env, "FIRST_READ_PROVIDER": other})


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
    md = fr.calc_md(fr.validate(_ok(act="calc", **row), "12개 한 묶음이거나 낱개일 때 셈해 줘")[0])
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
    assert (
        r["stage"] == "shopping" and r["queries"] == ["약과"] and len(w.asked) == 1
    )  # 쿠키는 상품이 없어 약과로 넘어갔다
    assert st["buy_conds"]["budget"] and st["talk_read"]["place"] == "야간 근무"


# ── 셋째 측정에서 찾은 문제 ─────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("food", "say", "spoil"),
    [
        ("고등어", "고등어가 좀 물러졌는데 먹어도 되나", "spoiled"),
        ("자두", "자두가 물러졌는데 먹어도 되나", "soft"),
        ("자두", "자두를 밖에 뒀는데 먹어도 되나", "old"),
    ],
)
def test_cut_and_eat_is_only_for_soft_produce(food, say, spoil):
    assert fr.validate(_ok(act="eat_safe", food=food, spoil="soft"), say)[0]["spoil"] == spoil


def test_another_food_does_not_get_the_last_foods_answer(sqlite_db):
    w = _world(
        sqlite_db, _ok(act="eat_safe", food="자두", spoil="soft"), _ok(act="eat_safe", food="고등어", spoil="old")
    )
    w.ask("자두가 물러졌는데 먹어도 되나")
    r = w.ask("그럼 어제부터 밖에 있던 고등어는 어때 먹어도 될까")
    assert "잘라" not in str(r) and "소비기한" in str(r)


@pytest.mark.parametrize(
    ("say", "avoid", "keep"),
    [
        ("단맛은 조금 있어도 돼", ["호두"], []),
        ("호두는 괜찮더라", [], ["덜 달고"]),
        ("땅콩도 빼줘", ["호두"], ["덜 달고"]),
    ],
)
def test_let_go_everywhere(say, avoid, keep):
    st = {"talk_read": {"avoid": ["호두"], "keep": ["덜 달고"]}, "buy_conds": {"out": ["호두"]}}
    got = fr.sync(st, say)
    assert (got["talk_read"].get("avoid") or [], got["talk_read"].get("keep") or []) == (avoid, keep)
    assert got["buy_conds"]["out"] == avoid


def test_only_the_narrow_kind_is_refused():
    got = fr.sync(
        {"talk_read": {"kinds": ["젤리"]}, "buy_conds": {"out": ["치즈"]}}, "치즈 중에서도 블루치즈만 빼면 될 듯"
    )
    assert got["buy_conds"]["out"] == ["블루치즈"] and got["talk_read"]["kinds"] == ["치즈"]


def test_missing_kinds_are_asked_once_more(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", place="산책"), _ok(act="find", place="산책", kinds=["양갱"]))
    r = w.ask("산책 나가면서 주머니에 넣을 만한 게 필요해")
    assert "양갱" in "".join(r["queries"]) and w.asked[1]["꼭"]


def test_new_head_count_keeps_the_price():
    st = {"talk_read": {"calc": {"count": "9*2", "count_unit": "개", "each_won": 700}}}
    assert fr.sums(fr.validate(_ok(act="calc", count="11*2"), "두 명 늘어서 열한 명이야", st)[0])["won"] == 15400


def test_budget_without_spaces_and_long_who():
    got, _ = fr.validate(
        _ok(act="find", keep=["이만원밑으로"], kinds=["양갱"]), "이사한집에보낼건데이만원밑으로좋은거있나"
    )
    assert got["cap"] == "2만원 이하" and got["keep"] == []
    got, _ = fr.validate(
        _ok(act="change", who="고모가 대신 받고 이모는 안 받으셔"), "고모가 대신 받고 이모는 안 받으셔"
    )
    assert got["who"] == "고모"


def test_cooking_time_is_not_compared():
    got, _ = fr.validate(
        _ok(act="compare", pair=["보리", "귀리"], say="보리는 알이 단단하고 구수합니다. 귀리는 더 오래 불려야 합니다."),
        "보리랑 귀리 불릴 때 뭐가 달라",
    )
    assert "오래" not in got["say"] and "포장" in fr.compare_md(got)


def test_reset_clears_everything(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야간 근무", avoid=["호두"], kinds=["약과"]))
    w.ask("야간 근무 때 집어 먹을 건데 호두는 빼고")
    r = w.ask("조건 다 지우고 처음부터 다시")
    assert "호두' 피하기" not in str(r) and not w.s._load(w.sid)[0].get("talk_read")


def test_days_are_not_forgotten_by_the_quote():
    from app.services.chat import quote

    assert quote.read("사흘 행사에 9명, 인당 하루 2개씩이면 총 몇 개야? 개당 700원으로 예산도", {}, None) is None


# ── 넷째 측정에서 찾은 문제 ─────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("say", ["오징어는 어떤가요? 새우랑 달라서 괜찮은 거죠?", "그럼 조개는 먹어도 될까요"])
def test_never_says_ok_after_an_allergy_talk(sqlite_db, say):
    w = World(sqlite_db)
    w.ask("새우 알레르기 있는 친구랑 먹을 거라 새우는 절대 안 돼요")
    r = w.ask(say)
    assert r["stage"] == "domain_health" and not r["queries"]


def test_named_food_is_not_swapped():
    got, _ = fr.validate(_ok(act="find", who="이모", kinds=["유과", "강정"]), "이모 드릴 한과 4만 원 이하 찾아줘")
    assert got["kinds"][0] == "한과" and got["named"]
    got, _ = fr.validate(_ok(act="find", avoid=["빵"], kinds=["누룽지"]), "빵 대신 뭔가 찾아줘")
    assert got["kinds"] == ["누룽지"]


def test_allowed_part_is_looked_for():
    got, _ = fr.validate(
        _ok(act="change", avoid=["얼린"], keep=["얼린 망고"], kinds=["사과"]),
        "냉동 과일 중에서도 얼린 망고는 괜찮아. 그건 넣어",
    )
    assert got["avoid"] == [] and got["kinds"][0] == "얼린 망고"


def test_other_kinds_stay_refused():
    got = fr.sync(
        {"talk_read": {"avoid": ["안에 팥 든 것"]}, "buy_conds": {"out": ["팥", "완두팥"]}},
        "완두팥은 괜찮더라 다른 팥만 빼자",
    )
    assert got["buy_conds"]["out"] == ["팥"] and "안에 팥 든 것" in got["talk_read"]["avoid"]


def test_sweet_pick_is_asked_again_when_they_want_salty():
    state = {"talk_read": {"kinds": ["쿠키"]}, "want_food": {"food": "쿠키"}}
    assert fr.lacking(_ok(act="change", keep=["짭조름한"]), "짭조름한 쪽이 낫겠어", state)
    assert not fr.lacking(_ok(act="change", kinds=["김부각"]), "짭조름한 쪽이 낫겠어", state)
    assert not fr.lacking(_ok(act="change", who="이모"), "이모가 받을 거야", state)


def test_glued_budget_is_a_ceiling():
    got, _ = fr.validate(_ok(act="find", keep=["이만원"], kinds=["양갱"]), "이사한집에보낼건데이만원밑으로좋은거있나")
    assert got["cap"] == "2만원 이하"


def test_refused_sweet_is_not_wanted():
    from app.services.chat import trend_snack

    assert not trend_snack.follow_words("아까 그 짠 거 단 거 뺀 조건 그대로")["sweet"]
    assert trend_snack.follow_words("단 거 보여줘")["sweet"]


def test_not_ok_is_not_ok():
    got, _ = fr.validate(_ok(act="change", avoid=["가지"], drop=["'오이' 빼기"]), "오이는 절대 안 돼 가지도 안 돼")
    assert got["avoid"] == ["가지"] and got["drop"] == []
    st = {"talk_read": {"avoid": ["오이"]}, "buy_conds": {"out": ["오이"]}}
    assert fr.sync(st, "오이는 안 돼요")["buy_conds"]["out"] == ["오이"]


# ── 다섯째 측정에서 찾은 문제 ───────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("say", "avoid", "keep", "want"),
    [
        (
            "이동 중에 하나씩 먹을 거 찾는데 비린 건 싫고",
            ["비린 건"],
            ["이동 중에 하나씩 먹을 거"],
            (["비린 건"], ["이동 중에 하나씩 먹을 거"]),
        ),
        ("낱개 포장 품목 알려 주세요", ["낱개 포장"], [], ([], ["낱개 포장"])),
        ("동생이차에서먹을거야가루날리는건빼줘", [], ["가루 날리는"], (["가루 날리는"], [])),
    ],
)
def test_wish_and_refusal_are_not_flipped(say, avoid, keep, want):
    got, _ = fr.validate(_ok(act="change", avoid=avoid, keep=keep), say)
    assert (got["avoid"], got["keep"]) == want


def test_snack_with_a_budget_is_not_a_sum():
    got, _ = fr.validate(
        _ok(act="calc", count="7", count_unit="명", cap_won=40000, split=7), "일곱 명이 먹을 과자 예산 사만 원"
    )
    assert (got["act"], got["kinds"], got["people"]) == ("find", ["과자"], 7)


def test_rejected_draft_is_asked_again():
    say, rows = "옆자리에 붕어빵 돌린다고 단톡에 남길 말 짧게", []

    def ask(row):
        rows.append(json.loads(row))
        return _ok(act="write", draft=say if len(rows) == 1 else "붕어빵 따뜻할 때 하나씩 가져가세요!")

    got, _ = fr.read(ask, say, {})
    assert got["draft"].startswith("붕어빵") and rows[1]["꼭"]


def test_leftover_packs_use_the_last_count():
    state = {"talk_read": {"calc": {"count": "7*2", "count_unit": "봉"}}}
    got, _ = fr.validate(_ok(act="calc", count="5-7*2", pack=5), "한 상자 다섯 봉이면 남는 건", state)
    assert fr.sums(got)["left"] == 1


def test_taken_out_taste_is_not_wanted():
    from app.services.chat import taste_pref

    assert "sweet" not in (taste_pref.read("단 거 뺀 조건 그대로") or {}).get("want", [])
