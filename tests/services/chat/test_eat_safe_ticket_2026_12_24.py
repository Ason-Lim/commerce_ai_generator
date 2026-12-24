"""'먹어도 되나'를 살지 묻는 말로 읽거나 신고로 접수하지 않는다 (2026-12-24, 세 묶음 90장면 측정에서 나온 7개)."""

from __future__ import annotations

import json

import pytest

from app.services.chat import ask_judge, domain, eat_safe
from app.services.cs import tickets
from tests.dialog_eval.world import World
from tests.services.chat.test_domain_ai_2026_11_23 import _Reader, _svc

SAFETY = {"domain": "food_safety", "confidence": "high"}
GOMTANG = (
    "어제 끓여놓은 곰탕 냄비채로 가스레인지 위에 두고 깜빡해서 자버렸어. 지금 냄새는 멀쩡한데 펄펄 끓여 먹으면 ㄱㅊ?"
)


def _text(res) -> str:
    return json.dumps(res["blocks"], ensure_ascii=False)


@pytest.mark.parametrize(
    "text",
    [
        GOMTANG,
        "아까운디... 그냥 한 그릇만 먹어봐도 되려나, 아니면 버리고 새로 살까?",
        "냉장고 문을 밤새 덜 닫았는데 안에 있던 달걀 먹어도 되나",
        "열린 소스 냉장고에 두 달인데 아직 바르고 먹어도 돼?",
        "정전됐는데 냉동실 고기 먹어도 돼?",
        "상온에 이틀 둔 김밥 먹어도 돼?",
    ],
)
def test_kept_food_questions_get_the_safety_answer(sqlite_db, text):
    assert eat_safe.read(text) and ask_judge.detect(text, {}) is None
    r = World(sqlite_db).ask(text)
    assert r["stage"] == "eat_safe" and "사셔도" not in r["text"]


@pytest.mark.parametrize(
    "text",
    [
        "저녁에 먹으면 괜찮은 간식 추천해줘",
        "하루에 세 개 먹어도 돼?",
        "사과 껍질 버리지 말고 먹어도 돼?",
        "6개월 된 아기 두부 먹어도 돼?",
    ],
)
def test_other_eating_questions_are_not_kept_food(text):
    assert eat_safe.read(text) is None


def test_reheating_is_not_a_fix():
    assert "다시 끓이거나 익혀도" in eat_safe.md("old", GOMTANG)


@pytest.mark.parametrize(
    "text",
    [
        "뚜껑 부풀진 않았어",
        "색이 좀 진해진 것 같기도",
        "손으로 만지면 좀 차갑긴 해 그럼 익혀 먹을까",
        "그냥 한 입만 먹어 볼까",
    ],
)
def test_follow_up_about_the_same_food(sqlite_db, text):
    w = World(sqlite_db)
    w.ask("유통기한 이틀 지난 요거트 먹어도 돼?")
    r = w.ask(text)
    assert r["stage"] == "eat_safe" and "드셔도 된다고 말씀드릴 수는 없어요" in r["text"]


@pytest.mark.parametrize(
    "text",
    [
        "색이 예쁜 걸로",
        "튀기는 거 말고",
        "끓여 먹는 라면은?",
        "조금만 더 싼 거",
        "새 요거트 찾아줘",
        "냄새 안 나는 간식",
        "버리고 새로 살 거 추천해줘",
    ],
)
def test_new_requests_are_not_follow_ups(text):
    assert not eat_safe.follow(text)


def test_eating_a_named_food_never_says_buy(sqlite_db):
    r = World(sqlite_db).ask("두부 먹어도 돼?")
    assert "사셔도" not in r["text"] and "먹어도 된다고 말씀드릴 수 없어요" in r["text"]
    assert ask_judge.detect("냉동 만두 사도 돼?", {})["eat"] is False


@pytest.mark.parametrize(
    "text", ["뚜껑 부풀진 않았어", "그리고 달걀을 열어 보니 상한 것 같아 버렸어요. 달걀 빼고 다시 알려 주세요."]
)
def test_ai_food_safety_without_a_report_opens_no_ticket(sqlite_db, text):
    reader = _Reader(SAFETY)
    res = _svc(sqlite_db, [], reader).handle(None, message=text)
    assert tickets.queue() == [] and "접수 번호" not in _text(res)
    if reader.calls:
        assert res["stage"] == "eat_safe" and eat_safe.REPORT_CHIP in _text(res)


@pytest.mark.parametrize(
    "text",
    [
        "만두 먹고 속이 안 좋아요",
        "과자에서 플라스틱 조각이 나왔는데 산 거예요",
        "입술이 부었어요",
    ],
)
def test_ai_food_safety_with_a_real_report_still_opens_a_ticket(sqlite_db, text):
    assert domain.reported(text)
    svc = _svc(sqlite_db, [], _Reader(SAFETY))
    res = svc.handle(None, message=text)
    assert res["stage"] == "domain_food_safety" and len(tickets.queue()) == 1


@pytest.mark.parametrize(
    "text",
    ["어제 산 우유가 상했어요", "주문한 굴이 상한 것 같아요", "택배로 온 고기가 다 녹아 있었어요", "먹었더니 토했어요"],
)
def test_reports_are_recognised(text):
    assert domain.reported(text)


def test_report_chip_opens_a_ticket(sqlite_db):
    _svc(sqlite_db, [], None).handle(None, message=eat_safe.REPORT_CHIP)
    assert [q["domain"] for q in tickets.queue()] == ["food_safety"]


@pytest.mark.parametrize(
    "text", ["원룸살아서냉동실없대택배상온보관되는걸루", "택배상자에 담긴 과일", "양배상추", "채소송송 썬 거"]
)
def test_joined_words_are_not_a_dispute(text):
    assert domain.by_rules(text) is None


@pytest.mark.parametrize("text", ["손해배상 해주세요", "배상 요구할게요", "택배 배상해줘", "소송 걸 거예요"])
def test_real_disputes_stay(text):
    assert domain.by_rules(text).domain == "dispute"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("복숭아 한쪽이 물러졌는데 그 부분만 잘라내면 되겠지", "soft"),
        ("사과에 멍이 들었는데 도려내고 먹으면 돼?", "soft"),
        ("무른 딸기 먹어도 돼?", "soft"),
        ("토마토가 짓물렀는데 그 부분만 떼고 먹어도 될까", "soft"),
        ("귤에 곰팡이가 폈는데 그 부분만 잘라내면 되겠지", "spoiled"),
        ("사과 한쪽이 썩었는데 도려내고 먹어도 돼?", "spoiled"),
        ("두부가 물러졌는데 먹어도 돼?", "spoiled"),
    ],
)
def test_soft_or_rotten_produce(sqlite_db, text, kind):
    assert eat_safe.read(text) == kind
    r = World(sqlite_db).ask(text)
    assert r["stage"] == "eat_safe" and "사셔도" not in r["text"]


def test_soft_peach_then_sour_smell(sqlite_db):
    w = World(sqlite_db)
    r = w.ask("복숭아 한쪽이 물러졌는데 그 부분만 잘라내면 되겠지")
    assert "통째로 버리기" in r["text"] and "멍든 자국뿐이라면" in r["text"]
    r = w.ask("사진은 없고 시큼한 냄새가 나는 것 같아")
    assert r["stage"] == "eat_safe" and "통째로 버리시는 쪽" in r["text"]


@pytest.mark.parametrize(
    "text",
    [
        "무른 복숭아 추천해줘",
        "안 무른 딸기 찾아줘",
        "무가 너무 물러졌어",
        "사과 깎아 먹으면 돼?",
        "수박 잘라 먹으면 되지",
        "대파 잘라서 넣으면 돼?",
        "감자가 물러질 때까지 끓이면 돼?",
        "눌린 치즈 토스트 만들고 싶어",
    ],
)
def test_ordinary_soft_and_cut_talk_is_untouched(text):
    assert eat_safe.read(text) is None
