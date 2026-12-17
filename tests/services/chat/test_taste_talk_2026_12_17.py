"""맛·값을 말하는 말투('존맛탱'·'혜자')와 '있어?'는 검색어가 아니다 (2026-12-17 사용자 PDF)."""

from __future__ import annotations

import pytest

from app.services.chat.service import _talk_only, shopping_terms


@pytest.mark.parametrize(
    "text, query",
    [
        ("존맛탱 간식 추천해 줘", "간식"),  # '존맛탱'으로 찾아 곰탕이 나왔다
        ("혜자 도시락 있어?", "도시락"),  # '혜자 도시락 있어'로 찾았다
        ("JMT 과자 추천", "과자"),
        ("혜자로운 과자 추천해 줘", "과자"),
        ("맛있는 간식 추천해 줘", "간식"),  # '맛있'으로 찾았다
        ("사과 있어?", "사과"),
        ("김혜자 도시락", "김혜자 도시락"),  # 상품 이름은 그대로
        ("두바이 쫀득쿠키", "두바이 쫀득쿠키"),
    ],
)
def test_query(text, query):
    assert shopping_terms(text)[0] == query


@pytest.mark.parametrize("text", ["존맛탱 추천해 줘", "존맛탱 뭐 있어?", "맛있는 거 추천해 줘", "혜자템 추천해 줘"])
def test_no_food_name_asks_back(sqlite_db, text):
    from tests.dialog_eval.world import World

    got = World(sqlite_db).ask(text)
    assert got["stage"] == "guess" and not got["items"] and not got["queries"]
    assert "든든히" in got["text"]


def test_food_name_is_not_talk():
    assert not _talk_only("도시락 있어") and not _talk_only("") and not _talk_only(None)


@pytest.mark.parametrize(
    "text, query, terms",
    [
        ("바삭한 과자 추천해 줘", "바삭한 과자", ["과자"]),  # '바삭한'으로 찾았다
        ("바삭한 과자", "바삭한 과자", ["과자"]),
        ("달콤하고 바삭한 과자 추천해 줘", "달콤 바삭한 과자", ["과자"]),
        ("매콤한 떡볶이 추천해 줘", "매콤한 떡볶이", ["떡볶"]),
        ("존맛탱인데 혜자인 간식 찾아줘", "간식", ["간식"]),
    ],
)
def test_taste_word_stays_but_food_decides(text, query, terms):
    assert shopping_terms(text) == (query, terms)


def _world(sqlite_db, monkeypatch, table):
    from tests.dialog_eval import world

    for k, v in table.items():
        monkeypatch.setitem(world.EXTRA, k, v)
    return world.World(sqlite_db)


def test_only_the_texture_word_does_not_count(sqlite_db, monkeypatch):
    """'바삭'만 겹치는 부침가루는 과자가 아니다 (실제 쿠팡 결과)."""
    from tests.dialog_eval.world import _cp

    w = _world(
        sqlite_db,
        monkeypatch,
        {"바삭한 과자": [_cp("더 바삭한 부침가루 1kg", 3900, 911), _cp("현미칩 과자 300g", 8820, 912)]},
    )
    got = w.ask("바삭한 과자 추천해 줘")
    assert [i["title"] for i in got["items"]] == ["현미칩 과자 300g"]
    assert "상품명만으로 확인하지 못해요" in got["text"]


def test_falls_back_to_food_name(sqlite_db, monkeypatch):
    from tests.dialog_eval.world import _cp

    w = _world(sqlite_db, monkeypatch, {"과자": [_cp("감자 과자 300g", 5900, 913)]})
    got = w.ask("바삭한 과자 추천해 줘")
    assert got["items"] and "다시 찾았어요" in got["text"] and "검색어에 넣어" not in got["text"]
