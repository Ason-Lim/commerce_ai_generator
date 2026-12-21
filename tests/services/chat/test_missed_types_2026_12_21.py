"""2026-12-21 처음 보는 문장 두 세트에서 놓친 유형과 남은 빈틈 — 낱말 단위 시험.

이어지는 대화는 tests/dialog_eval/regression/flows_1221b 가 본다.
"""

from __future__ import annotations

import pytest

from app.services.chat import (
    ask_frame,
    budget,
    food_compare,
    item_talk,
    price_talk,
    say_trim,
    shop_hold,
    snack_find,
    snack_talk,
    taste_pref,
    trend_snack,
    trend_why,
)
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS


# ── 금액 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "won"),
    [
        ("예산은 만 이천까지 올려도 돼", 12000),
        ("배송비 포함 1만 5천 아래", 15000),
        ("만 원 언더로 끊어줘", 10000),
        ("이만 삼천 원까지", 23000),
    ],
)
def test_money(text, won):
    assert budget.parse_budget(text)["max"] == won


def test_place_name_is_not_money():
    assert budget.parse_budget("만 이천 쌀 추천해줘") is None


def test_cap_is_not_a_told_price():
    assert price_talk.told_final("배송비 포함 1만 5천 아래") is None
    assert price_talk.told_final("배송비까지 7천 원") == 7000
    assert price_talk.remember("배송비 포함 1만 5천 아래", {}) == {"budget": "15,000원 이하", "with_ship": True}


# ── 대꾸·쪽·두 부탁 ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("아 그렇구나. 그럼 빵에 바르기 좋은 걸로 추천해봐", "그럼 빵에 바르기 좋은 걸로 추천해봐"),
        ("알겠어. 약과 찾아줘", "약과 찾아줘"),
        ("홍화씨오일 쪽 볼래", "홍화씨오일 추천해 줘"),
        ("스테이크용 소고기로 가성비 괜찮은 거 있어?", "스테이크용 소고기 가성비 괜찮은 거 있어?"),
    ],
)
def test_clean(text, want):
    assert say_trim.clean(text) == want


@pytest.mark.parametrize(
    "text",
    [
        "알겠어요",
        "오케이",
        "그렇구나.",
        "단 쪽으로 갈래",
        "다른 쪽 볼래",
        "간식 쪽으로 가자",
        "선물용으로 괜찮은 거 있어?",
        "잠깐 먹을 간식",
    ],
)
def test_clean_leaves_alone(text):
    assert say_trim.clean(text) == text


def test_two_questions():
    known = {"홍화씨오일": "홍화씨오일"}
    both = say_trim.parts("잼이랑 스프레드 차이가 뭐고, 홍화씨오일은 왜 뜨는 거야?", known)
    assert both == ["잼이랑 스프레드 차이가 뭐고", "홍화씨오일은 왜 뜨는 거야?"]
    assert say_trim.parts("홍화씨오일 뜨는 이유 알려주고, 가능하면 가성비 좋은 거 추천해줘", known)
    assert say_trim.parts("약과 추천해주고, 배송비까지 만 원 이하로 찾아줘", known) is None


# ── 맛 읽기 ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("너무 단 거랑 느끼한 건 둘 다 별로야", {"avoid": ["greasy", "too_sweet"]}),
        ("고소한 거랑 바삭한 거 둘 다 좋아", {"want": ["crispy", "savory"]}),
        ("담백한 간식 찾아줘", {"want": ["mild"]}),
        ("없으면 억지로 찾지 마", {"strict": True}),
        ("조건에 안 맞으면 억지로 하지 마", {"strict": True}),
    ],
)
def test_taste(text, want):
    assert taste_pref.read(text) == want


def test_less_sweet_mark_is_not_a_sweet_mark():
    assert taste_pref.verdict("로우슈가 블루베리잼", {"avoid": ["too_sweet"]})[0] != "avoid"
    assert taste_pref.verdict("꿀 약과", {"avoid": ["too_sweet"]})[0] == "avoid"


# ── 간식 아닌 식품의 조건 ────────────────────────────────────────────────────────────────────────────────────────
CARDS = [
    {"key": "a", "title": "땅콩 스프레드 1kg", "price": 11900, "weight_g": 1000, "per100g": 1190},
    {
        "key": "b",
        "title": "아몬드 스프레드 250g 무가당",
        "price": 8500,
        "weight_g": 250,
        "per100g": 3400,
        "shipping_status": "free_label",
    },
    {"key": "c", "title": "꿀 스프레드 200g", "price": 9900, "weight_g": 200, "per100g": 4950},
]


def test_item_words():
    assert item_talk.read("너무 단 거랑 느끼한 건 둘 다 별로야", "스프레드")["kind"] == "taste"
    assert item_talk.read("이 조건에 진짜 없으면 억지로 찾지 말고 없다고 해", "스프레드")["kind"] == "strict"
    assert item_talk.read("용량 큰 거 위주로", "홍화씨오일")["kind"] == "big"
    assert item_talk.read("용량 대비 가성비 좋은 걸로 하나만 골라줘", "홍화씨오일")["kind"] == "best"
    assert item_talk.read("가열해서 쓸 거라서 고올레산 쪽이 좋겠지?", "홍화씨오일") == {"kind": "oil", "heat": True}
    for t in ("약과 중에 고소한 거", "2번 고소해?", "달달하고 쫀득한 간식 찾아줘. 너무 느끼한 건 싫어.", "대용량 말고"):
        assert item_talk.read(t, "스프레드") is None


def test_item_named():
    got = item_talk.named("스프레드 중에서 고소하고 안 단 걸로")
    assert got["food"] == "스프레드" and got["query"] == "고소한 스프레드"
    assert got["got"] == {"want": ["savory"], "avoid": ["too_sweet"]}
    assert item_talk.named("간식 중에서 고소한 걸로") is None


def test_item_conditions_follow_the_food():
    st = item_talk.with_conds({"seen": [{"query": "고소한 스프레드"}]}, "스프레드", {"avoid": ["too_sweet"]})
    st = item_talk.with_conds(st, "스프레드", {"avoid": ["greasy"], "strict": True})
    assert item_talk.conds(st)["avoid"] == ["too_sweet", "greasy"] and item_talk.conds(st)["strict"]
    assert item_talk.conds(dict(st, seen=[{"query": "홍화씨오일"}])) == {}


def test_item_judgement_uses_titles_only():
    c = {"want": ["savory"], "avoid": ["too_sweet"]}
    assert [x["key"] for x in item_talk.arrange(CARDS, c)][0] == "b"
    assert [x["key"] for x in CARDS if item_talk.confirmed(x, c, 9000, True)] == ["b"]
    assert not item_talk.confirmed(dict(CARDS[1], shipping_status=None), c, 9000, True)  # 배송비를 모르면 확인이 아니다


# ── 이유 답 뒤의 다른 질문 · 여러 식품 비교 · 긴 부탁 ───────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("효과가 실제로 있는 건가?", "health"),
        ("보관은 어떻게 해?", "storage"),
        ("그럼 고올레산이랑 고리놀레산 중에 뭐가 나아?", "oil"),
        ("방송 효과 아니야?", "cause"),
    ],
)
def test_why_followups(text, kind):
    got = trend_why.follow(text, "홍화씨오일")
    assert (got or {}).get("kind", "cause") == kind


def test_health_answer_claims_nothing():
    md = trend_why.health_md("홍화씨오일") + trend_why.storage_md("홍화씨오일") + item_talk.oil_md("홍화씨오일", False)
    assert not any(w in md for w in ("콜레스테롤", "혈당", "염증", "관절", "혈관", "항산화"))


def test_three_foods():
    got = food_compare.read("잼과 스프레드 차이점이 무언가요? 그리고 마멀레이드랑은 또 어떻게 달라요?")
    assert got["more"] == ["마멀레이드"]
    assert "마멀레이드" in food_compare.concept_md(got["a"], got["b"], got["more"])[0]


def test_ask_frame():
    f = ask_frame.read(
        "처음 먹어보는 거라 10만 원 넘는 대용량 묶음은 부담돼. 3만 원 이하로 1병짜리 국산 냉압착 제품만 찾아줘.",
        "홍화씨오일",
    )
    assert f["food"] == "홍화씨오일" and f["cap"] == 30000 and f["conds"] == ["국산", "냉압착"] and f["one_pack"]
    assert ask_frame.fits({"title": "국산 냉압착 홍화씨오일 180ml, 1개", "price": 19800}, f)
    assert not ask_frame.fits({"title": "국산 냉압착 홍화씨오일 180ml, 5개", "price": 19800}, f)
    assert not ask_frame.fits({"title": "홍화씨오일 180ml", "price": 19800}, f)
    g = ask_frame.read(
        "빵에 발라 먹을 건데 너무 달지 않은 저당 과일 잼으로만 2개 추천해 줘. 유리병이나 생과일 같은 건 빼고.", None
    )
    assert g["n"] == 2 and g["out"] == ["유리병", "생과일"] and g["food"] == "잼"
    assert ask_frame.read("그럼 약과 좀 추천해 줄래, 부탁할게 고마워", None) is None


# ── 남은 빈틈: 쇼핑 안 할래 · 초코 말고 · 알레르기 ───────────────────────────────────────────────────────────────
def test_no_shopping_today():
    assert shop_hold._HOLD.search("오늘은 쇼핑 안 할래") and snack_talk._HOLD.search("오늘은 쇼핑 안 할래")


@pytest.mark.parametrize("text", ["초코 말고", "초콜릿은 빼고"])
def test_only_excluded_kind(text):
    assert snack_find.only_no(text) and trend_snack.follow(text)["no"]


@pytest.fixture
def chat(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    w = World(sqlite_db)
    w.s.trend_snack_foods = lambda: FOODS
    return w


def test_choco_is_not_searched(chat):
    r = chat.ask("초코 계열 말고 간식 추천해줘")
    assert not any("초코" in q for q in r["queries"])
    assert not any("초코" in i["title"] or "초콜릿" in i["title"] for i in r["items"])


def test_allergy_caution_stays(chat):
    chat.ask("요즘 뜨는 간식 중에서 볼래")
    chat.ask("견과류 알레르기 있어")
    st = chat.s._load(chat.sid)[0]
    assert st["check_label"] is True and "견과" not in str(
        {k: st.get(k) for k in ("check_label", "buy_conds", "tsnack")}
    )  # 무엇에 알레르기인지는 적지 않는다
    r = chat.ask("달달하고 쫀득한 거")
    assert "알레르기" in r["text"]


@pytest.mark.parametrize("text", ["알겠어", "알겠어요.", "아 그렇구나", "용량 큰 거 위주로", "고소한 거 있어?"])
def test_no_food_name_is_not_searched(chat, text):
    assert not chat.ask(text)["queries"]


def test_other_food_after_compare(chat):
    chat.ask("잼이랑 스프레드 차이가 뭐야?")
    assert any("두부" in q for q in chat.ask("알겠어. 그럼 두부 추천해줘")["queries"])
    assert food_compare.follow("상품 추천해줘", {"a": "잼", "b": "스프레드"}) == {"kind": "find"}


def test_ban_keeps_the_other_question():
    """'추천은 말고'(주제별 상태 고침)와 보관·효과 답이 함께 산다."""
    assert trend_why.follow("추천은 말고 보관법만 알려줘", "홍화씨오일") == {"kind": "storage"}
    assert trend_why.follow("추천은 말고", "홍화씨오일") == {"kind": "ban"}
