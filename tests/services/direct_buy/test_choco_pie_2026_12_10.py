"""2026-12-10 사용자: '초코파이'가 검색어에 있으면 해외 직구(Shopify) 목록에 — 바깥 호출 없음."""

from __future__ import annotations

from app.services.direct_buy import items, rules


def test_choco_pie_keyword_matches_item():
    for label in ("초코파이", "딸기 초코파이", "롯데 생초코파이", "오리온 초코 파이", "쵸코파이"):
        it = items.match(label, label)
        assert it is not None and it.key == "choco_pie", label
        assert it.status == "ok"


def test_choco_pie_query_and_strawberry_modifier():
    it = items.by_key("choco_pie")
    assert items.query_for(it, "초코파이") == "lotte choco pie"          # '초코'가 chocolate 로 덧붙지 않음
    assert items.query_for(it, "딸기 초코파이") == "strawberry lotte choco pie"


def test_choco_pie_title_filter():
    it = items.by_key("choco_pie")
    ok = ["Lotte Choco Pie x 4", "LOTTE Chocolate Pie Party Pack", "ロッテ チョコパイ 6個×5箱入【日本出荷】",
          "Orion Choco Pie 12 pack", "LOTTE White Choco-Pie Cake-Style Berry-Cream 6-Piece 5-Box-Pack"]
    bad = ["Lotte Pie no Mi - Chocolate Pie", "Lotte Pai No Mi Bite Sized Chocolate Pie Snack 124g",
           "Chocolate Cream Pie", "Royce Nama Chocolate Ghana Bitter"]
    for t in ok:
        assert items.relevant(it, t) and rules.keep(t, item_status="ok", allow=it.allow), t
    for t in bad:
        assert not (items.relevant(it, t) and rules.keep(t, item_status="ok", allow=it.allow)), t


def test_cream_still_dropped_elsewhere():
    assert not rules.keep("Hand cream with olive oil", item_status="ok")
