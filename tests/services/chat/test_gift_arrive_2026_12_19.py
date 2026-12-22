"""2026-12-19 시험 PDF '도착일 확인된 게 없으면 그렇다고 알려줘' + GPT·그록 의견 — 선물 표기 ≠ 포장 확인,
번호로 짚은 상품의 도착일·빼기·남은 것 다시 견주기, 홈 카테고리 순위를 대화의 출발점으로."""

from __future__ import annotations

import pytest

from app.services.chat import arrive_talk as at
from app.services.chat import cat_talk, gift_talk, talk_gate
from app.services.trends import tags as tagmod
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

S = [
    _cp("10종 포카칩 꼬북칩 콘칩 과자세트", 13800, 2001),
    _cp("사무실 탕비실 과자 세트 몽쉘 카스타드, 1세트", 19900, 2002),
    _cp("사무실 인기 과자 세트 10종 192g", 28800, 2003),
    _cp("곽과자12종세트 빼빼로 홈런볼", 20800, 2004),
    _cp("과자 선물세트 프리미엄 쇼핑백 포함", 25900, 2005),
    _cp("롯데 과자 선물세트 대용량 2kg", 39000, 2006),
]


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, "과자": S})
    return World(sqlite_db)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("상품명에 선물세트라고 적힌 것과 포장이 확인된 건 다른 거야?", "label_vs_pack"),
        ("그러면 표기만 있는 것은 확인 필요로 남겨줘.", "mark_label"),
        ("선물세트라고 적힌 것만으로 확정하지 마.", "mark_label"),
        ("예쁘게 포장된 것만 보여줘.", "pack_only"),
        ("그냥 봉지에 든 것보다는 선물처럼 보이면 좋겠어.", "pack_only"),
        ("유기농 인증 확인돼?", None),
    ],
)
def test_gift_read(text, kind):
    assert gift_talk.read(text) == kind


@pytest.mark.parametrize(
    ("text", "kind", "idx"),
    [
        ("두 번째 상품은 판매처에서 모레 온다고 하네.", "told_item", [1]),
        ("두 번째 세트는 모레 도착이니까 제외해줘.", "told_item", [1]),
        ("그건 빼고, 브랜드가 달라도 내 조건은 유지해 줘.", "drop", []),
        ("두 번째랑 네 번째 상품은 빼줘.", "drop", [1, 3]),
        ("빼고 나서 남은 걸로 다시 비교해 줘.", "recompare", []),
        ("조건은 그대로 유지하고.", "keep_conds", []),
        ("도착일 확인된 게 없으면 그렇다고 알려줘.", "confirmed_only", []),
        ("도착일이 확인된 게 없으면 그냥 없다고 해.", "confirmed_only", []),
        ("확인된 게 없으면 그렇다고 바로 말해줘. 억지로 추천하지 말고.", "confirmed_only", []),
    ],
)
def test_arrive_read(text, kind, idx):
    assert at.read(text) == kind and at.ordinals(text) == idx


def test_too_late_and_deadline():
    assert at.too_late("모레", "내일") and not at.too_late("내일", "내일 아침") and not at.too_late(None, "내일")
    assert talk_gate.remember("내일 줄 과자 선물을 찾고 있어. 삼만 원 이하로.", {})["deadline"] == "내일"
    assert talk_gate.remember("내일 아침까지 받을 수 있는 과자 선물 세트 있어?", {})["deadline"] == "내일 아침"


def test_pdf_flow(w):
    r = w.ask("과자 선물 내일 줄 거야. 삼만 원 이하로.")
    assert r["queries"] == ["과자"]
    r = w.ask("상품명에 선물세트라고 적힌 것과 포장이 확인된 건 다른 거야?")
    assert (
        r["text"].startswith("**네, 달라요.**")
        and "인증" not in r["text"]
        and "포장을 직접 확인한 상품은 없어요" in r["text"]
    )
    r = w.ask("그러면 표기만 있는 것은 확인 필요로 남겨줘.")
    assert "'포장 확인 필요'" in r["text"] and "후기" not in r["text"]
    first = r["items"]
    r = w.ask("두 번째 상품은 판매처에서 모레 온다고 하네.")
    assert r["stage"] == "arrive_told_item" and "모레" in r["text"] and "이번 후보에서 뺄게요" in r["text"]
    assert len(r["items"]) == len(first) - 1
    r = w.ask("그건 빼고, 브랜드가 달라도 내 조건은 유지해 줘.")
    assert "조건은 그대로" in r["text"] and "예산 3만원 이하" in r["text"] and "내일까지 필요" in r["text"]
    r = w.ask("도착일 확인된 게 없으면 그렇다고 알려줘.")
    assert r["stage"] == "arrive_confirmed_only" and not r["items"]
    assert (
        "도착일을 확인한 상품은 없어요" in r["text"]
        and "모레" in r["text"]
        and "내일 도착을 보장할 수 없어요" in r["text"]
    )


def test_drop_and_recompare_keep_marks(w):
    w.ask("과자 선물 추천해줘. 2만 원대.")
    r = w.ask("두 번째랑 네 번째 상품은 빼줘.")
    assert "② · ④는 **뺄게요.**" in r["text"]
    r = w.ask("빼고 나서 남은 걸로 다시 비교해 줘.")
    assert r["stage"] == "arrive_recompare" and "②" not in r["text"] and "④" not in r["text"] and "③" in r["text"]
    r = w.ask("도착일이 확인된 게 없으면 그냥 없다고 해.")
    assert "도착일이 확인된 상품은 없어요" in r["text"] and not r["items"]


def test_gift_ask_puts_office_last(w):
    r = w.ask("과자 선물 추천해줘. 3만 원 이하로.")
    titles = [i["title"] for i in r["items"]]
    office = [n for n, t in enumerate(titles) if "탕비실" in t or "사무실" in t]
    assert office and min(office) > titles.index("과자 선물세트 프리미엄 쇼핑백 포함")


def test_tteokguk_is_not_snack():
    tags = {t.tag for t in tagmod.load() if t.matches("떡국떡")}
    assert "snack" not in tags and "cook" in tags
    assert "snack" in {t.tag for t in tagmod.load() if t.matches("꿀떡")}


PART = {
    "rank_date": "2026-12-18",
    "tabs": [
        {
            "tag": "snack",
            "items": [
                {"keyword": "아몬드", "rank": 12, "change_7d": 5, "change_kind": "compared", "state": "other"},
                {"keyword": "포춘쿠키", "rank": 40, "change_7d": 35, "change_kind": "compared", "state": "other"},
            ],
            "highlight": {"keyword": "포춘쿠키", "rank": 40, "change_7d": 35, "change_kind": "compared"},
        },
        {
            "tag": "gift",
            "items": [
                {"keyword": "곶감", "rank": 8, "change_7d": None, "change_kind": "no_compare", "state": "steady"}
            ],
        },
    ],
}


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("요즘 간식 뭐가 뜨고 있어?", "list"),
        ("선물 카테고리에서 요즘 볼 만한 게 있어?", "list"),
        ("떡국떡이 간식이야?", "is_cat"),
        ("포춘쿠키는 왜 올라왔어?", "why_up"),
        ("과자 추천해 줘", None),
    ],
)
def test_cat_read(text, kind):
    got = cat_talk.read(text)
    assert (got or {}).get("kind") == kind


def test_cat_answers(monkeypatch):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    md, chips = cat_talk.answer(cat_talk.read("요즘 간식 뭐가 뜨고 있어?"))
    assert "아몬드" in md and "12위" in md and "판매량 순위와는 달라요" in md and "직접 드실" in md
    assert chips[0] == "아몬드 추천해 줘"
    md, _ = cat_talk.answer(cat_talk.read("선물 카테고리에서 요즘 볼 만한 게 있어?"))
    assert "곶감" in md and "늘 상위권" in md and "누구에게" in md
    md, _ = cat_talk.answer(cat_talk.read("포춘쿠키는 왜 올라왔어?"))
    assert "**포춘쿠키**는" in md and "35계단 오름" in md and "왜 순위가 올랐는지" in md and "짐작해서 말하지 않을게요" in md
    md, _ = cat_talk.answer(cat_talk.read("떡국떡이 간식이야?"))
    assert "식재료" in md and "**떡국떡**은" in md


def test_cat_turn(w, monkeypatch):
    monkeypatch.setattr(cat_talk, "_part", lambda: PART)
    r = w.ask("요즘 간식 뭐가 뜨고 있어?")
    assert r["stage"] == "cat_list" and not r["queries"]
