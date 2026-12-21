"""연속 대화에서 저장된 상태가 맞는가 — 사용자 PDF(스테이크 · 주제 전환 · 홍화씨오일 · 간식) 2026-12-21.

답 문장보다 '무엇이 저장됐나'를 먼저 본다: 말하지 않은 값이 생기지 않는가, 한 주제의 조건이 다른 주제로 넘어가지 않는가.
"""

from __future__ import annotations

import pytest

from app.services.chat import meaning, snack_talk, topics, trend_why
from app.services.recipe_chat import ingredient_facts as facts
from tests.services.chat.state_scene_world import Talk

NAMES = ["소고기 등심", "굵은소금", "후추", "식용유", "버터", "마늘", "로즈메리(선택)"]
MATERIALS = [{"name": n} for n in NAMES]


def _facts(text: str) -> dict:
    return {f["name"]: f for f in facts.read(text, MATERIALS)}


def _conds(t: Talk) -> dict:
    return (t.state.get("tsnack") or {}).get("conds") or {}


# ── P0 ① 재료 · 수량 · 없음 ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        "부채살 400g 있고 두 조각이야. 버터는 없어",
        "버터는 없고 부채살 400g 두 조각 있어",
        "부채살 400g 두 조각 있는데 버터는 없어",
    ],
)
def test_amount_stays_with_its_own_ingredient(text):
    got = _facts(text)
    assert got["소고기 등심"]["use"] == "부채살" and got["소고기 등심"]["amount"][2] == "400g"
    assert got["소고기 등심"]["pieces"] == 2
    assert got["버터"]["status"] == "absent" and got["버터"]["amount"] is None


def test_not_buying_is_not_the_same_as_not_having():
    got = _facts("버터 사러 갈 생각은 없어. 지금 있는 식용유로 가능한 방향으로.")
    assert got["버터"]["no_buy"] and got["버터"]["status"] is None
    assert got["식용유"]["status"] == "have" and got["식용유"]["amount"] is None


@pytest.mark.parametrize("text", ["버터는 없어", "버터 50g 있어요", "버터 없으면 어떻게 해?", "목살 400g 있어"])
def test_simple_words_keep_the_old_path(text):
    """한 재료의 단순한 말·질문·다른 고기(돼지 목살)는 여기서 받지 않는다."""
    assert not facts.handles(text, facts.read(text, MATERIALS))


def test_piece_correction_changes_only_the_basis():
    assert facts.piece_fix("아, 한 조각 400g 아니고 두 조각 합쳐서.") == {
        "basis": "total",
        "pieces": 2,
        "amount": ("400", "g", "400g"),
    }
    assert facts.piece_fix("합쳐서가 아니라 각각 400g이야")["basis"] == "each"
    assert facts.piece_fix("버터는 없어") is None


def test_steak_conversation_keeps_every_fact(sqlite_db):
    t = Talk(sqlite_db)
    t.say("양식 스테이크 레시피 알려줘. 두 명 먹을 거야.")
    r = t.say("부채살 400g 있고 두 조각이야. 버터는 없어")
    assert "부채살 400g" in r["text"] and "버터 400g" not in r["text"]
    assert t.stock["버터"]["status"] == "absent" and not t.stock["버터"]["stock"]
    assert t.stock["소고기 등심"]["stock"] == "400g"
    before = {k: (v["status"], v["stock"]) for k, v in t.stock.items()}
    r = t.say("아, 한 조각 400g 아니고 두 조각 합쳐서.")
    assert "200g" in r["text"]
    assert {k: (v["status"], v["stock"]) for k, v in t.stock.items()} == before

    r = t.say("그럼 확인할 것부터 물어봐. 이미 말한 건 다시 묻지 말고.")
    assert "두께" not in r["text"].split("먼저 하나만")[1] and "실파" not in r["text"]
    t.say("한 명은 속에 붉은색 남는 걸 싫어해. 내 건 따로 하고.")
    t.say("버터 사러 갈 생각은 없어. 지금 있는 식용유로 가능한 방향으로.")
    assert t.stock["식용유"]["status"] == "have" and t.state["recipe_facts"]["no_buy"] == ["버터"]
    t.say("소스는 와인 없이. 달콤한 건 싫고.")
    r = t.say("세 명으로 바뀌었는데 고기는 더 안 살 거야.")
    assert r["calls"] == [] and t.state["servings"] == 3 and t.stock["소고기 등심"]["stock"] == "400g"
    r = t.say("최종 계획을 공통 준비와 사람별 굽기로 나눠줘.")
    for word in ("3명", "부채살 400g", "공통 준비", "사람별", "붉은 기 없이", "와인 없이", "63℃"):
        assert word in r["text"]
    assert "버터 20g" not in r["text"] and "버터를" not in r["text"]
    log = t.state["state_log"]
    assert all({"context_id", "field", "old", "new", "source_text", "source_type"} <= set(x) for x in log)
    assert any(x["field"] == "버터.no_buy" and "사러 갈 생각" in x["source_text"] for x in log)


# ── P0 ② 주제별 상태 ─────────────────────────────────────────────────────────────────────────────────────────────
def test_snack_budget_never_reaches_the_steak(sqlite_db):
    t = Talk(sqlite_db)
    t.say("달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.")
    snack = dict(_conds(t))
    t.say("잠깐, 잼과 스프레드는 뭐가 달라? 간식 조건은 남겨둬.")
    r = t.say("그 차이만 알면 됐어. 아까 간식으로 돌아가자.")
    assert r["stage"] == "trend_snack_back" and r["calls"] == [] and r["products"]
    t.say("홍화씨 오일 뜨는 이유도 궁금한데, 이건 별개야.")
    t.say("이유는 모르겠으면 됐고 스테이크 레시피 알려줘. 두 명.")
    assert not (t.state.get("buy_conds") or {}).get("budget")
    r = t.say("아까 배송비 포함 예산이 얼마였지?")
    assert "1만 원" in r["text"] and r["calls"] == []
    r = t.say("그 예산은 간식에만 적용해. 스테이크엔 아직 예산 안 정했어.")
    assert r["calls"] == [] and "미정" in r["text"]
    r = t.say("지금 열린 주제들과 각각의 조건을 짧게 정리해줘")
    for word in ("간식 찾기", "잼·스프레드 비교", "홍화씨 오일 조사", "스테이크 준비", "2인분", "예산 미정"):
        assert word in r["text"]
    assert _conds(t) == snack


def test_dish_budget_and_snack_budget_are_kept_apart():
    state = {"buy_conds": {"budget": "1만원 이하", "no_member": True}, "topic_now": "snack"}
    topics.BEFORE.set(None)
    dish = topics.move(state, "dish")
    assert dish["buy_conds"] == {"no_member": True}  # 사람에 대한 조건만 함께 간다
    dish = dict(dish, buy_conds={"budget": "3만원 이하"})
    back = topics.move(dish, "snack")
    assert back["buy_conds"]["budget"] == "1만원 이하"
    assert topics.conds_of(back, "dish")["budget"] == "3만원 이하"


def test_topic_words_need_an_open_topic():
    assert topics.read("지금 열린 주제들을 정리해줘", {}) is None
    assert topics.read("예산 3만원으로 찾아줘", {"tsnack": {"conds": {"cap": 10000}}}) is None


# ── P0 ③ 하지 말라는 말 ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        "제품 추천은 말고",
        "바로 상품 보여주진 마",
        "상품은 추천하지 말고",
        "제품은 보여주지 마",
        "추천 말고 이유만 알려줘",
    ],
)
def test_ban_is_read(text):
    assert trend_why.no_buy(text)


@pytest.mark.parametrize("text", ["제품 추천 좀", "상품 보여줘", "다른 상품도 보여줄래"])
def test_request_is_not_a_ban(text):
    assert not trend_why.no_buy(text)


def test_trend_question_shows_no_product_until_asked(sqlite_db):
    t = Talk(sqlite_db)
    for say in (
        "홍화씨 오일 요새 뜬다던데, 왜 그런 건지. 제품 추천은 말고.",
        "씨앗 자체 말고 기름 얘기야.",
        "아까 네가 가진 자료에서 늘었다는 수치는 있어?",
        "관련 글 없다고 바로 상품 보여주진 마.",
    ):
        r = t.say(say)
        assert r["calls"] == [] and r["products"] == [], say
        assert t.state["twhy"]["kw"] == "홍화씨 오일" and t.state["twhy"]["quiet"], say
    r = t.say("이제 식용 제품도 볼래. 캡슐 말고.")
    assert r["products"] and r["calls"] == ["홍화씨오일"]
    assert not t.state["twhy"]["quiet"]
    r = t.say("그 상품이 검색 증가를 일으켰다는 뜻은 아니지?")
    assert r["stage"] == "twhy_cause" and r["products"] == []
    r = t.say("다시 이유 설명으로. 확인 못 한 건 못 했다고 정리해줘.")
    assert "홍화씨 오일" in r["text"] and r["products"] == []


# ── P1 간식 ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "text", ["떡 전부 싫다는 건 아니고 콩고물 많이 묻은 게 싫어", "떡을 다 빼라는 게 아니라 가루 많은 게 싫은 거야"]
)
def test_correction_releases_the_old_condition(text):
    got = snack_talk.follow(text)
    assert got["no_off"] == ["떡"] and "no" not in got


def test_ai_cannot_add_a_dislike_the_customer_never_said():
    out = {"act": "taste", "want": [], "avoid": ["sticky", "powder"], "confidence": "high"}
    got, _ = meaning.validate(out, "떡 전부 싫다는 건 아니고 콩고물 많이 묻은 게 싫어")
    assert got["avoid"] == ["powder"]


def test_snack_conversation(sqlite_db):
    def reader(_payload):  # AI 가 말하지 않은 '달라붙는 것'을 골라도 저장하지 않는다
        return {"act": "taste", "want": [], "avoid": ["sticky"], "confidence": "high"}

    t = Talk(sqlite_db, meaning_reader=reader)
    t.say("달달하고 쫀득한 간식 찾아줘. 너무 느끼한 건 싫어.")
    t.say("배송비까지 만 원. 유행하는지는 참고만 하고.")
    t.say("떡은 빼고. 크림은 조금 들어가도 되는데 크림 덩어리 같은 건 별로.")
    assert _conds(t)["no"] == ["떡"]
    r = t.say("아니, 떡 전부 싫다는 건 아니고 콩고물 많이 묻은 게 싫어.")
    assert not _conds(t).get("no") and _conds(t)["avoid"] == ["greasy", "powder"]
    assert "떡" in r["text"] and "해제" in r["text"]
    r = t.say("지금까지 내 말이랑 네가 추정한 걸 나눠봐.")
    said, guess = r["text"].split("제가 짐작한 것")
    assert "콩고물 많이 묻은 것" in said and "달라붙" not in r["text"] and "상품명" in guess
    r = t.say("그 조건으로 바로 먹는 완제품 두 개까지. 재료나 믹스로 채우진 마.")
    assert 1 <= len(r["products"]) <= 2
    r = t.say("상품가만 싼 거 말고 결제할 총액 기준이야.")
    assert r["calls"] == [] and "배송비" in r["text"]
    had = set(t.state["tsnack"]["seen_foods"])
    r = t.say("다른 종류도 보고 싶은데 달콤하고 쫀득한 건 유지해.")
    assert r["stage"] == "trend_snack_other" and r["products"] == []
    assert not had & set(t.state["tsnack"].get("other_names") or [])
    assert t.say("아까 후보랑 지금 후보의 확인된 차이만 알려줘.")["stage"] == "trend_snack_diff"


def test_every_shown_candidate_gets_a_reason(sqlite_db):
    t = Talk(sqlite_db)
    t.say("달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.")
    foods = {c["food"] for c in t.state["tsnack"]["shown"]}
    r = t.say("후보가 없으면 없다고 하고 내 조건만 남겨둬.")
    if "확인된 후보가 없어요" in r["text"]:
        assert all(f in r["text"] for f in foods)


# ── 만들 때 보지 않은 문장으로 다시 물었을 때 드러난 것 ─────────────────────────────────────────────────────────────
def test_not_buying_stays_out_of_the_shopping_list(sqlite_db):
    t = Talk(sqlite_db)
    t.say("스테이크 레시피 알려줘 2인분")
    t.say("채끝 500g 있어. 한 덩이야. 버터랑 로즈메리는 없고 마늘은 있어")
    assert t.stock["버터"]["status"] == t.stock["로즈메리(선택)"]["status"] == "absent"
    assert t.stock["마늘"]["status"] == "have"
    t.say("버터 안 살 거야")
    r = t.say("지금 부족한 재료만 보여줘")
    need = next(x for x in r["text"].splitlines() if "구매 필요" in x)
    assert "버터" not in need and "로즈메리" in need and "사지 않기로 함" in r["text"]
    assert "더 사지 않으셔도" in t.say("고기 더 사야 해?")["text"]


def test_asking_is_not_telling(sqlite_db):
    t = Talk(sqlite_db)
    t.say("스테이크 레시피 알려줘 2인분")
    r = t.say("소금은 있어?")
    assert not t.stock["굵은소금"]["status"] and "아직 말씀하지" in r["text"]


def test_meat_budget_does_not_overwrite_the_snack_budget(sqlite_db):
    t = Talk(sqlite_db)
    t.say("바삭하고 고소한 간식 5천원 이하로 추천해줘")
    t.say("스테이크 레시피 알려줘")
    r = t.say("고기 예산은 3만원이야")
    assert r["calls"] == [] and _conds(t)["cap"] == 5000
    assert "3만원" in t.state["buy_conds"]["budget"]
    t.say("간식으로 다시 돌아가자")
    assert t.state["buy_conds"]["budget"] == "5,000원 이하"
    r = t.say("예산 얼마라고 했지?")
    assert "5,000원" in r["text"] and "3만원" in r["text"]


def test_ban_and_target_survive_a_short_follow_up(sqlite_db):
    t = Talk(sqlite_db)
    r = t.say("홍화씨오일 왜 인기야? 상품은 추천하지 마")
    assert r["calls"] == [] and t.state["twhy"]["quiet"]
    assert t.say("이유 정리해줘")["stage"] == "twhy_sum"
    assert t.say("이제 상품 보여줘")["calls"] == ["홍화씨오일"]


def test_correction_also_works_while_shopping(sqlite_db):
    t = Talk(sqlite_db)
    t.say("쫀득한 간식 추천해줘. 만 원 이하")
    t.say("젤리는 빼줘")
    t.say("젤리가 다 싫다는 말은 아니야")
    assert "젤리 빼고" not in t.say("내 조건 정리해줘")["text"]
