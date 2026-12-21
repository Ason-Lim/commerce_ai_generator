"""2026-12-20 시험 PDF '1번 새로운 발견' — 트렌드 간식 뒤 취향·예산·방침·이유·다른 느낌이 한 흐름으로 이어진다.

공통 검사(모든 차례): 식품 이름이 아닌 말로 검색하지 않는다 · '알아듣지 못했어요' 없음 · 같은 답 되풀이 없음.
"""

from __future__ import annotations

import pytest

from app.services.chat import search_gate, taste_pref
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import World, _cp
from tests.services.chat.test_trend_snack_2026_12_18 import FOODS, PRODUCTS


@pytest.fixture
def w(sqlite_db, monkeypatch):
    monkeypatch.setattr(world_mod, "EXTRA", {**world_mod.EXTRA, **PRODUCTS})
    world = World(sqlite_db)
    world.s.trend_snack_foods = lambda: FOODS
    return world


def _play(w, *says):
    out, prev = [], None
    for say in says:
        r = w.ask(say)
        where = f"'{say}' → {r['stage']} {r['queries']}: {r['text'][:200]}"
        assert not any(
            search_gate.after(q) or q in ("입맛", "팔리", "없다고 해", "다른 느낌으로도") for q in r["queries"]
        ), where
        assert r["stage"] != "follow_unclear", where
        assert r["text"] != prev, where
        prev = r["text"]
        out.append(r)
    return out


def test_pdf1_flow(w):
    got = _play(
        w,
        "요즘 뜨는 간식 뭐 있어?",
        "많이 팔리는 것보다 내 입맛에 맞는 게 좋아.",
        "달달하고 쫀득한 거. 너무 느끼한 건 싫어.",
        "배송비까지 만 원 안으로.",
        "조건 맞는 게 없으면 없다고 해",
        "왜 이걸 골랐어?",
        "다른 느낌으로도 보여줘.",
    )
    assert got[0]["stage"] == "trend_snack"
    # 인기보다 입맛 — 검색 없이 기준을 바꾸고 맛·식감을 하나만 묻는다
    assert got[1]["stage"] == "trend_snack_taste" and not got[1]["queries"] and "인기보다 입맛" in got[1]["text"]
    # 취향 — 같은 트렌드 간식 안에서, 상품명 표기로만 판정 (없다는 뜻 아님)
    assert (
        got[2]["stage"] == "trend_snack" and "달콤·쫀득" in got[2]["text"] and "없다는 뜻은 아니에요" in got[2]["text"]
    )
    assert "느끼한 것은 피하기" in got[2]["text"]
    # 예산 — 보던 흐름에서 총액으로 다시 거른다 (상품 이름·가격을 되묻지 않음)
    assert (
        got[3]["stage"] == "trend_snack"
        and "1만 원" in got[3]["text"]
        and "이름과 지금 표시된 가격" not in got[3]["text"]
    )
    assert all("슈톨렌" not in i["title"] for i in got[3]["items"])  # 배송비까지 넘는 것 제외
    # 없으면 없다고 — 맛이 확인된 후보가 없으니 고르지 않는다
    assert "없다고 말씀드릴게요" in got[4]["text"] and "조건이 모두 확인된 후보가 없어요" in got[4]["text"]
    assert not got[4]["items"]
    # 왜 골랐어 — 카드의 트렌드 근거를 읽고, 지금 조건과의 적합성을 나눠 말한다
    assert "카드에 적은 추천 이유가 없어요" not in got[5]["text"] and "검색 순위" in got[5]["text"]
    assert "트렌드 기준으로 보여 드린 상품이에요" in got[5]["text"]
    # 다른 느낌 — 조건은 그대로, 지어내지 않는다
    assert got[6]["stage"] == "trend_snack_other" and not got[6]["queries"] and "그대로" in got[6]["text"]


def test_reworded_flow(w):
    got = _play(
        w,
        "요즘 유행하는 간식 알려줘",
        "인기 말고 내 취향대로 골라줘",
        "바삭하고 고소한 거 좋아. 매운 건 빼고.",
        "조건에 맞는 게 없으면 억지로 고르지 마",
        "다른 종류로도 보여줘",
    )
    assert got[1]["stage"] == "trend_snack_taste"
    assert "바삭·고소" in got[2]["text"] and "매운 것은 피하기" in got[2]["text"]
    assert got[4]["stage"] == "trend_snack_other"


def test_flow_survives_one_unclear_turn(w):
    """끼어든 말 하나로 흐름이 끊기지 않는다 (예전: 바로 앞 차례가 트렌드 간식일 때만)."""
    w.ask("요즘 뜨는 간식 뭐 있어?")
    w.ask("음")
    r = w.ask("배송비까지 만 원 안으로.")
    assert r["stage"] == "trend_snack" and "1만 원" in r["text"]


def test_other_suggests_steady_snacks(w, monkeypatch):
    from app.services.chat import cat_talk

    part = {
        "tabs": [
            {
                "tag": "snack",
                "items": [
                    {"keyword": "약과", "rank": 4, "state": "steady"},
                    {"keyword": "버터쿠키", "rank": 6, "state": "steady"},
                    {"keyword": "육포", "rank": 8, "state": "steady"},
                ],
            }
        ]
    }
    monkeypatch.setattr(cat_talk, "_part", lambda: part)
    w.ask("요즘 뜨는 간식 뭐 있어?")
    w.ask("달달하고 쫀득한 거. 너무 느끼한 건 싫어.")
    r = w.ask("다른 느낌으로도 보여줘.")
    assert "**약과**" in r["text"] and "버터쿠키" not in r["text"] and "육포" not in r["text"]
    assert not r["queries"]


# ── 취향 읽기 (taste_pref) ─────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("많이 팔리는 것보다 내 입맛에 맞는 게 좋아.", {"taste_first": True}),
        ("달달하고 쫀득한 거. 너무 느끼한 건 싫어.", {"want": ["sweet", "chewy"], "avoid": ["greasy"]}),
        ("조건 맞는 게 없으면 없다고 해", {"strict": True}),
        ("다른 느낌으로도 보여줘.", {"other": True}),
        ("너무 단 건 싫어", {"avoid": ["too_sweet"]}),
        ("매운 건 빼고 바삭한 거", {"want": ["crispy"], "avoid": ["spicy"]}),
        # 2026-12-21 사용자 시험 2-3·기본 9: 크림 조금 허용은 느끼함 기피를 푸는 말이 아니다 (snack_talk 의 allow 로)
        ("크림은 조금 들어가도 돼", None),
        ("느끼한 거 조금은 괜찮아", {"relax": ["greasy"]}),
        ("배송비까지 만 원 안으로.", None),
    ],
)
def test_taste_read(text, want):
    assert taste_pref.read(text) == want


def test_verdict_by_title_only():
    c = taste_pref.merge({}, {"want": ["sweet", "chewy"], "avoid": ["greasy"]})
    assert taste_pref.verdict("찹쌀 꿀떡 500g", c)[0] == "ok"
    assert taste_pref.verdict("슈톨렌 미니 200g", c)[0] == "unknown"  # 이름으로 짐작하지 않는다
    assert taste_pref.verdict("버터 쿠키 쫀득", c)[0] == "avoid"
    relaxed = taste_pref.merge(c, {"relax": ["greasy"]})
    assert "avoid" not in relaxed and taste_pref.verdict("버터 쿠키 쫀득", relaxed)[0] != "avoid"


# ── 부드러운 검색 관문 (search_gate.unsure) ─────────────────────────────────────────
def test_unsure_only_in_flow_without_find_word_or_food():
    assert search_gate.unsure("입맛", "내 입맛에 맞는 게 좋아", True)
    assert not search_gate.unsure("입맛", "내 입맛에 맞는 게 좋아", False)  # 흐름이 없으면 예전대로
    assert not search_gate.unsure("약과", "약과 추천해줘", True)  # 찾는 말
    assert not search_gate.unsure("슈톨렌", "슈톨렌은?", True)  # 아는 식품
    assert not search_gate.unsure("꿀맛", "꿀맛", True, ["꿀맛 젤리 100g"])  # 사전에 없어도 맞는 상품이 나오면


def test_gate_asks_once_then_searches_on_button(sqlite_db, monkeypatch):
    monkeypatch.setattr(
        world_mod,
        "EXTRA",
        {
            **world_mod.EXTRA,
            "떡볶이": [_cp("형부떡볶이 기본맛", 9900, 9911)],
            "입맛": [],
            "사과": [_cp("부사 사과 3kg", 19900, 9912)],
        },
    )
    w = World(sqlite_db)
    w.ask("떡볶이 추천해줘")
    r = w.ask("입맛 돋우는")
    assert r["stage"] == "confirm_search" and not r["items"] and "떡볶이** 후보는 그대로" in r["text"]
    assert w.ask("사과")["items"]  # 맞는 상품이 있으면 그대로 보여 준다
