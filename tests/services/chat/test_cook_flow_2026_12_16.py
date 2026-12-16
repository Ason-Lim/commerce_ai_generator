"""2026-12-16 사용자 PDF('해물파전 조리 상담으로 돌아갈게') · GPT 검토 — 자연스럽게 이어지는 조리 상담.

통과 기준(검토안 6절): 애매한 말은 기록을 바꾸지 않고 하나만 묻기 · 정정과 새 관찰 나누기 · 되풀이 줄이기 · 복귀는 최신 상태 한 줄.
답 문장만이 아니라 저장 상태와 상품 검색 호출 수도 대조한다.
"""

from __future__ import annotations

import pytest

from tests.services.chat import test_kitchen_gate_2026_12_11 as KG

START = ["해물파전 굽는 중인데 처음부터 눅눅해.", "바로 지글지글했어"]
NEXT = [*START, "다음 장은 어떻게 해?"]


class Talk:
    def __init__(self, db):
        self.svc, self.shop = KG.recipe_svc.__wrapped__(db)
        self.sid, self.r = None, None

    def __call__(self, *msgs, search=False):
        for m in msgs:
            n = len(self.shop.calls)
            self.r = self.svc.handle(self.sid, message=m)
            self.sid = self.r["session_id"]
            assert search or len(self.shop.calls) == n, m           # 조리 상담은 상품을 찾지 않는다
        return self.md

    @property
    def md(self):
        return "\n\n".join(b["data"]["md"] for b in self.r["blocks"] if b["type"] in ("text", "notice"))

    @property
    def chips(self):
        return [c for b in self.r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]

    @property
    def state(self):
        return self.svc._load(self.sid)[0]

    @property
    def tip(self):
        return self.state["cook_tip"]


@pytest.fixture
def talk(sqlite_db):
    return Talk(sqlite_db)


def test_first_answer_is_now_action_and_one_question(talk):
    md = talk(START[0])
    assert "지금 팬에 있는 전은" in md and md.count("?") == 1 and "다음 장" not in md and "철망" not in md
    assert len(md) < 130


def test_answer_moves_to_the_next_question(talk):
    md = talk(*START)
    assert "소리가 났군요" in md and "가운데가 두껍거나 물기가 모여 있나요?" in md and "키친타월" not in md
    assert talk.state["pending"]["id"] == "center_state"


def test_next_piece_gives_only_what_to_change(talk):
    md = talk(*NEXT)
    assert "물기를 닦고" in md and "얇게" in md and "팬 온도만 원인으로" in md
    assert "\n- " not in md and "?" not in md and "새미네" not in md      # 전체 팁·불필요한 확인 질문 없음
    second = talk("다음 장은 어떻게 해?")
    assert second != md and "물기를 닦고" not in second                    # 되풀이하지 않는다


def test_unclear_observation_asks_and_keeps_record(talk):
    md = talk(*NEXT, "한동안 조용했어.")
    assert "새로 부친 장" in md and "고치신 건가요" in md and talk.chips == ["새로 부친 장이야", "아까 답을 고칠게"]
    assert talk.tip["answers"]["sizzle"] == "sizzled" and not talk.tip.get("corrected")
    assert talk.state["kitchen"]["sessions"]["해물파전"]["answers"]["sizzle"] == "sizzled"     # 기억도 덮어쓰지 않음


@pytest.mark.parametrize("said", ["아까 답을 잘못했어.", "아까 답을 고칠게", "고친 거야", "첫 번째 장 이야기야"])
def test_confirmed_as_correction(talk, said):
    md = talk(*NEXT, "한동안 조용했어.", said)
    assert "첫 번째 장은 **반죽을 넣고 한동안 소리가 없었던 것**으로 고쳤어요" in md
    assert talk.tip["answers"]["sizzle"] == "quiet" and not talk.tip.get("pieces")
    assert talk.state["kitchen"]["sessions"]["해물파전"]["answers"]["sizzle"] == "quiet"


@pytest.mark.parametrize("said", ["새로 부친 장이야", "두 번째 장이야", "방금 부친 거야"])
def test_confirmed_as_new_piece(talk, said):
    md = talk(*NEXT, "한동안 조용했어.", said)
    assert "두 번째 장은" in md and "따로 적어 둘게요" in md
    assert [p["answers"].get("sizzle") for p in talk.tip["pieces"]] == ["sizzled", "quiet"]


def test_new_request_closes_the_question(talk):
    talk(*NEXT, "한동안 조용했어.")
    talk("부침가루 추천해 줘", search=True)
    assert talk.r["stage"].startswith("shopping") and talk.tip["answers"]["sizzle"] == "sizzled"


def test_fix_request_finds_the_observation(talk):
    md = talk(*START, "아까 말한 걸 고칠게.")
    assert "어떤 점을 고칠까요" in md and "한동안 조용했어" in talk.chips
    assert "고쳤어요" in talk("한동안 조용했어") and talk.tip["answers"]["sizzle"] == "quiet"


def test_same_words_for_second_piece_are_a_new_record(talk):
    md = talk(START[0], "한동안 조용했어", "이번 두 번째 장도 조용했어.")
    assert "두 번째 장은" in md and "첫 번째 장과 같은 상황" in md
    assert [(p["n"], p["answers"]["sizzle"]) for p in talk.tip["pieces"]] == [(1, "quiet"), (2, "quiet")]


SOUP = "이제 마른오징어무국 2인분 준비할래. 해물파전 기록은 남겨 둬."


def test_switch_acknowledges_both_requests_first(talk):
    md = talk(*NEXT, SOUP)
    assert md.startswith("**해물파전 기록은 남겨 두고**, **마른오징어무국 2인분**을 준비할게요.")
    assert "보지 않았어요" not in md and "없어" not in md and "해물파전 상담으로 돌아갈게" in talk.chips


def test_pancake_words_while_preparing_soup_ask_which_dish(talk):
    md = talk(*NEXT, SOUP, "겉은 바삭한데 가운데가 축축해.")
    assert "아까 해물파전 이야기인가요?" in md and "정해 둔 안내" not in md and "상품은" not in md
    assert talk.tip["answers"]["stages"] == ["from_start"]                       # 아직 적지 않는다
    md = talk("응, 파전 이야기야.")
    assert "첫 번째 장인가요, 새로 부친 장인가요" in md
    md = talk("두 번째 장이야.")
    assert "두 번째 장의 상태로 따로 적어 둘게요" in md and "지금도 팬에서 굽고 있나요?" in md
    assert talk.tip["pieces"][1] == {"n": 2, "answers": {"stages": ["wet_center"]}}
    assert talk.state["dish_ctx"]["dish"] == "마른오징어무국"                     # 준비 기록은 그대로


def test_no_means_the_soup(talk):
    talk(*START, SOUP, "가운데가 축축해")
    md = talk("아니, 마른오징어무국 이야기야")
    assert "마른오징어무국** 이야기군요" in md and talk.state["cook_focus"] == "마른오징어무국"
    assert talk.tip["answers"]["stages"] == ["from_start"]
    assert "국간장" in talk("국물이 싱거워")


def test_come_back_shows_latest_state_only(talk):
    md = talk(*NEXT, SOUP, "겉은 바삭한데 가운데가 축축해.", "응, 파전 이야기야.", "두 번째 장이야.", "해물파전 조리 상담으로 돌아갈게.")
    assert "해물파전 상담으로 돌아왔어요" in md and "두 번째 장의 **가운데가 축축하다**고" in md
    assert "고치셨" not in md and "굽는 중" not in md and "첫 번째 장" not in md      # 지난 '굽는 중'을 지금이라고 하지 않음
    status = next(b["data"] for b in talk.r["blocks"] if b["type"] == "cook_status")
    assert status["piece"] == "두 번째 장" and [h["label"] for h in status["history"]] == ["첫 번째 장", "두 번째 장"]
    assert "앞뒤로 다시 구워" in talk("다 구워서 꺼냈어")


def test_return_to_soup_prep_without_search(talk):
    md = talk(*START, SOUP, "해물파전 상담으로 돌아갈게", "이제 마른오징어무국 이어서 할래")
    assert "마른오징어무국 2인분 준비로 돌아왔어요" in md and talk.state["cook_focus"] == "마른오징어무국"


def test_short_state_and_detail(talk):
    md = talk(*NEXT, "한동안 조용했어.", "새로 부친 장이야", "지금 상태만 간단히 알려줘.")
    assert "두 번째 장" in md and "첫 번째" not in md and "고치" not in md and "\n" not in md
    md = talk("자세히 설명해 줘.")
    assert md.index("팬 예열") < md.index("얇게 펴기") and md.count("\n- ") >= 4      # 조용했으니 예열부터 · 제한을 푼다


def test_good_result_is_recorded(talk):
    md = talk(*NEXT, "이번 장은 바삭해")
    assert "잘됐네요" in md and talk.tip["pieces"][1]["answers"] == {"result": "good"}


def test_failed_try_still_goes_to_alternatives(talk):
    md = talk("해물파전 부쳤는데 처음부터 눅눅해요.", "다 구워서 꺼냈어", "다음 장은 어떻게 해?", "다시 구웠는데 겉만 딱딱해졌어")
    assert "앞뒤로 다시 구워" not in md and talk.tip.get("tried")


@pytest.mark.parametrize("said", ["김치전이 처음부터 눅눅해", "부침가루는 집에 있어", "해물파전 레시피 알려줘"])
def test_other_requests_are_not_taken(talk, said):
    from app.services.chat import cook_flow

    talk(*NEXT)
    assert cook_flow.step(said, talk.state) is None


def test_editing_an_old_question_keeps_the_second_piece(talk):
    """화면의 [답 고치기] — 두 번째 장 이야기 중이어도 첫 장의 답만 고친다."""
    talk(START[0])
    ask = next(b["data"]["ask"] for b in talk.r["blocks"] if b["type"] == "chips")
    talk(START[1], "다음 장은 어떻게 해?", "이번 장도 눅눅해", "바로 지글지글했어")
    ref = {k: ask[k] for k in ("qid", "dish", "round")}
    talk.r = talk.svc.handle(talk.sid, message="한동안 조용했어", ask_ref=ref)
    assert "첫 번째 장은" in talk.md and "고쳤어요" in talk.md
    from app.services.chat import cook_flow

    assert [p["answers"]["sizzle"] for p in cook_flow.pieces(talk.tip)] == ["quiet", "sizzled"]


# ── 2026-12-16 14:56 사용자 화면: '가운데가 두꺼워'에 요령만 말하고 다음 질문이 없었다 ──────────────────


@pytest.mark.parametrize("said", ["가운데가 두꺼워", "물기가 모여 있어", "둘 다 아니야"])
def test_center_answer_keeps_the_talk_going(talk, said):
    md = talk(*START, said)
    assert md.rstrip("*").endswith("나아졌나요?") and md.count("?") == 1 and "고칠까요" not in md
    assert "다음 장" not in md and "다음 장" in talk.r["blocks"][0]["data"]["more"]        # 다음 장 요령은 접어 둔다
    assert talk.chips == ["나아졌어", "그대로야", "다 구워서 꺼냈어"]


@pytest.mark.parametrize("path", [
    ["해물파전 굽는 중인데 처음부터 눅눅해.", "한동안 조용했어"],
    ["해물파전 부쳤는데 처음부터 눅눅해", "아직 굽고 있어"],
    ["해물파전 굽는 중인데 처음부터 눅눅해.", "소리 안 나던데", "물기가 모여 있어", "그대로야"],
    [*START, "가운데가 두꺼워", "그대로야", "그대로야"],
    [*START, "가운데가 두꺼워", "나아졌어"],
    [*START, "가운데가 두꺼워", "다 구워서 꺼냈어"],
])
def test_every_step_ends_with_a_question_and_buttons(talk, path):
    md = talk(*path)
    assert md.rstrip("*").endswith("?") and talk.chips


def test_more_pieces_or_the_end(talk):
    md = talk(*START, "가운데가 두꺼워", "나아졌어", "응, 이어서 부칠 거야")
    assert "더 작고 얇게" in md and talk.tip["next_asked"]
    talk.sid = None
    assert "맛있게 드세요" in talk(*START, "가운데가 두꺼워", "나아졌어", "아니, 마지막 장이야")


@pytest.mark.parametrize("said", ["아직 굽고 있어", "다 구워서 꺼냈어"])
def test_undercooked_is_never_told_to_stop_cooking(talk, said):
    md = talk(*NEXT, "속이 덜 익은 느낌이야")
    assert "속이 덜 익은 건" in md and "축축" not in md                    # 말한 그대로 되묻기
    md = talk("새로 부친 장이야", said)
    assert "속까지" in md and "드시지 마세요" in md
    md = talk("그대로야")
    assert "속까지" in md and "단면이 위로" not in md
    assert "드시지 않는 편이" in talk("그대로야")


def test_vague_piece_record_is_korean(talk):
    md = talk(*NEXT, "이번 장도 눅눅해", "바로 지글지글했어", "장별로 나눠서 보여 줘")
    assert "**두 번째 장**: 눅눅함" in md and "soggy" not in md


# ── 2026-12-16 15:16 사용자 화면: 바삭하게 끝난 두 번째 장에 새 증상을 붙이고, '굽는 중'이라는데 또 물었다 ─────


GOOD = [*START, "가운데가 두꺼워", "나아졌어", "응, 이어서 부칠 거야", "이번 장은 바삭해"]


def test_symptom_after_a_good_piece_is_the_next_piece(talk):
    md = talk(*GOOD, "해물파전 굽는 중인데 처음부터 눅눅해.")
    assert "세 번째 장 이야기군요" in md and "지금도 팬에서 굽고 있나요" not in md and "바로 지글지글했나요" in md
    assert [p["n"] for p in talk.tip["pieces"]] == [1, 2, 3] and talk.tip["pieces"][1]["answers"] == {"result": "good"}
    md = talk("소리 안 나던데")
    assert "팬이 덜 달궈졌던 것" in md and "가운데가 두껍거나 물기가 모여 있나요" in md
    md = talk("가운데가 두꺼워")
    assert "눌러 펴고" in md and md.rstrip("*").endswith("나아졌나요?")
    assert talk.tip["pieces"][2]["answers"] == {"stages": ["from_start"], "sizzle": "quiet", "center_state": "thick"}
    assert talk.tip["answers"]["sizzle"] == "sizzled"                          # 첫 장은 그대로


def test_said_cooking_is_not_asked_again(talk):
    talk(*NEXT, "지금 굽는 중인데 가운데가 축축해")
    md = talk("새로 부친 장이야")
    assert "두 번째 장 이야기군요" in md and "지금도 팬에서" not in md


def test_piece_records_have_no_raw_values(talk):
    md = talk(*GOOD, "해물파전 굽는 중인데 처음부터 눅눅해.", "소리 안 나던데", "둘 다 아니야", "장별로 나눠서 보여 줘")
    assert "**두 번째 장**: 바삭하게 됨" in md and "가운데는 괜찮음" in md and "good" not in md and "둘 다 아니야" not in md


@pytest.mark.parametrize("said, want", [("장별로 나눠서 보여 줘", "장별 기록이에요"), ("지금 상태만 간단히 알려줘.", "처음부터 눅눅하다"),
                                        ("다음 장은 어떻게 해?", "더 작고 얇게"), ("별로야", "한 번 더 뒤집어")])
def test_questions_while_waiting_are_not_answers(talk, said, want):
    assert want in talk(*START, "가운데가 두꺼워", said)


# ── 2026-12-16 15:28 사용자 PDF: 한 줄을 건너뛰고 말해도 이어져야 한다 ─────────────────────────────


GOING = [*START, "가운데가 두꺼워", "나아졌어", "응, 이어서 부칠 거야"]


def test_pdf_after_saying_yes_the_next_words_are_the_new_piece(talk):
    md = talk(*GOING, "해물파전 굽는 중인데 처음부터 눅눅해.")
    assert "두 번째 장 이야기군요" in md and "첫 번째 장인가요" not in md
    assert "가운데가 두껍거나 물기가" in talk("소리 안 나던데")
    assert "기름" in talk("둘 다 아니야")
    assert "다음 장도 이어서 부치시나요" in talk("다 구워서 꺼냈어")
    assert "맛있게 드세요" in talk("아니, 마지막 장이야")
    md = talk("장별로 나눠서 보여 줘")
    assert "**두 번째 장**: 처음부터 눅눅함 · 반죽을 넣고 한동안 조용했음 · 가운데는 괜찮음" in md and "굽는 중" not in md


def test_sizzle_instead_of_piece_number(talk):
    talk(*NEXT, "해물파전 굽는 중인데 처음부터 눅눅해.")           # 이어서 부친다는 말이 없었다 — 어느 장인지 묻는다
    assert "첫 번째 장인가요" in talk.md
    assert "팬이 덜 달궈졌던" in talk("소리 안 나던데")
    assert talk.tip["pieces"][1]["answers"] == {"stages": ["from_start"], "sizzle": "quiet"}


def test_neither_is_not_a_correction(talk):
    md = talk(*NEXT, "한동안 조용했어", "둘 다 아니야")
    assert "그대로 둘게요" in md and "고칠까요" not in md and talk.tip["answers"]["sizzle"] == "sizzled"
    assert "맛있게 드세요" in talk("아니, 마지막 장이야")


WORDS = ["해물파전 굽는 중인데 처음부터 눅눅해.", "바로 지글지글했어", "한동안 조용했어", "소리 안 나던데", "가운데가 두꺼워",
         "물기가 모여 있어", "둘 다 아니야", "나아졌어", "그대로야", "다 구워서 꺼냈어", "아직 굽고 있어", "응, 이어서 부칠 거야",
         "아니, 마지막 장이야", "이번 장은 바삭해", "이번 장도 눅눅해", "다음 장은 어떻게 해?", "새로 부친 장이야", "첫 번째 장이야",
         "가운데가 축축해", "속이 덜 익은 느낌이야", "지금 상태만 간단히 알려줘.", "장별로 나눠서 보여 줘", "잘 모르겠어"]


@pytest.mark.parametrize("seed", range(40))
def test_any_order_never_searches_or_opens_a_correction(talk, seed):
    """손님은 정해진 순서로 말하지 않는다 — 섞어 말해도 상품을 찾거나, 고치겠다고 하지 않았는데 고칠 점을 묻지 않는다."""
    import random

    rnd = random.Random(seed)
    talk(WORDS[0])
    for _ in range(14):
        said = rnd.choice(WORDS)
        md = talk(said)                                        # Talk 이 상품 검색 0회를 확인한다
        assert md.strip() and "어떤 점을 고칠까요" not in md, said
        assert not any(w in md for w in ("soggy", "quiet", "good", "neither", "None", "undercooked")), (said, md)
        ns = [p["n"] for p in talk.tip.get("pieces") or []]
        assert ns == sorted(set(ns)), ns


@pytest.mark.parametrize("path", [[START[0]], START, [*START, "가운데가 두꺼워"], [*START, "가운데가 두꺼워", "나아졌어"],
                                  [*START, "가운데가 두꺼워", "다 구워서 꺼냈어"], GOING, GOOD])
def test_undercooked_is_safe_anywhere(talk, path):
    md = talk(*path, "속이 덜 익은 느낌이야")
    if "속까지" not in md:                                     # 어느 장인지·지금 굽는지 먼저 물었으면 그 답 다음에는 꼭
        md = talk("새로 부친 장이야" if "몇 번째" in md or "첫 번째" in md else "아직 굽고 있어")
        md = md if "속까지" in md else talk("아직 굽고 있어")
    assert "속까지" in md and "드시지 마세요" in md


def test_progress_reads_the_words_not_the_letters(talk):
    md = talk(*START, "가운데가 두꺼워", "소리 안 나던데")
    assert "고치신 건가요" in md                                # '안'이 들어갔다고 '그대로'로 읽지 않는다
    talk.sid = None
    assert "더 작고 얇게" in talk(*START, "가운데가 두꺼워", "응, 이어서 부칠 거야")


def test_extra_symptom_while_asking_about_the_pan(talk):
    md = talk(START[0], "가운데가 축축해")
    assert "함께 적어 둘게요" in md and "잘 모르겠어요" not in md and "바로 지글지글했나요" in md
    assert talk.tip["answers"]["stages"] == ["from_start", "wet_center"]
    assert "소리" in talk("첫 번째 장이야") or "지글" in talk.md
    assert "sizzle" not in talk.tip["answers"]                  # 장 번호를 '첫째 보기'로 읽지 않는다
