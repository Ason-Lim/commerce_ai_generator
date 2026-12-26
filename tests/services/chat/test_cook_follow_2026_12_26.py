"""레시피를 연 뒤 짧게 이어지는 말 (2026-12-26 사용자 '연속 대화도 시험해 주세요')."""

from __future__ import annotations

import copy

import pytest

from app.services.chat import carry_dish as cd
from app.services.chat import cook_follow as cf
from tests.services.chat import carbonara_world as world
from tests.services.chat.test_carry_dish_2026_12_26 import md, title

NABE = {
    "title": "밀푀유나베",
    "summary": "배추와 소고기를 겹쳐 끓이는 전골입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "알배추", "amount": "500g"},
        {"name": "소고기", "amount": "300g"},
        {"name": "깻잎", "amount": "20장"},
        {"name": "팽이버섯", "amount": "100g"},
        {"name": "표고버섯", "amount": "4개"},
        {"name": "육수", "amount": "1L"},
    ],
    "steps": [
        "알배추 위에 깻잎과 소고기를 올려 겹쳐 주세요.",
        "냄비에 세워 담고 팽이버섯과 표고버섯을 넣어 주세요.",
        "육수를 붓고 15분 끓여 주세요.",
    ],
    "tools": ["냄비"],
    "tips": [],
}
KIT, MAKE = "밀푀유나베 밀키트 추천해 줘", "직접 만들래"


@pytest.fixture
def talk(sqlite_db, monkeypatch):
    def run(*says, recipe=NABE, **kw):
        monkeypatch.setattr(world, "CARBONARA", copy.deepcopy(recipe))
        s, shop = world.service(sqlite_db, **kw)
        sid, out = None, []
        for say in says:
            shop.calls.clear()
            r = s.handle(sid, message=say)
            sid = r["session_id"]
            out.append(r)
        return out, shop, s._load(sid)[0]

    return run


def chips(r) -> list[str]:
    return [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


@pytest.mark.parametrize(
    "say",
    [
        "집에서 해 먹으려고",
        "사 먹는 대신 만들어 볼래",
        "재료부터 준비할게",
        "밀키트 말고 직접 만들래",
        "사 먹지 말고 해 먹을래",
        "직접 끓여 먹을래",
        "집에서 요리해 볼게",
    ],
)
def test_other_ways_to_say_it_go_on_to_the_recipe(talk, say):
    out, shop, _ = talk(KIT, say)
    assert title(out[1]) == "밀푀유나베" and shop.calls == []


@pytest.mark.parametrize("say", ["밀키트 말고 다른 거 추천해 줘", "재료가 신선한 걸로", "김치찌개 해 먹으려고"])
def test_these_are_not_a_nameless_wish(say):
    assert not cd.asks(say)


@pytest.mark.parametrize(
    "say, n",
    [("네 명이야", 4), ("4명", 4), ("우리 가족 네 명이에요", 4), ("성인 넷이야", 4), ("세 분이 드실 거예요", 3)],
)
def test_people_change_the_servings(talk, say, n):
    out, shop, state = talk(KIT, MAKE, say)
    assert out[2]["stage"] == "recipe_servings" and state["servings"] == n and shop.calls == []


@pytest.mark.parametrize("say", ["4분 끓여?", "네 명이 먹기 좋은 와인 추천해 줘", "두 번 만들래", "둘 중에 뭐가 나아?"])
def test_these_are_not_people(say):
    assert cf.people(say) is None


def test_light_eaters_are_not_counted_out(talk):
    out, _, state = talk(KIT, MAKE, "네 명이야", "둘은 조금 먹어", "3인분으로 바꿔 줘")
    assert "3인분" in md(out[3]) and "4인분 그대로" in md(out[3]) and "짐작" in md(out[3])
    assert chips(out[3]) == ["3인분으로 바꿔 줘"] and state["servings"] == 3


def test_half_a_person_does_not_shrink_the_pot():
    assert cf.light("한 명은 조금 먹어") == (1, False) and cf.light_md(1, False, 4)[1] is None
    assert cf.light("둘은 많이 먹어요") == (2, True) and cf.light_md(2, True, 4)[1] == 5


def test_mushrooms_are_noted_kind_by_kind(talk):
    out, shop, state = talk(KIT, MAKE, "버섯은 있어", "팽이는 없고 표고만 있어", "없는 재료 상품 찾아줘")
    assert "팽이버섯·표고버섯" in md(out[2]) and "양은 아직 모르는" in md(out[2])
    assert "**표고버섯**: 집에 있음 (양은 아직 모름)" in md(out[3]) and "**팽이버섯**: 없음" in md(out[3])
    assert shop.calls == ["팽이버섯"]


def test_people_and_stock_in_one_breath(talk):
    out, shop, state = talk(KIT, "사 먹는 대신 만들어 볼래", "성인 넷이고 버섯은 집에 있어")
    assert state["servings"] == 4 and "4인분" in md(out[2]) and "어떤 것이 있는지" in md(out[2]) and shop.calls == []


def test_having_beef_does_not_open_a_beef_dish(talk):
    out, _, state = talk(KIT, MAKE, "소고기는 있어")
    assert title(out[2]) is None and "소고기" in md(out[2]) and out[2]["stage"] == "recipe_judgement"


def test_something_not_in_the_recipe(talk):
    out, _, _ = talk(KIT, MAKE, "두부는 없어요", "두부 있어")
    assert "없어도 그대로" in md(out[2]) and "재료표에 없어요" in md(out[3])


NAMES = ["알배추", "소고기", "느타리버섯", "무염 버터", "가염 버터"]


@pytest.mark.parametrize(
    "say, put",
    [
        ("표고만 있어", [("느타리버섯", True)]),  # 그 자리를 표고버섯으로 바꾼다
        ("버섯은 있어", [("느타리버섯", True)]),
        ("배추랑 고기는 있고 버섯은 없어", [("알배추", True), ("소고기", True), ("느타리버섯", False)]),
    ],
)
def test_plan(say, put):
    assert cf.plan(cf.stock(say), NAMES, lambda w: True)["put"] == put


@pytest.mark.parametrize("say", ["시간이 없어", "오븐이 없어", "버터는 있어", "알배추는 없어요"])
def test_left_to_the_other_paths(say):
    food = {"시간", "오븐"}
    assert cf.plan(cf.stock(say), NAMES, lambda w: w not in food) is None


@pytest.mark.parametrize(
    "say", ["맛있어", "만들 수 있어?", "배추 200g 있어", "두부 넣어도 돼?", "버섯은 있는데 뭐 만들까"]
)
def test_not_a_stock_sentence(say):
    assert not (got := cf.stock(say)) or cf.plan(got, NAMES, lambda w: False) is None


@pytest.mark.parametrize(
    "say", ["역시 밀키트 살래", "그냥 사 먹을래", "아무래도 사는 게 낫겠다", "귀찮아 밀키트로 주문할래"]
)
def test_back_to_buying_keeps_the_budget(talk, say):
    out, shop, state = talk("밀푀유나베 밀키트 3만원 이하로 추천해 줘", MAKE, say)
    assert out[2]["stage"] == "shopping" and "예산 3만원 이하" in md(out[2])
    assert all("밀푀유나베" in q for q in shop.calls) and shop.calls


@pytest.mark.parametrize("say", ["재료 살래", "배추 살래", "밀키트가 뭐야?"])
def test_not_back_to_buying(say):
    assert cf.buy_again(say) is None


def test_i_told_you_the_name(talk):
    out, shop, state = talk(KIT, MAKE, "밀푀유나베라고 했잖아")
    assert "**밀푀유나베** 맞아요" in md(out[2]) and shop.calls == [] and state["recipe_id"]


def test_another_mushroom_takes_the_place(talk):
    one = copy.deepcopy(NABE)
    one["title"] = "버섯배추전골"
    one["ingredients"] = [i for i in one["ingredients"] if i["name"] != "표고버섯"]
    one["steps"][1] = "냄비에 세워 담고 팽이버섯을 넣어 주세요."
    out, shop, state = talk(
        "버섯배추전골 밀키트 추천해 줘", MAKE, "버섯은 있어", "팽이는 없고 표고만 있어", "깻잎은 없어요", "없는 재료 상품 찾아줘",
        recipe=one,
    )  # fmt: skip
    assert "**표고버섯**으로 바꿔" in md(out[3]) and "**표고버섯**: 집에 있음" in md(out[3])
    assert state["recipe_swap"]["map"] == {"팽이버섯": "표고버섯"} and shop.calls == ["깻잎"]


def test_the_name_alone_is_not_asked_again(talk):
    out, shop, _ = talk(KIT, MAKE, "밀푀유나베")
    assert "**밀푀유나베** 맞아요" in md(out[2]) and shop.calls == []


def test_the_broth_of_the_open_recipe(talk):
    out, shop, state = talk(KIT, MAKE, "네 명이야", "육수는 어떻게 만들어?", "밀푀유나베 육수 비법 알려줘")
    for r in out[3:]:
        assert "**2L**" in md(r) and "가쓰오부시" in md(r) and title(r) is None
    assert not cf.broth("설렁탕 육수 만드는 법", "밀푀유나베") and "멸치" in cf.broth_md("수제비", None)


def test_the_name_is_not_cut():
    assert cf.insisted("아니 라볶이라니까") == "라볶이" and cf.insisted("부대찌개라니까요") == "부대찌개"


def test_water_used_twice_is_scaled():
    from fractions import Fraction

    from app.services.recipe_chat.servings import scale

    assert scale("90mL + 1.2L", Fraction(2)) == "180mL + 2.4L" and scale("1컵 + 약간", Fraction(2)) is None


def test_i_told_you_another_name_opens_it(talk):
    out, _, _ = talk(KIT, MAKE, "아니 부대찌개라니까")
    assert "잘못 알아들었어요" in md(out[2]) and "부대찌개" in md(out[2]) and title(out[2])


def test_told_the_name_while_shopping_is_left_alone(talk):
    out, _, _ = talk(KIT, "밀푀유나베라고 했잖아")
    assert "잘못 알아들었어요" not in md(out[1])


@pytest.mark.parametrize(
    "pick, dish", [("샤브샤브", "샤브샤브"), ("첫 번째", "밀푀유나베"), ("샤브샤브로 할래", "샤브샤브")]
)
def test_two_dishes_compared_then_asks_which(pick, dish):
    state = {"turns": [{"text": "밀푀유나베와 샤브샤브 비교해 줘", "stage": "fr_compare"}]}
    assert cd.pair(state) == ["밀푀유나베", "샤브샤브"] and cd.subject(state) is None
    assert cd.answered(pick, {"pending": {"type": cd.PENDING, "options": cd.pair(state)}}) == dish


def test_two_brands_are_not_dishes():
    assert cd.pair({"turns": [{"text": "비비고랑 종가 비교해 줘", "stage": "fr_compare"}]}) == []


@pytest.mark.parametrize("middle, whom", [((), "온 가족이 먹을"), (("네 명이야",), "4명이 먹을")])
def test_back_to_buying_keeps_who_eats(talk, middle, whom):
    out, _, state = talk("밀푀유나베, 추운 날 온 가족이 먹을 밀키트 추천해 줘", MAKE, *middle, "역시 밀키트 살래")
    assert out[-1]["stage"] == "shopping" and whom in state["turns"][-1]["text"]


def test_a_one_serving_recipe_does_not_offer_one_serving(talk):
    out, _, _ = talk("혼밥전골 밀키트 추천해 줘", MAKE, recipe=dict(NABE, title="혼밥전골", servings="1인분"))
    assert "2인분으로 바꿔 줘" in chips(out[1]) and "1인분으로 바꿔 줘" not in chips(out[1])


def test_the_example_amount_is_a_sensible_one(talk):
    out, _, _ = talk(KIT, MAKE, "표고버섯 있어")
    assert "100개" not in md(out[2]) and "1개 있어요" in md(out[2])


@pytest.mark.parametrize(
    "say",
    [
        "생크림은 백오십 미리 남아 있어요",
        "생크림이 조금 남아 있어요",
        "우유 반 컵 있어",
        "우유 반컵 있어",
        "계란 두 개 있어",
        "두부 한 모 있고 파는 없어",
        "간장이 거의 없어",
    ],
)
def test_an_amount_is_not_part_of_the_name(say):
    assert cf.stock(say) is None


@pytest.mark.parametrize("word", ["순대", "고추장", "간장", "떡국떡", "김가루", "번데기통조림"])
def test_names_that_end_like_a_unit(word):
    assert cf.stock(f"{word}은 있어") == [(word, True, False)] and cf.stock(f"{word} 있어") == [(word, True, False)]


@pytest.mark.parametrize(
    ("say", "want"),
    [
        ("백오십 미리 남아 있어요", [("150", "mL")]),
        ("150미리 있어요", [("150", "mL")]),
        ("이백 그램 있어", [("200", "g")]),
        ("천이백 그람", [("1200", "g")]),
        ("150ml 있어요", [("150", "mL")]),
        ("50밀리 있어요", [("50", "mL")]),
        ("백 오십 미리 있어", [("150", "mL")]),
        ("이삼백 미리 있어", []),
        ("이 그램 뭐예요", []),
        ("백 개 있어요", []),
        ("2미리 두께로 썰어요", []),
    ],
)
def test_amounts_said_in_words(say, want):
    from app.services.recipe_chat import parsing

    assert [a[:2] for a in parsing.amounts(say)] == want


def test_amount_in_words_is_recorded_without_ai(talk):
    out, _, _ = talk(KIT, MAKE, "육수는 백오십 미리 남아 있어요")
    assert out[-1]["stage"] == "recipe_stock_saved" and "150mL" in md(out[-1])


def _row(r, name):
    row = r["recipe_rows"]["rows"][name]
    return row["status"], row["stock"], row["gap"]


@pytest.mark.parametrize(
    ("say", "name", "want"),
    [
        ("육수가 조금 남아 있어요", "육수", ("have", "조금", None)),
        ("표고버섯 조금 있어", "표고버섯", ("have", "조금", None)),
        ("육수는 한 이백쯤 남아 있어요", "육수", ("have", "약 200mL", "약 800mL")),
        ("소고기는 이삼백 그램 있어", "소고기", ("have", "200~300g", None)),
        ("깻잎 5장 있어요", "깻잎", ("have", "5장", "약 15장")),
        ("깻잎은 한 열 장쯤 있어", "깻잎", ("have", "열 장", "약 10장")),
        ("종이컵 반쯤 육수 있어", "육수", ("have", "종이컵 반쯤", "약 900mL")),
    ],
)
def test_rough_amounts_are_kept_as_said(talk, say, name, want):
    out, shop, _ = talk(KIT, MAKE, say)
    assert out[-1]["stage"] == "dish_have" and _row(out[-1], name) == want and not shop.calls


def test_the_last_amount_said_wins(talk):
    out, _, _ = talk(
        KIT,
        MAKE,
        "육수 100mL 있어요",
        "육수 조금 남았어",
        "육수 보유량 얼마로 기록돼 있어?",
        "육수 300mL 있어요",
        "4인분으로 바꿔 줘",
    )
    assert _row(out[2], "육수")[1] == "100mL" and _row(out[3], "육수")[1:] == ("조금", None)
    assert "어림으로 **조금**" in md(out[4])
    assert _row(out[5], "육수")[1:] == ("300mL", "700mL") and _row(out[6], "육수")[1:] == ("300mL", "1700mL")


@pytest.mark.parametrize(
    "say", ["냉동 보관해도 돼?", "남은 건 얼려도 돼?", "밀푀유나베 얼려 둬도 괜찮아?", "그럼 냉동 보관은 어떻게 해?"]
)
def test_freezing_is_answered_as_storage(talk, say):
    out, shop, _ = talk(KIT, MAKE, say)
    text = md(out[-1])
    assert out[-1]["stage"] == "freeze_talk" and not shop.calls
    assert "얼려서 보관할 수 있어요" in text and "알배추·깻잎" in text and "먹어도 된다고" not in text


def test_freezing_after_products_puts_the_label_first(talk):
    out, _, _ = talk(KIT, "냉동 보관해도 돼?")
    assert out[-1]["stage"] == "freeze_talk" and "포장에 적힌 보관 방법이 먼저" in md(out[-1])


def test_freezing_one_ingredient(talk):
    out, _, _ = talk(KIT, MAKE, "소고기만 얼려도 돼?")
    assert "소고기는 얼려서" in md(out[-1]) and "알배추" not in md(out[-1])


@pytest.mark.parametrize("say", ["녹았는데 다시 얼려도 돼?", "해동한 고기 다시 냉동해도 돼?"])
def test_thawed_food_stays_with_the_safety_answer(talk, say):
    assert talk(KIT, MAKE, say)[0][-1]["stage"] == "eat_safe"


@pytest.mark.parametrize(
    "say", ["냉동 보관해도 되는 빵 추천해 줘", "두부 냉동해도 돼?", "치즈 얼려도 돼?", "냉동 만두 있어?", "먹어도 돼?"]
)
def test_other_words_are_not_taken_as_freezing_this_food(say):
    from app.services.chat import freeze_talk

    assert freeze_talk.asked(say, ["밀푀유나베", "소고기"]) is None


@pytest.mark.parametrize("say", ["버터 50g 있어요", "버터가 50g 남아 있어요", "집에 버터 오십 그램 있어"])
def test_food_outside_the_recipe_keeps_the_recipe(talk, say):
    out, shop, state = talk(KIT, MAKE, say, "표고만 있어")
    assert "버터" in md(out[-2]) and "재료에는 없어서" in md(out[-2]) and not shop.calls
    assert "표고버섯" in md(out[-1]) and state["mode"] == "recipe"


def test_food_in_the_recipe_is_still_recorded(talk):
    out, _, _ = talk(KIT, MAKE, "소고기 200g 있어요")
    assert out[-1]["stage"] == "recipe_stock_saved"


@pytest.mark.parametrize("over", [{}, {"CUSTOMER_LLM_PROVIDER": "openai", "OPENAI_FAST_MODEL": "m"}])
def test_stock_reader_gets_the_openai_key(monkeypatch, over):
    from app.services.nlu import llm_client
    from app.services.recipe_session import direct_stock_chat as ds

    seen = {}

    def chat_json(self, text, *a, **k):
        seen.update(provider=self.provider, model=self.model)
        return {"operation": "set", "ingredient": "생크림", "amount": "150", "unit": "mL"}

    monkeypatch.setattr(ds, "_settings", lambda: {"OPENAI_API_KEY": "k", **over}.get)
    monkeypatch.setattr(llm_client.LLMClient, "chat_json", chat_json)
    got = ds.interpret("생크림은 백오십 미리", [{"name": "생크림", "context": {"ingredient_id": "a"}}])
    assert got["amount"] == "150" and seen["provider"] == "openai"
    assert seen["model"] == over.get("OPENAI_FAST_MODEL", llm_client.DEFAULT_OPENAI_FAST)


@pytest.mark.parametrize(
    "why", ["고객 문장 작업인데 OpenAI 키가 없어 보내지 않았어요", "DeepSeek 설정을 확인해 주세요."]
)
def test_inner_reasons_are_never_shown(make_service, why):
    from tests.services.chat.test_recipe_chat_flow import all_text, start_recipe

    def broken(message, materials):
        raise ValueError(why)

    service = make_service(stock_interpreter=broken)
    res = service.handle(start_recipe(service), message="생크림이 바닥에 깔린 만큼 남아 있어요")
    assert why not in all_text(res) and "**생크림** 남은 양을 숫자로" in all_text(res)
