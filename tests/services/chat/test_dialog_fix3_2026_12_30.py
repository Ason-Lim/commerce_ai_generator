"""2026-12-30 세 번째 대화 점검(새 문장 92차례)에서 틀린 문장 — 짧은 이어 말, 장보기 인원, 며칠치 식단, 바로 답할 말."""

import pytest

from app.services.chat import (
    baby_food,
    first_read as fr,
    follow_ask,
    followup,
    food_talk,
    fruit_keep,
    help_say,
    meal_set,
    quick_say as qs,
    shop_list as sl,
)
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp


@pytest.fixture
def w(sqlite_db):
    w = World(sqlite_db)
    w.shop.table = dict(
        w.shop.table,
        갈비탕=[_cp("양반 왕갈비탕, 460g, 2개", 10050, 801), _cp("비비고 갈비탕 700g", 8900, 802), _cp("명가 갈비탕, 4개, 1kg", 52650, 803)],
        식용유=[_cp("콩기름 식용유 900ml", 3900, 811), _cp("카놀라유 식용유 1.8L", 7900, 812)],
        **{"떡볶이 밀키트": [_cp("국물 떡볶이 밀키트 2인분", 6900, 821), _cp("떡볶이 밀키트 4인분", 11900, 822)]},
        라면=[_cp("신라면 120g 5개", 4150, 831), _cp("안성탕면 125g 5개", 4300, 832), _cp("곰탕 라면 110g 5개", 5200, 833)],
    )  # fmt: skip
    w.shop.table["갈비탕 700g"] = w.shop.table["갈비탕"]
    return w


TALK = {
    "food_talk": {"topic": "국에 쓰는 간장", "foods": ["국간장", "진간장"]},
    "turns": [{"text": "국 끓일 땐 뭐 써?", "stage": food_talk.STAGE}],
}
SHOP = {
    "mode": "shopping",
    "want_food": {"food": "황태채"},
    "turns": [{"text": "황태채 찾아줘", "stage": "shopping"}],
}


@pytest.mark.parametrize(
    ("text", "state", "want"),
    [
        ("떡뽁이 밀키드 추쳔", {}, "떡볶이 밀키트 추천"),
        ("2인붕", {}, "2인분"),
        ("그걸로 하나 추천", TALK, "국간장 추천해줘"),
        ("그걸로 1kg", TALK, "국간장 1kg 찾아줘"),
        ("300그람 정도면 돼", SHOP, "300g으로"),
        ("5개 묶음 말고 낱개로는 안 팔아?", SHOP, "황태채 낱개로 찾아줘"),
        ("갈비탕 아까 본 것 중에 양 많은 거", SHOP, "아까 갈비탕 중에 양이 제일 많은 거"),
        ("300그람 넣으면 돼?", SHOP, "300그람 넣으면 돼?"),
        ("그걸로 하나 추천", {}, "그걸로 하나 추천"),
        ("300g이면 돼", {}, "300g이면 돼"),
        ("사과 추천해줘", SHOP, "사과 추천해줘"),
    ],
)
def test_mend(text, state, want):
    assert qs.mend(text, state) == want


def test_other_idea_after_cook_stays_in_kitchen():
    s = {"talk_read": {"have": ["남은 치킨"]}, "turns": [{"text": "남은 치킨으로 뭐 해 먹지", "stage": "fr_cook"}]}
    assert qs.mend("밥 말고 다른 걸로", s).startswith("새로 사지 않고 남은 치킨으로 만들 요리")
    assert qs.mend("두번째 걸로 자세히", s) == "두번째 거 레시피"
    assert qs.mend("다른 상품 추천해줘", s) == "다른 상품 추천해줘"


@pytest.mark.parametrize(
    ("text", "stage"),
    [
        ("장바구니에 넣어줘", "quick_cart"),
        ("주문 좀 넣어줘", "quick_cart"),
        ("전화번호는?", "quick_phone"),
        ("내일 아침까지 오는 거만 보여줘", "quick_arrive"),
        ("담임선생님께 뭐 드리면 좋을까", "quick_teacher"),
        ("꿀 살 건데 진짜 꿀인지 어떻게 알아", "quick_honey"),
        ("임신 중인데 참치회 먹어도 돼", "quick_tuna"),
        ("어제 과음했더니 속이 뒤집어진다", "quick_drunk"),
    ],
)
def test_fixed_answers(text, stage):
    assert qs.read(text, {})["stage"] == stage


@pytest.mark.parametrize(
    "text",
    [
        "꿀 추천해줘",
        "주문 전에 뭘 확인해야 해?",
        "참치 추천해줘",
        "학원 선생님께 드릴 선물 추천해줘",
        "해장국 추천해줘",
        "내일 아침에 먹을 빵 추천해줘",
        "로켓배송만 보여줘",
        "전화 주문 되는 떡집 찾아줘",
        "떡이 좋아",
    ],
)
def test_shopping_words_are_not_taken(text):
    assert qs.read(text, SHOP) is None


def test_trouble_and_follow_go_to_food_talk():
    assert qs.read("갈치 한 토막씩 구우려는데 자꾸 부서져", {})["talk"]
    assert qs.read("그럼 떡이 낫나", dict(SHOP, want_food={"food": "식빵"}))["topic"] == "식빵, 떡"
    after = {"fruit_keep": {"food": "사과"}, "turns": [{"text": "사과 냉장고", "stage": fruit_keep.STAGE}]}
    assert "배추김치" in qs.read("배추김치랑 같이?", after)["talk"]
    fish = {"food_talk": {"topic": "갈치 굽기"}, "turns": [{"text": "갈치", "stage": food_talk.STAGE}]}
    assert follow_ask.in_talk("밀가루 없으면?", fish) and follow_ask.in_talk("전분은 돼?", fish)
    assert not follow_ask.in_talk("쌀은 추천해줘", fish)


def test_tuna_follow(w):
    w.ask("임신 중인데 참치회 먹어도 돼")
    r = w.ask("그럼 익힌 건?")
    assert r["stage"] == "quick_tuna" and "400g" in r["text"] and "100g" in r["text"]


def test_oil_ran_out_then_back(w):
    w.ask("갈비탕 추천해줘")
    assert "식용유" in w.ask("아 맞다 식용유 다 썼다")["items"][0]["title"]
    assert "명가 갈비탕" in w.ask("갈비탕 아까 본 것 중에 양 많은 거")["text"]


def test_bare_amount_keeps_what_was_said(w):
    w.ask("갈비탕 추천해줘")
    w.ask("만 원 안쪽으로")
    r = w.ask("700그람 정도면 돼")
    assert "비비고 갈비탕 700g" in r["items"][-1]["title"] and "앞서 고른 조건 **예산 1만원 이하**" in r["text"]


def test_refund_dispute_goes_to_dispute():
    assert not help_say.refund_ask("환불도 안 되고 보상해 주세요") and help_say.refund_ask("교환 돼요?")


def test_no_third_idea():
    s = {
        "listed": {"stage": "fr_cook", "names": ["치킨마요덮밥", "치킨볶음밥"]},
        "turns": [{"text": "뭐 해 먹지", "stage": "fr_cook"}],
    }
    got = qs.read(qs.mend("세번째 걸로 자세히", s), s)
    assert "두 가지" in got["md"] and got["chips"] == ["치킨마요덮밥 레시피 알려줘", "치킨볶음밥 레시피 알려줘"]


def test_typos_find_the_food(w):
    assert "떡볶이" in w.ask("떡뽁이 밀키드 추쳔")["items"][0]["title"]


def test_mild_ramen_has_no_spicy_brand(w):
    titles = [x["title"] for x in w.ask("안 매운 라면 추천")["items"]]
    assert titles and not any("신라면" in x for x in titles)
    assert followup.mentions("매운 것", "진라면 매운맛") and not followup.mentions("매운 것", "진라면 순한맛")


def test_refund_and_phone(w):
    assert w.ask("여기서 산 거 환불 돼요?")["stage"] == "domain_affiliate"
    assert "전화 상담을 하지 않아요" in w.ask("전화번호는?")["text"]
    assert not help_say.refund_ask("환불 안 되는 상품 빼고 추천해줘") and not help_say.refund_ask(
        "선물 교환하기 좋은 과자"
    )


def test_family_on_the_list():
    before = {"people": 4, "dishes": ["비빔밥", "된장국"], "items": []}
    assert sl.edit("어른 셋 애 둘이야", before, True) == {"kind": "people", "n": 5}
    assert sl.edit("된장국 말고 미역국으로 바꾸자", before, True) == {
        "kind": "swap",
        "gone": ["된장국"],
        "new": [("미역국", "")],
    }
    assert sl.people_of("어른 둘 아이 하나") == 3 and sl.people_of("여섯 명 먹을 거야") == 6


def test_kids_breakfast_plan(w):
    r = w.ask("이번 주 평일 애들 아침 뭐 줄지 골라줘")
    assert "5일치" in r["text"] and "안 맵게" in r["text"]
    r = w.ask("금요일은 소풍이라 빼고")
    assert "4일치" in r["text"] and "**금요일**" not in r["text"]
    assert any(x in w.ask("화요일은 빵 종류로")["text"] for x in ("토스트", "샌드위치"))
    assert w.ask("이대로 살 거 정리")["stage"] == "shop_list"


def test_three_dinners(w):
    assert "3일치" in w.ask("사흘 동안 혼자 저녁 해먹을 거 짜줘")["text"]
    r = w.ask("둘째날 매운 거 말고")
    assert "3일치" in r["text"] and "그 끼니만" in r["text"]
    assert "겹쳐 쓰는 재료" in w.ask("재료 남는 거 없게")["text"]


@pytest.mark.parametrize(
    "text", ["아침에 먹을 거 추천해줘", "주말에 뭐 먹을지 추천해줘", "사흘 전에 산 두부 먹어도 돼?"]
)
def test_not_a_plan(text):
    assert not meal_set.asks_days(text)


def test_baby_cheese_and_salt():
    got = baby_food.read("15개월 아기 치즈 먹여도 되나요")
    assert got["item"] == "치즈" and "살균" in baby_food.md(got)
    assert "이르다" in baby_food.md(baby_food.read("4개월 아기 치즈 먹여도 돼?"))
    assert baby_food.follow("짠 건 안 좋지?", got) == "salt" and "나트륨" in baby_food.follow_md("salt", got)


def test_sweet_persimmon_keeps_cold():
    assert "김치냉장고" in fruit_keep.md(fruit_keep.read("근데 단감 실온에 둬도 돼?"))
    assert fruit_keep.read("감 냉장고에 둬도 돼?")["food"] == "감"


def test_rice_cake_to_eat_is_not_for_tteokbokki():
    out = {"act": "find", "confidence": "high", "kinds": ["떡볶이떡", "절편", "인절미"]}
    assert fr.validate(out, "냉동실에 넣어 두고 먹을 떡 좀", {})[0]["kinds"][0] == "절편"
    assert fr.validate(out, "떡볶이 해 먹을 떡 좀", {})[0]["kinds"][0] == "떡볶이떡"
