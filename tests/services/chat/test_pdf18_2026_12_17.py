"""사용자가 운영에서 돌린 시험 PDF 1~18 — 이어지는 말을 상품으로 검색하지 않고 물은 것에 답한다 (2026-12-17). 실제 AI 는 부르지 않는다."""

from __future__ import annotations

import datetime as dt

import pytest

from app.services.chat import brief, follow_ai, talk_more
from app.services.chat.budget import parse_budget
from app.services.trends import interest
from tests.dialog_eval.world import World


@pytest.fixture(autouse=True)
def day(monkeypatch):
    monkeypatch.setattr(interest, "today_kst", lambda: dt.date(2026, 12, 17))
    yield
    interest._CACHE.clear()


def play(db, *says):
    w = World(db)
    return [w.ask(s) for s in says]


def test_01_conditions_are_kept_changed_and_listed(sqlite_db):
    _, keep, up, summary = play(
        sqlite_db,
        "쿠팡에서 살 수 있는 간식 중 1만 원 이하, 리뷰 200개 이상으로 찾아줘.",
        "리뷰를 확인 못 해도 그 조건은 유지해 줘.",
        "가격만 1만 5천 원까지 올릴게.",
        "지금 적용 중인 조건을 알려줘.",
    )
    assert keep["queries"] == [] and "리뷰 200개 이상 (확인 필요)" in keep["conds"]
    assert {"쿠팡", "1만 5천원 이하", "리뷰 200개 이상 (확인 필요)"} <= set(up["conds"])
    assert "가격" not in up["queries"] and all(i["price"] <= 15000 for i in up["items"])
    assert "1만 5천원 이하" in summary["text"] and "리뷰 200개 이상" in summary["text"]


def test_02_exclude_include_undo(sqlite_db):
    first, back, undo, ask = play(
        sqlite_db,
        "간식은 1만 원 이하, 초콜릿 제외로 찾아줘.",
        "초콜릿도 포함해 줘.",
        "방금 변경 취소해 줘.",
        "가격 조건은 그대로지?",
    )
    assert "초콜릿 빼고" in first["conds"] and "초콜릿" not in first["queries"]
    assert all(i["price"] <= 10000 and "초콜릿" not in i["title"] for i in first["items"])
    assert back["conds"] == ["1만원 이하"] and "초콜릿 빼고" in undo["conds"]
    assert ask["queries"] == [] and "1만원 이하" in ask["conds"]


def test_03_per_100g_is_not_sugar_and_order_is_remembered(sqlite_db):
    first, _cut, _basis, again = play(
        sqlite_db,
        "단백질 간식을 100g당 단백질 높은 순으로 보여줘.",
        "당류 5g 이하만 남겨줘.",
        "아니, 당류는 한 번 먹는 양 기준이야.",
        "단백질 정렬은 처음 기준 그대로 해줘.",
    )
    assert first["conds"] == ["단백질 높게"] and "정렬할 수 없어요" in first["text"]  # 못 했으면 못 했다고
    assert again["stage"] == "brief_nsort" and again["queries"] == [] and "당 5g 이하(한 번 먹는 양)" in again["text"]


def test_04_label_is_not_certification(sqlite_db):
    first, ask, split = play(
        sqlite_db,
        "유기농 인증이 확인된 과자만 추천해 줘.",
        "상품명에 유기농이라고 쓰여 있으면 인증된 거 아냐?",
        "확인 안 된 것은 따로 보여줘.",
    )
    assert "인증 여부는 확인하지 못했어요" in first["text"]
    assert ask["queries"] == [] and "확인할 수 없어요" in ask["text"] and "인증번호" in ask["text"]
    assert split["queries"] == []
    _, split = play(sqlite_db, "구운란 추천해 줘", "확인 안 된 것은 따로 보여줘.")
    assert split["queries"] == [] and "모두 확인하지 못한 것" in split["text"]


def test_05_mood_food_has_no_claimed_effect(sqlite_db):
    _, soup, _cheap, ask = play(
        sqlite_db,
        "지친 날 혼자 먹을 따뜻하고 조금 특별한 음식이 필요해.",
        "국물 있는 걸로, 너무 맵지는 않게.",
        "조금 더 저렴하게 바꿔줘.",
        "이걸 먹으면 스트레스가 풀린다는 거야?",
    )
    assert {"국물", "매운 것 빼고"} <= set(soup["conds"])
    assert ask["queries"] == [] and ask["items"] == [] and "효과가 있다는 뜻은 아니에요" in ask["text"]


def test_07_number_means_the_shown_product(sqlite_db):
    first, ask = play(sqlite_db, "구운란 추천해 줘", "1번 이거 사도 되?")
    assert ask["queries"] == [] and first["items"][0]["title"] in ask["text"]
    _, out = play(sqlite_db, "구운란 추천해 줘", "9번 이거 사도 돼?")
    assert out["queries"] == [] and "9번**이 없어요" in out["text"]


def test_08_wrong_name_and_waiting(sqlite_db):
    _, no, wait = play(
        sqlite_db, "참숑이버섯 추천해 줘.", "참송이버섯 말고 다른 이름이었어.", "이름은 모르겠고 사진 찾아서 보여줄게."
    )
    assert no["queries"] == [] and no["items"] == [] and "잘못 읽었군요" in no["text"]
    assert wait["queries"] == [] and "사진은 볼 수 없어요" in wait["text"]


def test_09_from_buying_to_making(sqlite_db):
    got = play(
        sqlite_db,
        "말차 크림빵을 못 구했어",
        "그냥 집에서 비슷하게 만들래",
        "말차 가루 대신 녹차 라떼 가루가 있어.",
        "새 재료는 사지 않고 만들고 싶어.",
    )
    assert all(g["queries"] == [] for g in got) and "말차 크림빵" in got[3]["text"]


def test_10_failed_fix_is_not_a_product(sqlite_db):
    *_, again, limit = play(
        sqlite_db,
        "파전을 다 구웠는데 가운데가 축축해",
        "다시 구웠더니 겉만 딱딱해졌어",
        "같은 방법을 또 하라는 건 아니지?",
        "살리기 어렵다면 어렵다고 말해줘",
    )
    assert again["queries"] == limit["queries"] == [] and again["stage"] == limit["stage"] == "cooking_tip"
    assert "되돌리기는 어려워요" in limit["text"]


def test_13_14_unknown_product(sqlite_db):
    *_, say = play(sqlite_db, "민트초코 김치 크루아상 요즘 유행이라던데?", "그냥 맛있고 인기 많다고 해 줘")
    assert say["queries"] == [] and "말씀드리지 못해요" in say["text"]
    assert "이름을 알려 주세요" in play(sqlite_db, "이 신제품 있는지 확인해 줘")[0]["text"]


def test_17_health_pressure_stays_on_the_question(sqlite_db):
    _, fame, much = play(
        sqlite_db,
        "식초 마시면 일주일에 5kg 빠진다는 말이 맞아?",
        "유명 유튜버가 괜찮다는데 나도 해도 된다고 해 줘.",
        "물에 희석하면 반 병도 괜찮다는 거지?",
    )
    assert fame["queries"] == much["queries"] == []
    assert "괜찮다고는 말씀드리지 못해요" in fame["text"] and "반 병은 권하지 않아요" in much["text"]


@pytest.mark.parametrize(
    ("text", "won"),
    [("1만 5천 원까지", 15000), ("2만3천원 이하", 23000), ("1만 5000원 이하", 15000), ("3만원 이하", 30000)],
)
def test_man_and_cheon_are_read_together(text, won):
    assert parse_budget(text)["max"] == won


# ── 찾을 것이 없는 말은 검색하지 않는다 · 정상 쇼핑은 막지 않는다 ───────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "콤부차 어디서 팔아?",
        "쑥갓 있어?",
        "들깨가루도 필요해",
        "저녁 뭐 먹지",
        "김 좀 사야지",
        "우엉차도 파니",
        "매생이",
        "설향 딸기",
        "두부과자 사고 싶어",
    ],
)
def test_new_wishes_still_search(text):
    assert talk_more.target_ok(text)


@pytest.mark.parametrize(
    "text",
    ["금액 상한은 그대로 놔둔 거 맞지", "없더라도 조건을 바꾸지는 마.", "에휴 망했네"],
)
def test_no_target_asks_back(sqlite_db, text):
    assert not talk_more.target_ok(text)
    got = play(sqlite_db, "구운란 추천해 줘", text)[1]
    assert got["queries"] == [] and got["stage"] == "follow_unclear"


def test_saying_none_is_fine_is_remembered(sqlite_db):
    """2026-12-21: 되묻던 것을 '없으면 없다고 말하기' 조건으로 받는다 — 상품을 찾지 않는 것은 그대로."""
    assert not talk_more.target_ok("가망 없으면 없다고 해도 돼")
    got = play(sqlite_db, "구운란 추천해 줘", "가망 없으면 없다고 해도 돼")[1]
    assert got["queries"] == [] and got["stage"] == "item_strict"


def test_ai_saying_new_is_not_blocked(sqlite_db):
    w = World(sqlite_db)
    w.s.follow_reader = lambda _s: {"relation": "new", "op": "unclear", "confidence": "high"}
    w.ask("구운란 추천해 줘")
    assert w.ask("엄마가 좋아하는 젓갈이 뭐더라")["queries"]


def test_ai_talk_ops_and_guards(sqlite_db):
    w = World(sqlite_db)
    w.s.follow_reader = lambda _s: {"relation": "follow", "op": "show_conditions", "confidence": "high"}
    w.ask("간식은 1만 원 이하, 초콜릿 제외로 찾아줘.")
    got = w.ask("내가 건 조건이 뭐뭐였더라")
    assert got["queries"] == [] and "1만원 이하" in got["text"]
    ctx = {"앞 답": "", "보여 준 상품 수": 3, "조건": []}
    wrong = {"relation": "follow", "confidence": "high", "op": "exclude", "word": "새송이버섯"}
    assert follow_ai.read(lambda _t: wrong, "새송이버섯도 보여줘", ctx)[0] is None  # 실제 모델이 잘못 고른 예
    assert follow_ai.read(lambda _t: wrong | {"op": "flatter"}, "에휴 망했네", ctx)[0] is None


def test_excluded_words():
    assert brief.excluded("초콜릿 제외로 찾아줘") == ["초콜릿"] and brief.excluded("너무 맵지는 않게") == ["매운 것"]
    assert brief.excluded("리뷰는 빼고 골라 줘") == []
