"""홈파티 메뉴 → 레시피 → 재료 차이·바꾸기·실패했을 때로 잇는 대화 (2026-12-24 사용자가 준 Grok 대화 참고)."""

from __future__ import annotations

import json

import pytest

from app.services.chat import party_menu, recipe_talk
from app.services.recipe_chat import servings
from app.services.recipe_chat.service import plausible_dish
from tests.services.chat.carbonara_world import service


def talk(db, *says, **kw):
    s, shop = service(db, **kw)
    sid, out = None, []
    for say in says:
        r = s.handle(sid, message=say)
        sid = r["session_id"]
        out.append(r)
    return out, shop


def md(r) -> str:
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def card(r) -> dict:
    return next(b["data"] for b in r["blocks"] if b["type"] == "recipe_card")


def names(r) -> list[str]:
    return [i["name"] for i in card(r)["ingredients"]]


OPEN = "까르보나라 레시피 알려줘"


def test_party_menu_keeps_people_and_opens_the_recipe_for_them(sqlite_db):
    out, shop = talk(sqlite_db, "크리스마스 홈파티 메뉴 짜줘", "4명이고 파스타 위주로 해줘", "1번 레시피 알려줘")
    assert out[0]["stage"] == "party_menu" and "김치찌개" not in md(out[0])
    assert "4명 · 파스타 위주" in md(out[1]) and "스테이크" not in md(out[1])
    assert card(out[2])["title"] == "까르보나라" and card(out[2])["servings"].startswith("4인분")
    assert shop.calls == []


def test_party_menu_leaves_out_what_was_refused_and_offers_no_alcohol(sqlite_db):
    out, _ = talk(sqlite_db, "홈파티 메뉴 짜줘. 새우는 빼고 6명", "파스타로 할래")
    for r in out:
        assert "감바스" not in md(r) and "새우 크림" not in md(r) and "새우 빼기" in md(r)
        assert not any(w in md(r) for w in ("와인", "맥주", "샴페인"))


@pytest.mark.parametrize(
    "say",
    ["홈파티 음식 주문할 상품 추천해줘", "크리스마스 케이크 추천해줘", "저녁 메뉴 추천해줘", "집들이 선물 추천해줘"],
)
def test_party_menu_does_not_take_other_asks(say):
    assert party_menu.start(say) is None


def test_cheese_difference_then_swap_shows_in_recipe_stock_and_shopping(sqlite_db):
    out, shop = talk(
        sqlite_db, OPEN, "페코리노 로마노랑 파르미지아노 레지아노 차이가 뭐야?", "그럼 파르미지아노로 바꿔서 알려줘",
        "바꾼 레시피 전체 보여줘", "파르미지아노 없어요", "부족한 재료 상품 보여줘", "처음 레시피 다시 보여줘",
    )  # fmt: skip
    assert "양젖" in md(out[1]) and "소젖" in md(out[1])
    assert "50g 그대로" in md(out[2])
    assert "파르미지아노 레지아노" in names(out[3]) and "페코리노 로마노" not in names(out[3])
    assert "파르미지아노 레지아노" in md(out[4])
    assert shop.calls == ["파르미지아노 레지아노"]
    assert "페코리노 로마노" in names(out[6])


def test_swap_fixes_the_particle(sqlite_db):
    out, _ = talk(sqlite_db, OPEN, "베이컨을 판체타로 바꿔줘", "2단계 다시 알려줘")
    assert "판체타를 넣고" in md(out[2])


def test_variant_and_back_to_the_first_recipe(sqlite_db):
    out, _ = talk(sqlite_db, OPEN, "해산물 까르보나라로 바꿔줘", "처음 레시피 다시 보여줘")
    assert card(out[1])["title"] == "해산물 까르보나라" and card(out[2])["title"] == "까르보나라"


@pytest.mark.parametrize(
    "say,word",
    [("계란이 스크램블처럼 되면 어떡해?", "불을 끄고"), ("소스가 너무 되면?", "면수를 조금씩"), ("소스가 너무 묽으면 어떡해?", "불을 끈 채로"), ("짜면 어떻게 해?", "소금")],
)  # fmt: skip
def test_when_it_goes_wrong(sqlite_db, say, word):
    out, _ = talk(sqlite_db, OPEN, say)
    assert out[1]["stage"] == "recipe_talk" and word in md(out[1])


def test_all_ingredients_can_be_shopped(sqlite_db):
    out, shop = talk(sqlite_db, OPEN, "필요한 재료 상품 찾아줘")
    assert out[1]["stage"] == "recipe_products" and shop.calls


def test_pairing_is_not_a_product_search(sqlite_db):
    out, shop = talk(sqlite_db, OPEN, "곁들일 음식 추천해줘", "디저트는 뭐가 좋아?")
    assert shop.calls == [] and "그린 샐러드" in md(out[1]) and "과일" in md(out[2])


def test_without_a_recipe_the_difference_leads_to_the_recipe(sqlite_db):
    out, shop = talk(
        sqlite_db,
        "페코리노 로마노 vs 파르미지아노 레지아노 차이점",
        "까르보나라에는 뭐가 더 어울려?",
        "그걸로 레시피 알려줘",
    )
    assert shop.calls == [] and out[1]["stage"] == "recipe_talk" and card(out[2])["title"] == "까르보나라"


def test_servings_and_pointing_words():
    assert (
        servings.interpret("4인분으로 늘려줘")["target"] == 4
        and servings.interpret("1인분으로 줄여줘")["kind"] == "change"
    )
    assert not plausible_dish("그걸") and not plausible_dish("처음") and plausible_dish("이탈리안 파스타")


# ── AI 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────
def ask(db, say, answer):
    seen = []

    def reader(text):
        seen.append(json.loads(text))
        if isinstance(answer, Exception):
            raise answer
        return answer

    out, shop = talk(db, OPEN, say, recipe_reader=reader)
    assert shop.calls == []
    return out[1], seen


def test_ai_answers_with_the_open_recipe_and_says_so(sqlite_db):
    r, seen = ask(
        sqlite_db,
        "마늘 넣어도 돼?",
        {
            "act": "answer",
            "confidence": "high",
            "say": "네, 넣어도 돼요. 2단계에서 베이컨과 함께 약한 불로 볶아 주세요.",
        },
    )
    assert r["stage"] == "recipe_talk" and "AI가 정리한" in md(r) and seen[0]["지금 요리"]["이름"] == "까르보나라"


def test_ai_sentences_with_made_up_numbers_or_health_are_dropped(sqlite_db):
    r, _ = ask(sqlite_db, "마늘 넣어도 돼?", {"act": "answer", "confidence": "high",
               "say": "네, 베이컨과 함께 볶아 주세요. 마늘 35g이 알맞아요. 마늘은 면역에 좋아요."})  # fmt: skip
    assert "35" not in md(r) and "면역" not in md(r) and "베이컨과 함께" in md(r)


@pytest.mark.parametrize(
    "answer", [RuntimeError("x"), {"act": "answer", "confidence": "low", "say": "아마 될 거예요 그렇죠."}, None]
)
def test_ai_failure_keeps_the_old_path(sqlite_db, answer):
    r, _ = ask(sqlite_db, "마늘 넣어도 돼?", answer)
    assert r["stage"] == "recipe_answer"


def test_ai_change_must_come_from_the_customer(sqlite_db):
    r, _ = ask(
        sqlite_db, "좀 더 매콤한 버전은 없어?", {"act": "change", "confidence": "high", "new_dish": "트러플 까르보나라"}
    )
    assert not any(b["type"] == "recipe_card" for b in r["blocks"])


@pytest.mark.parametrize(
    "say",
    ["버터 50g 있어요", "3인분으로 바꿔 줘", "면은 얼마나 삶아?", "베이컨 상품 찾아줘", "어제 만든 거 먹어도 돼?"],
)
def test_ai_is_not_asked_when_a_sure_path_exists(sqlite_db, say):
    seen = []
    talk(sqlite_db, OPEN, say, recipe_reader=lambda t: seen.append(t))
    assert seen == []


def test_ai_does_not_see_private_words_from_the_turn_before():
    sh = {"title": "까르보나라", "amounts": {"베이컨": "100g"}, "steps": ["볶아 주세요."], "materials": ["베이컨"]}
    out = recipe_talk.payload(
        "마늘 넣어도 돼?", {"turns": [{"text": "나 새우 알레르기 있어"}, {"text": "까르보나라 레시피"}]}, sh
    )
    assert "알레르기" not in out and "까르보나라 레시피" in out


@pytest.mark.parametrize(
    "say,word", [("이 레시피 누가 만든 거야?", "AI가 쓰고"), ("이거 살찔까?", "숫자로는 말씀드리지 못해요")]
)
def test_questions_about_the_recipe_itself(sqlite_db, say, word):
    out, _ = talk(sqlite_db, OPEN, say)
    assert word in md(out[1])


def test_before_guests_uses_the_prepared_order(sqlite_db):
    out, _ = talk(sqlite_db, OPEN, "손님 오기 전에 어디까지 해 두면 좋아?")
    assert out[1]["stage"] == "cook_order_ahead"


def test_ai_answers_whether_it_is_needed_and_never_stores_raw_egg(sqlite_db):
    r, seen = ask(sqlite_db, "후추는 꼭 넣어야 해?", {"act": "answer", "confidence": "high",
                  "say": "아니요, 빼도 만들 수 있어요. 향은 조금 약해져요. 노른자는 미리 섞어 두시면 편해요."})  # fmt: skip
    assert seen and "빼도 만들 수 있어요" in md(r) and "미리" not in md(r)


# ── 첫 문장 읽기(CHAT_FIRST_READ=on, 지금 사이트)와 함께 ───────────────────────────────────────────────────────────
A = ["크리스마스 홈파티 메뉴 짜줘", "4명이고 파스타 위주로 해줘", OPEN, "페코리노 로마노랑 파르미지아노 레지아노 차이가 뭐야?", "파르미지아노로 바꿔서 알려줘",
     "바꾼 레시피 전체 보여줘", "계란이 스크램블처럼 되면 어떡해?"]  # fmt: skip
B = [OPEN, "해산물 까르보나라로 바꿔줘", "처음 레시피 다시 보여줘", "후추는 꼭 넣어야 해?", "곁들일 음식 추천해줘"]


@pytest.mark.parametrize("says", [A, B])
@pytest.mark.parametrize("act", ["find", "explain", "change", "cook"])
def test_first_read_does_not_take_the_recipe_talk(sqlite_db, says, act):
    """2026-12-24 사이트에서 '까르보나라 레시피 알려줘'가 상품·설명으로 갔다 — AI 가 어떻게 읽어도 레시피가 열려야 한다."""
    wrong = {
        "act": act,
        "confidence": "high",
        "foods": ["까르보나라"],
        "food": "까르보나라",
        "say": "까르보나라는 계란과 치즈로 만드는 파스타예요.",
    }
    out, shop = talk(sqlite_db, *says, first_reader=lambda _t: wrong)
    assert shop.calls == []
    assert not any(r["stage"].startswith(("fr_", "shopping")) for r in out)
    assert any(b["type"] == "recipe_card" for b in out[says.index(OPEN)]["blocks"])


def test_first_read_still_gets_other_first_words():
    from app.services.chat import first_read

    assert first_read.recipe_ask("김치찌개 끓이는 법") and first_read.recipe_ask("까르보나라 레시피 알려줘. 4명.")
    for say in (
        "집에 계란이랑 두부 있는데 레시피 알려줘",
        "케이크 만들기 키트 추천",
        "레시피 말고 상품 보여줘",
        "다이어트 레시피 뭐 있어",
    ):
        assert not first_read.recipe_ask(say)


# ── 2026-12-24 밤 사이트 확인에서 찾은 것 ───────────────────────────────────────────────────────────────────────────
def test_powder_cheese_can_be_swapped_for_the_real_one(sqlite_db, monkeypatch):
    from tests.services.chat import carbonara_world as w

    rows = [
        dict(i, name="파르메산 치즈 가루") if i["name"] == "페코리노 로마노" else i for i in w.CARBONARA["ingredients"]
    ]
    steps = [x.replace("간 페코리노 로마노", "파르메산 치즈 가루") for x in w.CARBONARA["steps"]]
    monkeypatch.setattr(w, "CARBONARA", dict(w.CARBONARA, ingredients=rows, steps=steps))
    out, _ = talk(
        sqlite_db,
        OPEN,
        "파르미지아노로 바꿔서 알려줘",
        "바꾼 레시피 전체 보여줘",
        "파르미지아노로 바꿔줘",
        "처음 레시피 다시 보여줘",
    )
    assert "이미" not in md(out[1]) and "갈아" in md(out[1])
    assert "파르미지아노 레지아노" in names(out[2]) and "가루" not in json.dumps(
        card(out[2])["steps"], ensure_ascii=False
    )
    assert "이미" in md(out[3])
    assert "파르메산 치즈 가루" in names(out[4])


def test_shopping_the_recipe_looks_for_whole_eggs_real_bacon_and_the_cheese(sqlite_db):
    import re

    from app.services.recipe_chat.service import _SHOP_WHOLE

    out, shop = talk(sqlite_db, OPEN, "필요한 재료 상품 찾아줘")
    assert shop.calls == ["스파게티 면", "계란", "페코리노 로마노", "베이컨"] and "노른자" not in md(out[1])
    assert "**베이컨**" not in md(out[1]).split("\n") and md(out[1]).count("**베이컨** — ") == 1
    egg, bacon = _SHOP_WHOLE["계란"], _SHOP_WHOLE["베이컨"]
    assert re.search(egg, "무항생제 대란 30구") and re.search(bacon, "햄스빌 굿베이컨 160g")
    for t in ("조인 국내산 100% 계란 살균 전란액 1kg", "오뚜기 액상계란 난백 1kg", "맥반석 구운 계란 30구"):
        assert not re.search(egg, t)
    assert not re.search(bacon, "베이컨리얼리즘 비프 잠봉 100g") and re.search(bacon, "베이컨리얼리즘 훈제 베이컨 100g")


def test_missing_yolk_is_shopped_as_eggs(sqlite_db):
    _, shop = talk(sqlite_db, OPEN, "계란 노른자 없어요", "부족한 재료 상품 보여줘")
    assert shop.calls == ["계란"]
