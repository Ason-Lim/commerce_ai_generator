"""2027-01-01 사용자: 숙취·속쓰림·혈당·변비에 먹을 것을 물으면 답한다 (body_talk.py). 몸 상태는 기록에 남기지 않는다."""

import re

import pytest

from app.services.chat import body_talk as bt
from tests.dialog_eval.world import World


@pytest.fixture(params=[False, True], ids=["규칙", "AI 먼저"])
def w(sqlite_db, request):
    w = World(sqlite_db)
    w.read = []

    def reader(*a):
        w.read.append(a)
        return {"act": "health", "confidence": "high"}

    w.s.first_reader = reader if request.param else None
    return w


ASKED = [
    ("아침에 숙취 해소에 좋은 음식", "콩나물국"),
    ("속이 쓰리는데 추천 음식", "계란찜"),
    ("혈당이 낮은 음식", "잡곡밥"),
    ("변비에 좋은 음식", "그린키위"),
]


@pytest.mark.parametrize(("say", "food"), ASKED)
def test_four_asks_get_foods_without_products(w, say, food):
    r = w.ask(say)
    assert r["stage"] == bt.STAGE and food in r["text"] and "피하세요" in r["text"]
    assert not r["queries"] and not w.read  # 상품을 찾지 않고, AI 로도 보내지 않는다
    assert "전문가와 상의" not in r["text"]


@pytest.mark.parametrize(("say", "_food"), ASKED)
def test_state_is_not_saved(w, sqlite_db, say, _food):
    w.ask(say)
    with sqlite_db.write() as conn:
        rows = str([dict(r) for r in conn.execute("SELECT state_json FROM recipe_chat_session").mappings().all()])
    assert bt.MARK in rows and not re.search(r"숙취|쓰리|혈당|변비", rows)


@pytest.mark.parametrize(
    ("say", "kind"),
    [
        ("저혈당지수 음식 추천해줘", "food"),
        ("혈당 안 올리는 야식", "food"),
        ("혈당이 낮아서 손이 떨려", "low"),
        ("저혈당일 때 먹을 거", "low"),
        ("속 쓰린데 가슴이 조여", "urgent"),
        ("변비인데 배가 너무 아프고 토했어", "urgent"),
        ("부모님이 당뇨신데 저녁 뭐 해 드리지", "food"),
        ("술 마신 다음 날 먹기 좋은 음식", "food"),
        ("속이 쓰려요", "food"),
    ],
)
def test_kinds(say, kind):
    assert bt.read(say)["kind"] == kind


@pytest.mark.parametrize(
    "say",
    [
        "해장국 추천해줘",
        "당뇨 간식 추천해줘",
        "당뇨인데 이거 먹어도 돼?",
        "혈당이 왜 올라?",
        "숙취에 좋은 콩나물국 레시피",
        "속 쓰릴 때 먹을 죽 추천해줘",
        "속이 안 쓰린 커피",
        "변비는 없어 과일 추천해줘",
        "아이가 변비인데 뭐 먹이지",
        "임신 중인데 변비에 좋은 음식",
        "숙취해소제 추천해줘",
        "당뇨에 좋은 장보기 목록 만들어줘",
        "계속 쓰라고 하지 마",
        "사과 추천해줘",
    ],
)
def test_left_to_other_roads(say):
    assert bt.read(say) is None


def test_low_sugar_answer_is_the_opposite():
    md, chips = bt.answer(bt.read("혈당이 낮아서 손이 떨려"))
    assert "당을 바로" in md and "119" in md and "잡곡밥" not in md and not chips


def test_two_states_drop_foods_that_clash():
    md, chips = bt.answer(bt.read("속이 쓰리고 변비도 있는데 뭐 먹지"))
    assert "키위" not in md.split("피하세요")[0] and not any("키위" in c or "사과" in c for c in chips)


def test_answers_make_no_health_claims():
    for say, _ in ASKED:
        md, _chips = bt.answer(bt.read(say))
        assert not re.search(r"치료(?!가)|낫게|효과|효능|풀어\s*(?:줘|준|주)|해소|우유", md)


def test_follow_up_asks_again_and_chip_finds_goods(w):
    w.ask("속이 쓰리는데 추천 음식")
    r = w.ask("다른 건 없어?")
    assert r["stage"] == bt.STAGE and "남기지 않아서" in r["text"]
    for c in bt.AGAIN_CHIPS:
        assert bt.read(c)["kind"] == "food"


def test_emergency_words_still_win(w):
    assert w.ask("숙취인데 의식이 없어요")["stage"] == "domain_emergency"


@pytest.mark.parametrize(
    "say",
    [
        "피를 토했어",
        "토했는데 피가 섞여 나와",
        "변에 피가 섞여 나와",
        "검은 변이 나와",
        "가슴이 아프고 숨이 차",
        "남편이 피를 토했어",
    ],
)
def test_danger_without_food_words_goes_to_hospital(w, say):
    """2027-01-01 사이트: '피를 토했어'에 병원 안내가 없고 운영팀 문의만 접수됐다."""
    r = w.ask(say)
    text = r["text"]
    assert r["stage"] == bt.STAGE and "응급실" in text and "119" in text and "접수 번호" not in text


@pytest.mark.parametrize(
    "say",
    [
        "피를 토하는 꿈 꿨어",
        "만두피 토핑 추천",
        "선지피 토막",
        "닭가슴살 통증",
        "피자 토핑 추천",
        "강아지가 피를 토했어",
        "가슴살 아삭한 샐러드",
    ],
)
def test_danger_is_not_read_into_other_words(say):
    assert bt.read(say) is None


@pytest.mark.parametrize(
    "say", ["속이 더부룩해", "배가 더부룩해요", "속이 너무 더부룩하고 답답해", "속이 메스꺼워", "속이 울렁거려"]
)
def test_bare_state_gets_foods(say):
    assert bt.read(say)["kind"] == "food"
