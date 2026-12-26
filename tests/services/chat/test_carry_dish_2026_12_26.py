"""앞에서 보던 음식을 잊지 않고 레시피로 잇기 (2026-12-26 사용자 '밀푀유나베' 대화)."""

from __future__ import annotations

import pytest

from app.services.chat import carry_dish as cd
from app.services.recipe_chat.service import RecipeChat, plausible_dish
from tests.services.chat.carbonara_world import service

ASK = "직접 만들고 싶은데 레시피와 재료를 소개해 주세요"


def talk(db, *says, **kw):
    s, shop = service(db, **kw)
    sid, out = None, []
    for say in says:
        shop.calls.clear()
        r = s.handle(sid, message=say)
        sid = r["session_id"]
        out.append(r)
    return out, shop


def title(r) -> str | None:
    return next((b["data"]["title"] for b in r["blocks"] if b["type"] == "recipe_card"), None)


def md(r) -> str:
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def test_the_users_talk(sqlite_db):
    out, shop = talk(sqlite_db, "밀푀유나베, 추운 날 온 가족이 먹을 밀키트 추천해 줘", ASK)
    assert title(out[1]) == "밀푀유나베"
    assert "앞에서 보던 **밀푀유나베**로" in md(out[1])
    assert shop.calls == []


@pytest.mark.parametrize("first, dish", [
    ("부대찌개 밀키트 추천해줘", "부대찌개"), ("떡볶이 추천해 주세요", "떡볶이"), ("감바스 밀키트 2만원 이하로 추천해줘", "감바스"),
    ("잡채 추천해줘", "잡채"),
])  # fmt: skip
@pytest.mark.parametrize(
    "say",
    [
        ASK,
        "레시피 알려줘",
        "어떻게 만들어요?",
        "그냥 내가 만들래",
        "직접 만들고 싶어",
        "레시피와 재료를 알려 주세요",
        "집에서 만들고 싶은데 레시피 알려줘",
        "집에서 만들어 먹고 싶어요",
        "2인분 레시피로 부탁해요",
    ],
)
def test_any_food_goes_on_to_its_recipe(sqlite_db, first, dish, say):
    out, _ = talk(sqlite_db, first, say)
    assert title(out[1]) == dish


def test_conditions_in_between_do_not_lose_the_food(sqlite_db):
    out, _ = talk(sqlite_db, "부대찌개 밀키트 추천해줘", "더 싼 거 없어?", "3만원 이하로", "그냥 직접 만들래요")
    assert title(out[-1]) == "부대찌개"


@pytest.mark.parametrize("answer, dish", [("밀푀유나베", "밀푀유나베"), ("떡볶이요", "떡볶이"), ("잡채예요", "잡채")])
def test_asked_which_food_then_the_name_opens_it(sqlite_db, answer, dish):
    out, shop = talk(sqlite_db, ASK, answer)
    assert out[0]["stage"] == cd.STAGE and title(out[0]) is None
    assert title(out[1]) == dish and shop.calls == []


def test_a_talk_stuck_on_the_wrong_name_gets_out():
    state = {"pending": {"type": "ai_recipe_detail", "dish": "직접"}}
    assert cd.answered("밀푀유나베", state) == "밀푀유나베"
    assert cd.answered("밀푀유나베", {"pending": {"type": "ai_recipe_detail", "dish": "두바이쫀득쿠키"}}) is None


def test_many_foods_shown_means_ask(sqlite_db):
    out, _ = talk(sqlite_db, "간식 추천해줘", "직접 만들고 싶어", "약과")
    assert out[1]["stage"] == cd.STAGE
    assert title(out[2]) == "약과"


def test_an_ingredient_gives_dishes_not_a_recipe_named_after_it(sqlite_db):
    menus = {
        "menus": [
            {"name": "삼겹살 구이", "how": "팬에 노릇하게 구워 먹어요"},
            {"name": "삼겹살 김치찜", "how": "김치와 함께 푹 익혀 먹어요"},
        ],
        "picks": [],
    }
    out, _ = talk(sqlite_db, "삼겹살 추천해줘", "레시피 알려줘", with_reader=lambda _t: menus)
    assert title(out[1]) is None and "삼겹살 김치찜" in md(out[1])
    out, _ = talk(sqlite_db, "삼겹살 추천해줘", "레시피 알려줘", "김치찌개")  # AI 가 없어도 묻고 잇는다
    assert "삼겹살" in md(out[1]) and title(out[2]) == "김치찌개"


def test_open_recipe_keeps_its_own_dish_and_ingredients(sqlite_db):
    out, shop = talk(sqlite_db, "까르보나라 레시피 알려줘", ASK, "재료 상품도 찾아줘")
    assert title(out[1]) == "까르보나라"
    assert out[2]["stage"] == "recipe_products" and "베이컨" in shop.calls


def test_this_points_at_the_food_in_view(sqlite_db):
    picks = {"menus": [], "picks": [{"name": "오이무침", "why": "아삭해서 매콤한 맛과 잘 어울려요"}]}
    out, shop = talk(sqlite_db, "떡볶이 추천해줘", "이거랑 어울리는 반찬 추천해줘", with_reader=lambda _t: picks)
    assert "떡볶이와 잘 어울리는 반찬" in md(out[1]) and shop.calls == []


@pytest.mark.parametrize("say", [
    "김치찌개 레시피 알려줘", "두 번째 레시피 알려줘", "다른 레시피 알려줘", "처음 레시피 다시 보여줘", "사는 것보다 만드는 게 나을까?", "추천해줘",
    "재료 추천해줘", "어떻게 만들어져?", "만들기 싫어요", "직접 만든 만두 찾아줘", "3만원 이하로", "버섯 넣은 레시피 알려줘",
])  # fmt: skip
def test_not_ours(say):
    assert not cd.asks(say)


def test_request_words_are_not_a_dish():
    assert RecipeChat._dish_from(ASK) is None
    assert not plausible_dish("직접") and not plausible_dish("집에서 만들")
    assert plausible_dish("해물파전") and plausible_dish("밀푀유나베")
    assert RecipeChat._dish_from("밀푀유나베 직접 만들고 싶은데") == "밀푀유나베"
    assert RecipeChat._dish_from("집밥 김치찌개 레시피") and RecipeChat._dish_from("김치찌개 직접 만들고 싶어요")


@pytest.mark.parametrize("query, dish", [
    ("밀푀유나베 밀키트", "밀푀유나베"), ("냉장 부대찌개 밀키트", "부대찌개"), ("간식", None), ("저녁 반찬", None), ("선물세트", None), (None, None),
])  # fmt: skip
def test_dish_of(query, dish):
    assert cd.dish_of(query) == dish


def test_a_question_without_the_name_does_not_lose_the_food(sqlite_db):
    out, shop = talk(
        sqlite_db, "잡채 추천해줘", "냉동 보관해도 돼?", "이거랑 어울리는 반찬 추천해줘", "요리법도 궁금해요"
    )
    assert not any("이거" in q for q in shop.calls)
    state = {
        "turns": [{"stage": "shopping", "text": "잡채 추천해줘"}, {"stage": "eat_safe", "text": "냉동 보관해도 돼?"}],
        "seen": [{"query": "잡채"}],
    }
    assert (
        cd.subject(state) == "잡채"
        and cd.point("이거랑 어울리는 반찬 추천해줘", state) == "잡채랑 어울리는 반찬 추천해줘"
    )
    state["turns"].append({"stage": "party_menu", "text": "홈파티 메뉴 짜줘"})
    assert cd.subject(state) is None


def test_buy_or_make_is_compared_then_goes_on(sqlite_db):
    out, shop = talk(sqlite_db, "떡볶이 추천해 주세요", "사는 것보다 만드는 게 나을까?", "만드는 법 알려주세요")
    assert out[1]["stage"] == "buy_or_make" and "**떡볶이**" in md(out[1])
    assert title(out[2]) == "떡볶이"
    assert not cd.buy_or_make("만들기 쉬운 걸로 사고 싶어")


@pytest.mark.parametrize("say", ["명란젓찌개 레시피 알려줘", "명이나물 만드는 법", "명태조림 레시피 알려줘"])
def test_food_that_starts_like_a_counter_is_a_name(say):
    assert not cd.asks(say)


def test_people_word_alone_is_not_a_name():
    assert cd.asks("네 명이서 먹을 레시피 알려줘") and cd.asks("4명이 먹을 레시피 알려줘")
