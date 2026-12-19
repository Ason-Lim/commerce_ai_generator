"""2026-12-19 트렌드 식품 × 쿠팡 식품 랭킹 — 답하는 순간에만 확인, 저장 없음, 없으면 말하지 않는다 (coupang_link)."""

from __future__ import annotations

from pathlib import Path

from app.services.chat import cat_talk, trend_snack
from app.services.trends import coupang_best, coupang_link

SNAP = {
    "fetched_at": "2026-12-19T23:40+09:00",
    "items": [
        {"rank": 3, "product_id": "111", "title": "형부떡볶이 기본맛 2팩"},
        {"rank": 7, "product_id": "222", "title": "곰곰 특란 30구"},
        {"rank": 12, "product_id": "333", "title": "형부 떡볶이 매운맛"},
    ],
}


def test_lookup_best_rank_ignores_spaces_and_short_names():
    assert coupang_link.lookup(["형부 떡볶이"], SNAP) == {"rank": 3, "at": SNAP["fetched_at"]}
    assert coupang_link.lookup(["슈톨렌"], SNAP) is None
    assert coupang_link.lookup(["란"], SNAP) is None  # 한 글자는 대조하지 않는다
    assert coupang_link.lookup(["형부떡볶이"], None) is None


def test_wording_says_when_checked_and_nothing_when_absent():
    assert (
        coupang_link.short(["형부떡볶이"], SNAP)
        == "쿠팡 식품 랭킹 100위 안 상품 이름에도 있음 (가장 높은 3위 · 23:40 확인)"
    )
    assert coupang_link.sentence(["슈톨렌"], SNAP) is None


def test_live_off_in_tests_and_no_files(monkeypatch, tmp_path):
    assert coupang_link.snapshot() is None  # conftest: COUPANG_LINK_LIVE=0
    called = []
    monkeypatch.setattr(coupang_best, "current", lambda env=None: called.append(1) or SNAP)
    assert coupang_link.snapshot({"COUPANG_LINK_LIVE": "on"}) == SNAP and called
    src = Path(coupang_link.__file__).read_text(encoding="utf-8")
    assert "write_text" not in src and "open(" not in src  # 저장하지 않는다


def test_trend_lines_add_rank_only_when_found():
    md = trend_snack.food_lines(
        [
            {"name": "형부떡볶이", "search": "형부떡볶이", "reason": "검색량이 평소의 약 4.2배예요"},
            {"name": "슈톨렌", "search": "슈톨렌", "reason": "장보기 검색 순위 9위예요"},
        ],
        SNAP,
    )
    first, second = md.split("\n")[:2]
    assert "가장 높은 3위 · 23:40 확인" in first and "쿠팡" not in second
    assert coupang_link.NOTE in md
    assert "쿠팡" not in trend_snack.food_lines([{"name": "슈톨렌", "reason": "x"}])


def test_cat_talk_list_adds_rank(monkeypatch):
    monkeypatch.setattr(coupang_link, "snapshot", lambda env=None: SNAP)
    part = {
        "tabs": [
            {
                "tag": "snack",
                "items": [{"keyword": "형부떡볶이", "rank": 5, "change_7d": 3}, {"keyword": "슈톨렌", "rank": 9}],
            }
        ]
    }
    monkeypatch.setattr(cat_talk, "_part", lambda: part)
    got = cat_talk.read("요즘 간식 뭐가 뜨고 있어?")
    assert got is not None
    md, _chips = cat_talk.answer(got)
    line_a = next(x for x in md.split("\n") if "형부떡볶이" in x)
    line_b = next(x for x in md.split("\n") if "슈톨렌" in x)
    assert "가장 높은 3위" in line_a and "쿠팡" not in line_b and "판매량이 아니에요" in md
