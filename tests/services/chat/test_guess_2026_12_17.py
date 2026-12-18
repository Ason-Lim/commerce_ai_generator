"""'내 마음을 맞춰봐' — 묻고, 추측하고, 반응으로 방향을 바꾼다 (2026-12-17 사용자 승인)."""

from __future__ import annotations

import pytest

from app.services.chat import followup, guess
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp


@pytest.fixture
def play(sqlite_db, monkeypatch):
    cookies = [_cp("초코칩 쿠키 200g", 3900, 901), _cp("버터 쿠키 200g", 4500, 902)]
    monkeypatch.setitem(world_mod.EXTRA, "쿠키", cookies)

    def run(*says):
        w = World(sqlite_db)
        return [w.ask(s) for s in says]

    return run


def last_guess(got):
    """추측한 음식 이름 — 답에서 굵게 쓴 마지막 이름."""
    return next(f for f in guess.foods() if f"**{f['name']}**" in got["text"])


@pytest.mark.parametrize(
    "text",
    [
        "내 마음을 맞춰봐",
        "내가 먹고 싶은 걸 맞춰봐",
        "내 마음 맞혀 봐",
        "먹고 싶은 거 맞혀봐",
        "나 뭐 먹고 싶게?",
        "오늘 내 입맛 찾아줘",
        "심심해 놀아줘",
    ],
)
def test_starts(text):
    assert guess.starts(text)


@pytest.mark.parametrize(
    "text",
    [
        "입맛에 맞춰 사과 추천해 줘",
        "부모님 입맛에 맞춰줘",
        "예산에 맞춰 골라 줘",
        "입이 심심해",
        "심심한데 간식 추천해 줘",
        "간을 맞춰 줘",
        "사과 추천해 줘",
        "",
    ],
)
def test_not_a_game(text):
    assert not guess.starts(text)


def test_two_questions_then_guess_then_search(play):
    got = play(
        "내가 먹고 싶은 걸 맞춰봐.",
        "배는 안 고픈데 뭔가 먹고 싶어.",
        "바삭한 거.",
        "달콤한 쪽인데 초콜릿은 싫어.",
        "쿠키! 그런데 너무 달지는 않았으면.",
        "살 거 찾아줘. 5천 원 이하.",
    )
    assert [g["stage"] for g in got[:5]] == ["guess"] * 5 and not any(g["queries"] or g["items"] for g in got[:5])
    assert "첫 추측" in got[2]["text"] and "crisp" in last_guess(got[2])["tags"]
    f = last_guess(got[3])
    assert {"crisp", "sweet"} <= set(f["tags"]) and f["name"] != "초콜릿"
    assert "확인하기 어려워요" in got[4]["text"]  # 단맛의 세기를 안다고 하지 않는다
    assert got[5]["queries"] == ["쿠키"] and [i["title"] for i in got[5]["items"]] == ["버터 쿠키 200g"]


def test_mood_is_not_treated(play):
    got = play(
        "내 마음을 맞춰봐",
        "음식으로 맞춰봐. 오늘 좀 지쳤어.",
        "따뜻했으면 좋겠어.",
        "우동은 아닌데. 얼큰한 건 싫어.",
        "맞아. 죽 먹고 싶었나 봐.",
    )
    assert "정확히 읽을 수는 없" in got[0]["text"]
    assert not any(w in g["text"] for g in got for w in ("치료", "나아", "풀어 줘", "위로"))
    f = last_guess(got[3])
    assert f["name"] != "우동" and "spicy" not in f["tags"] and "hot" in f["tags"]
    assert "채소죽" in got[4]["text"]


def test_no_question_opposite_and_closer(play):
    got = play("내가 먹고 싶은 걸 맞춰봐. 질문하지 말고.", "완전 반대.", "가까워. 새콤한 거.", "자몽!")
    assert "첫 추측" in got[0]["text"] and "인가요, **" not in got[0]["text"]
    a, b = last_guess(got[0]), last_guess(got[1])
    assert not ({"hot", "cold"} & set(a["tags"]) & set(b["tags"]))
    assert "sour" in last_guess(got[2])["tags"]
    assert "**자몽**" in got[3]["text"]


def test_wrong_guesses_do_not_repeat_and_give_up(play):
    got = play("내 마음 맞혀 봐", "든든하게 먹고 싶어", "얼큰한 거", *["아니야"] * 5)
    names = [last_guess(g)["name"] for g in got[2:7]]
    assert len(set(names)) == 5 and "졌어요" in got[7]["text"]


def test_dunno_gives_three(play):
    got = play("내 마음 맞혀 봐", "모르겠어", "그냥 추천해 줘")
    assert "서로 다른 후보" in got[1]["text"] and got[2]["stage"].startswith("shopping")


def test_leave_any_time(play):
    assert play("내 마음 맞혀 봐", "사과 추천해 줘")[1]["queries"] == ["사과"]
    got = play("내 마음 맞혀 봐", "그만할래", "딸기 추천해 줘")
    assert got[1]["stage"] == "guess_end" and got[2]["queries"]


def test_heavy_words_stop_the_game(play):
    sad = play("내 마음 맞혀 봐", "너무 우울해")[1]
    assert sad["stage"] == "guess_end" and "멈출게요" in sad["text"]
    assert play("내 마음 맞혀 봐", "죽고 싶어")[1]["stage"] == "domain_emergency"
    assert play("내 마음 맞혀 봐", "땅콩 알레르기 있어")[1]["stage"] == "domain_health"


def test_laugh_is_not_searched(play):
    got = play("내 마음 맞혀 봐", "ㅋㅋㅋ", "ㅋㅋㅋㅋ")
    assert [g["stage"] for g in got] == ["guess"] * 3


def test_only_said_words_are_avoided():
    assert guess.read("비슷한데 아니야")["avoid"] == [] and guess.read("이번에도 아니야")["avoid"] == []
    assert guess.read("질문하지 말고")["avoid"] == []
    assert guess.read("과자는 싫어")["avoid"] == ["과자"]
    assert guess.read("안 단 거")["nots"] == ["sweet"]


def test_chocolate_family_is_excluded():
    """'초콜릿 빼고' 뒤에 '초코칩 쿠키'가 남았다."""
    cards = [{"title": "초코칩 쿠키"}, {"title": "버터 쿠키"}]
    assert followup.exclude_view(cards, "초콜릿") == [{"title": "버터 쿠키"}]


def test_food_table():
    for f in guess.foods():
        assert f["tags"] and all(t in guess.DIM_OF for t in f["tags"]), f["name"]


# ── 2026-12-17 밤: 사용자 시나리오 문서에서 고른 것 ──
def test_review_document_flow(play):
    got = play(
        "존맛탱 추천해 줘.",
        "모르겠어. 네가 맞혀봐.",
        "배는 안 고파.",
        "달콤하고 바삭한 거.",
        "초콜릿은 빼 줘.",
        "너무 달지 않은 걸로 5천 원 이하.",
        "내가 원하는 조건 다시 말해봐.",
    )
    assert all(g["stage"] == "guess" and not g["queries"] for g in got)
    assert "첫 추측" in got[1]["text"]
    said = got[6]["text"]
    assert all(w in said for w in ("가볍게", "달콤한", "바삭한", "초콜릿 빼고", "너무 달콤한 것은 말고", "5천 원 이하"))
    assert "아직 정해진 건 아니" in said  # AI 추측을 손님의 선택으로 바꿔 말하지 않는다


def test_budget_said_earlier_is_used(play):
    got = play("내 마음 맞혀 봐", "쿠키", "5천 원 이하로", "찾아줘")
    assert got[3]["queries"] == ["쿠키"] and got[3]["stage"].startswith("shopping")


@pytest.mark.parametrize(
    "text", ["바삭한 거 추천해 줘", "달콤하고 바삭한 게 먹고 싶어.", "차갑고 새콤한 간식이 먹고 싶어."]
)
def test_taste_without_food_name_opens_the_game(play, text):
    got = play(text)[0]
    assert got["stage"] == "guess" and not got["queries"]


@pytest.mark.parametrize(
    "text", ["바삭한 과자 추천해 줘", "달콤한 간식 추천해 줘", "시원한 물냉면", "단감 추천해 줘", "순한 커피"]
)
def test_food_name_is_searched(text):
    assert not guess.taste_only(text)


@pytest.mark.parametrize("food", ["만두", "수박", "나물", "하루나"])
def test_new_food_request_leaves_the_game(play, food):
    """'수박 추천해 줘'의 '수'를 지워 놀이의 추측(김부각)으로 찾던 잘못."""
    assert play("내 마음 맞혀 봐", f"{food} 추천해 줘")[1]["queries"] == [food]


def test_reject_one_food_then_the_taste(play):
    got = play("달콤하고 바삭한 게 먹고 싶어.", "쿠키는 아니야.", "아니, 생각해 보니 단 것도 싫어.", "김부각 좋다.")
    assert {"sweet", "crisp"} <= set(last_guess(got[1])["tags"]) and last_guess(got[1])["name"] != "쿠키"
    f = last_guess(got[2])
    assert "crisp" in f["tags"] and "sweet" not in f["tags"]
    assert "**김부각**" in got[3]["text"]


def test_drink_cook_effect_and_ordinal(play):
    got = play("내 마음 맞혀 봐", "시원한 거 마시고 싶어")
    assert "drink" in last_guess(got[1])["tags"]
    assert guess._food(last_guess(play("내 마음 맞혀 봐", "집에서 만들래")[1])["name"])["cook"]
    assert "근거는 없어요" in play("내 마음 맞혀 봐", "따뜻한 거", "먹으면 기분도 좋아질까?")[2]["text"]
    got = play("내 마음 맞혀 봐", "모르겠어", "두 번째")
    assert "찾았네요" in got[2]["text"]


# ── 2026-12-17 22:24 사용자 화면: '내가 무얼 먹고 싶을까?'를 못 알아듣고 첫인사로 돌아갔다 ──
@pytest.mark.parametrize(
    "text",
    [
        "내가 무얼 먹고 싶을까?",
        "나 뭐 먹고 싶어 하는 것 같아?",
        "내가 지금 뭐가 당길까?",
        "오늘 뭐 먹지?",
        "내 속마음 알아?",
        "내가 무슨 생각 하는지 알아?",
        "나 뭐 좋아하게?",
    ],
)
def test_other_ways_to_say_guess_me(play, text):
    assert guess.starts(text)
    got = play("내 마음을 맞춰봐", text)[1]
    assert got["stage"] == "guess" and not got["queries"]


@pytest.mark.parametrize(
    "text", ["내가 무얼 먹고 싶을까?", "뭐일 것 같아?", "네가 생각하기엔 뭐 같아?", "너부터 말해봐", "한번 해봐"]
)
def test_asked_back_in_the_game_then_guess(play, text):
    """처음부터 다시 묻지 않고 바로 추측한다."""
    assert "추측은" in play("내 마음을 맞춰봐", text)[1]["text"]


def test_not_understood_twice_still_stays(play):
    got = play("내 마음을 맞춰봐", "집에 계란 있어", "뭔소리야", "시원한 과일 빼고")
    assert [g["stage"] for g in got] == ["guess"] * 4 and "하나만 빼 볼까요" in got[2]["text"]
    assert "cold" not in last_guess(got[3])["tags"]


@pytest.mark.parametrize("text", ["사과는 어떻게 보관해?", "두바이 초콜릿 아직 유행이야?", "김치찌개 끓이는 법 알려줘"])
def test_question_about_a_food_is_not_a_choice(play, text):
    """'사과는 어떻게 보관해?'를 사과를 골랐다고 받지 않는다."""
    assert play("내 마음을 맞춰봐", text)[1]["stage"] != "guess"


def test_opposite_is_our_guess_not_their_word(play):
    got = play("내 마음 맞혀 봐. 질문하지 말고", "완전 반대. 차가운 거.", "내 조건 정리해 줘")
    assert "**시원한**예요" in got[2]["text"]


def test_enough_conditions_skip_the_questions(play):
    got = play("바삭하고 짭짤한 간식 5천 원 이하로 찾아줘.")[0]
    assert got["stage"].startswith("brief") and got["conds"][:3] == ["5,000원 이하", "바삭한", "짭짤한"]
    assert 2 <= len(got["queries"]) <= 3 and all(
        {"crisp", "salty"} <= set(next(f for f in guess.foods() if f["query"] == q)["tags"]) for q in got["queries"]
    )


def test_long_request_keeps_taste_and_exclusion(play):
    got = play(
        "혼자 먹을 바삭한 간식 찾아줘. 초콜릿은 빼고, 짭짤한 맛으로 5천 원 이하.",
        "제일 저렴한 걸로.",
        "너무 큰 봉지는 싫어.",
    )
    assert "약과" not in got[0]["queries"] and {"바삭한", "짭짤한", "초콜릿 빼고", "5,000원 이하"} <= set(
        got[0]["conds"]
    )
    assert all({"바삭한", "짭짤한", "초콜릿 빼고", "5,000원 이하"} <= set(g["conds"]) for g in got[1:])


def test_named_food_is_not_swapped(play):
    assert "고구마 간식" in play("달콤한 고구마 간식 추천해줘")[0]["queries"][0]


def test_old_saved_game_still_works():
    assert guess.step(
        "바삭한 거",
        {
            "guess": {
                "step": "ask",
                "asked": 1,
                "tries": 0,
                "unk": 0,
                "noask": False,
                "last": None,
                "want": {},
                "fresh": [],
                "shown": [],
                "nots": [],
                "less": [],
                "avoid": [],
                "out": [],
                "seed": 1,
            }
        },
    )


def test_opposite_never_keeps_the_temperature():
    """첫 추측은 대화마다 달라서 맥에서 400번 중 16번 '완전 반대' 뒤에도 같은 온도였다 (2026-12-18)."""
    for i in range(400):
        a = guess.step("내가 먹고 싶은 걸 맞춰봐. 질문하지 말고.", {"turns": []}, f"s{i}")
        b = guess.step("완전 반대.", {"guess": a["guess"], "turns": [1]}, f"s{i}")
        ta, tb = (set(guess._food(x["guess"]["last"])["tags"]) for x in (a, b))
        assert not ({"hot", "cold"} & ta & tb), (i, a["guess"]["last"], b["guess"]["last"])


def test_closer_follows_the_new_hint():
    """'완전 반대' 뒤 '가까워. 새콤한 거.' — 온도 규칙이 새 힌트를 막지 않는다 (2026-12-18, 컨테이너에서 한 번 실패)."""
    for i in range(400):
        a = guess.step("내가 먹고 싶은 걸 맞춰봐. 질문하지 말고.", {"turns": []}, f"s{i}")
        b = guess.step("완전 반대.", {"guess": a["guess"], "turns": [1]}, f"s{i}")
        c = guess.step("가까워. 새콤한 거.", {"guess": b["guess"], "turns": [1, 2]}, f"s{i}")
        assert "sour" in guess._food(c["guess"]["last"])["tags"], (i, b["guess"]["last"], c["guess"]["last"])
