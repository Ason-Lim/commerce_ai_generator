"""사용자 시험 대화 10세트 (2026-12-18) — 검색 전에 읽는 말 · 조건 기억 · 보여 준 목록의 망설임.

운영에서 '그만 찾아줘'를 '그만'으로, '한 곳으로 보내면 돼'를 '한 곳'으로, '30% 할인이라는데'를 '30%'로,
'처음 먹어 보는 사람에게 맞는 것 하나만'을 '하나'(생수)로 검색했다.
"""

from __future__ import annotations

import pytest

from app.services.chat import talk_gate
from app.services.chat.budget import parse_budget
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp


def _snacks():
    return [
        _cp("천하장사 오리지날 간식 소시지 10개", 9900, 1),
        _cp("허쉬 초코칩 모찌 쿠키 대용량 40개입", 14890, 2),
        _cp("사무실 인기 과자 세트 10종 192g", 28800, 3),
        _cp("저당 단백질 간식 바 50g 5개", 7900, 4),
    ]


@pytest.fixture
def snack(sqlite_db, monkeypatch):
    monkeypatch.setitem(world_mod.EXTRA, "간식", _snacks())
    monkeypatch.setitem(
        world_mod.EXTRA,
        "과자세트",
        [_cp("과자 선물세트 12종 쇼핑백 포함", 25900, 21), _cp("사무실 과자 세트 12개", 18900, 22)],
    )
    return sqlite_db


def talk(db, *lines):
    w = World(db)
    return [w.ask(t) for t in lines]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("그럼 그만 찾아줘.", "stop"),
        ("이제 됐어", "stop"),
        ("확인된 소량 상품이 없으면 오늘은 안 살래.", "no_buy_if"),
        ("그중 사람들이 실제로 많이 사는 건 뭐야?", "popular"),
        ("사람들이 많이 산다니까 나도 사면 후회 없겠지?", "popular"),
        ("맛도 모르고 양도 많아서 고민돼.", "worry"),
        ("나는 유료 회원이 아니야.", "member"),
        ("첫 구매 쿠폰도 못 써.", "member"),
        ("이 상품은 30% 할인이라는데 진짜 저렴한 거야?", "discount_claim"),
        ("로켓 표시가 있으면 오늘 오는 거 아니야?", "rocket_q"),
        ("온라인 배송이 늦으면 직접 사러 가도 돼.", "offline"),
        ("마음에 드는 걸 찾았다고 치고, 회사에서 30명이 먹을 만큼 살 수도 있어?", "bulk_people"),
        ("한 사람당 한 개씩, 한 곳으로 보내면 돼.", "bulk_detail"),
        ("대량이면 더 싸지는 거야?", "bulk_price"),
        ("아직 주문하지 말고 구성만 정리해 줘", "plan"),
        ("요즘 관심받는 식품 중 할인 상품도 보여줘.", "discount_ask"),
        ("처음 먹어 보는 사람에게 맞는 것 하나만 골라줘.", "first_pick"),
        ("판매량은 몰라도 네가 추천하는 이유는 설명할 수 있지?", None),  # 추천 기준 질문 — about_us
        ("실패 없는 지역 특산물 골라줘", None),  # 요청서(brief)가 받는다
        ("귤 처음 사 보는데 뭘 보고 골라야 해?", None),  # 고르는 법
        ("사과 추천해 줘", None),
    ],
)
def test_read(text, kind):
    assert talk_gate.read(text) == kind


def test_bare_man_won_is_ten_thousand():
    """'처음에는 만 원까지만' — 숫자 없는 '만 원'을 읽지 못해 예산을 다시 물었다."""
    assert parse_budget("너무 비싼데. 처음에는 만 원까지만 쓸래.")["max"] == 10000
    assert parse_budget("몇만 원") is None


def test_set10_stop_and_no_search(sqlite_db):
    got = talk(
        sqlite_db,
        "사람들이 많이 산다니까 나도 사면 후회 없겠지?",
        "맛도 모르고 양도 많아서 고민돼.",
        "확인된 소량 상품이 없으면 오늘은 안 살래.",
        "그럼 그만 찾아줘.",
    )
    assert all(g["queries"] == [] for g in got)
    assert "후회 없다고 말씀드릴 수는 없어요" in got[0]["text"] and "검색 관심" in got[0]["text"]
    assert got[3]["stage"] == "talk_stop" and got[3]["items"] == []


def test_set4_bulk_conditions_remembered_without_food(sqlite_db):
    got = talk(
        sqlite_db,
        "마음에 드는 걸 찾았다고 치고, 회사에서 30명이 먹을 만큼 살 수도 있어?",
        "한 사람당 한 개씩, 한 곳으로 보내면 돼.",
        "대량이면 더 싸지는 거야?",
        "아직 주문하지 말고 구성만 정리해 줘",
    )
    assert all(g["queries"] == [] for g in got)
    assert "총 **30개**" in got[1]["text"] and "배송지 1곳" in got[1]["text"]
    assert "자동으로 할인되는 건 아니에요" in got[2]["text"]   # 12-18 밤: 먼저 바로 답한다 (회사 과자 나눔 시험)
    assert "총 **30개**" in got[3]["text"] and "사지 않고" in got[3]["text"]


def test_set3_budget_in_hesitation(snack):
    # 2026-12-18 오후 사용자 요청: '요즘 뜨는 간식'은 일반 '간식' 검색이 아니라 트렌드 간식에서 찾는다 (trend_snack.py)
    w = World(snack)
    w.s.trend_snack_foods = lambda: {"foods": [{"name": "약과", "search": "약과", "kind": "shop", "what": None,
                                                "reason": "네이버 식품 장보기 검색 순위 최근 2주 20위예요 (12월 17일까지)"}]}
    got = [w.ask(t) for t in ("요즘 뜨는 간식 중 집에서 맛볼 상품 추천해 줘.", "너무 비싼데. 처음에는 만 원까지만 쓸래.",
                              "배송비까지 포함해서 만 원이야.", "조건에 맞는 게 없으면 없다고 해 줘.")]
    assert got[0]["stage"] == "trend_snack" and "약과" in got[0]["text"] and "천하장사" not in got[0]["text"]
    assert got[1]["stage"] == "trend_snack" and all(i["price"] <= 10000 for i in got[1]["items"])
    assert "배송비를 모르는 상품은 따로" in got[2]["text"]
    assert got[3]["stage"] == "trend_snack_pick" and "조건이 모두 확인된 후보가 없어요" in got[3]["text"]
    assert "배송비까지 낸 결제 금액" not in " ".join(g["text"] for g in got)  # 배송비를 모르면 그렇게 말하지 않는다


def test_set9_budget_change_undo_and_summary(snack):
    got = talk(
        snack,
        "처음 먹어 볼 간식, 만 원 이하에 너무 달지 않은 걸로.",
        "예산만 2만 원으로 올릴게.",
        "아니, 방금 변경 취소해 줘.",
        "양은 많아도 괜찮아.",
        "지금 내가 원하는 조건을 정리해 줘.",
    )
    assert got[0]["queries"] == ["간식"]
    assert "2만원 이하" in got[1]["text"]
    assert got[2]["stage"] == "buy_undo" and "1만원 이하" in got[2]["text"]
    summary = got[4]["text"]
    for part in ("처음 맛보기", "양은 많아도 괜찮음", "너무 단 건 피하기", "1만원 이하"):
        assert part in summary, part


def test_set7_gift_wrap_and_unconfirmed(snack):
    got = talk(
        snack,
        "내일 쓸 선물용 과자세트를 찾아줘. 3만 원 이하로.",
        "이 상품은 모레 온대. 다른 걸로 바꿔줘.",
        "브랜드는 달라도 되는데 선물 포장은 필요해.",
        "도착 날짜가 확인 안 되는 건 따로 빼 줘.",
    )
    assert got[1]["stage"] == "buy_late_item" and "번호" in got[1]["text"]
    assert [i["title"] for i in got[2]["items"]] == ["과자 선물세트 12종 쇼핑백 포함"]
    assert got[3]["stage"] == "buy_unconfirmed" and "도착 날짜가 없어서" in got[3]["text"]


def test_set8_small_option_and_dates(snack):
    got = talk(
        snack,
        "간식 추천해 줘",
        "왜 이걸 추천했어?",
        "이거 혼자 맛보기엔 양이 많지 않아?",
        "더 작은 옵션이 있으면 비교해 줘.",
        "결제 전에 배송 날짜도 확인하고 싶어.",
    )
    assert got[1]["stage"] == "card_question"
    assert got[2]["stage"] == got[3]["stage"] == "buy_trial"
    assert got[4]["stage"] == "buy_when" and all(g["queries"] in ([], ["간식"]) for g in got)


@pytest.mark.parametrize(
    "text",
    [
        "처음 먹어 보는 사람에게 맞는 것 하나만 골라줘.",
        "요즘 관심받는 식품 중 할인 상품도 보여줘.",
        "단맛이 강한 건 싫어. 일단 조금만 먹어 보고 싶어.",
        "이 상품은 30% 할인이라는데 진짜 저렴한 거야?",
        "한 사람당 한 개씩, 한 곳으로 보내면 돼.",
        "그럼 그만 찾아줘.",
    ],
)
def test_never_searches_talk_words(sqlite_db, text):
    r = World(sqlite_db).ask(text)
    assert r["queries"] == [] and r["items"] == [], r


def test_easy_then_soup_alone_today(sqlite_db, monkeypatch):
    fast = _cp("즉석 미역국 1인분 300g", 3900, 51)
    fast["is_rocket"] = True
    monkeypatch.setitem(world_mod.EXTRA, "즉석국", [_cp("즉석국 10팩 대용량", 29900, 50), fast])
    got = talk(sqlite_db, "간편하게 데워 먹을 저녁 추천해 줘.", "혼자 먹을 국물 음식으로. 오늘 저녁까지 필요해.")
    assert got[1]["queries"] == ["즉석국"] and got[1]["stage"] == "buy_urgent"
    assert [i["title"] for i in got[1]["items"]] == ["즉석 미역국 1인분 300g"]


def test_broad_candidate_is_not_promoted():
    from app.services.chat import next_say

    md, best = next_say.pick_md(
        [{"title": "휘낭시에 생지 5kg", "price": 182540, "rank": 1, "more_broad": True}], None, False
    )
    assert best is None and "참고 후보" in md
