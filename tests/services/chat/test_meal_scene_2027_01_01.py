"""2027-01-01 사용자가 준 설계 글의 예시 — 음식 이름 없이 끼니와 형편만 말한 문장 (meal_scene.py)."""

import pytest

from app.services.chat import body_talk as bt, meal_scene as ms
from tests.dialog_eval.world import World


@pytest.fixture(params=[False, True], ids=["규칙", "AI 먼저"])
def w(sqlite_db, request):
    w = World(sqlite_db)
    w.s.first_reader = (lambda *_a: {"act": "unknown", "confidence": "high"}) if request.param else None
    return w


@pytest.mark.parametrize(
    ("say", "food"),
    [
        ("출근 전에 5분 아침", "간장계란밥"),
        ("퇴근하고 혼자 저녁", "순두부찌개"),
        ("자기 전에 배고파", "연두부"),
        ("일요일 브런치 두 명", "프렌치토스트"),
        ("술 안 마시는 사람 안주", "계란말이"),
        ("야식으로 먹을 혼술 안주 추천", "어묵탕"),
        ("엄마 속 편한 아침", "흰죽"),
        ("입맛 없을 때 먹을 거", "오이냉국"),
        ("직장인 점심 간단한 식사 메뉴", "유부초밥"),
    ],
)
def test_scene_gets_dishes_not_a_search(w, say, food):
    r = w.ask(say)
    assert r["stage"] == ms.STAGE and food in r["text"] and not r["queries"]


@pytest.mark.parametrize(
    "say",
    [
        "저녁 뭐 먹지", "점심 추천해줘", "야식 추천해줘", "브런치 추천해줘", "아침에 먹을 빵 추천해줘", "간단한 김치찌개 레시피",
        "혼자 먹을 만두 찾아줘", "안주로 먹을 오징어", "3만원 이하 저녁 메뉴", "간단한 아이 아침", "저녁 네 명 간단하게", "사과 추천해줘",
        "두 명이 먹을 브런치 메뉴 추천", "혼자 여행", "퇴근 시간", "맥주 추천해줘", "어제 산 맥주 어디 거야", "왜 점심 먹으면 졸려?",
    ],
)  # fmt: skip
def test_left_to_other_roads(say):
    assert ms.read(say) is None


def test_follow_changes_dishes(w):
    w.ask("퇴근하고 혼자 저녁")
    r = w.ask("안 매운 걸로")
    assert r["stage"] == ms.STAGE and "김치볶음밥" not in r["text"] and "잔치국수" in r["text"]
    assert w.ask("다른 거")["text"].startswith("이 조건으로")


def test_drink_talk_is_not_kept_and_not_called_safe(w, sqlite_db):
    r = w.ask("내 주량은 소주 한 병이야")
    assert "안전한 양이라는 뜻은 아니에요" in r["text"]
    assert w.ask("어제 맥주 두 캔 마셨어")["stage"] == ms.STAGE
    with sqlite_db.write() as c:
        rows = str(c.execute("SELECT state_json FROM recipe_chat_session").all())
    assert "소주" not in rows and "맥주" not in rows


@pytest.mark.parametrize(
    ("say", "state"),
    [
        ("속이 더부룩한데 뭐 먹지", "더부룩함"),
        ("속이 메스꺼운데 먹을 만한 거", "메스꺼움"),
        ("어제 달렸더니 아무것도 안 넘어가네", "숙취"),
        ("어제 너무 달렸더니 술 깨는 게 필요해", "숙취"),
    ],
)
def test_new_states(w, say, state):
    assert state in bt.read(say)["states"]
    assert w.ask(say)["stage"] == bt.STAGE


@pytest.mark.parametrize("say", ["속이 쓰린데 계속 토해", "속이 더부룩하고 가슴이 아파", "메스꺼운데 소변이 안 나와"])
def test_danger_comes_first(say):
    assert bt.read(say)["kind"] == "urgent"


def test_all_chips_are_understood():
    for k in ("skip", "capacity", "drank"):
        for c in ms.answer({"kind": k, "meal": "아침"})[1]:
            assert ms.read(c) or bt.read(c) or "레시피" in c
