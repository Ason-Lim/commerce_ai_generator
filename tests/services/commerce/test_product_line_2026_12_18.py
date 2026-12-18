"""2026-12-18 사용자 PDF('비요뜨 초코링'): 다른 회사 초코링 시리얼·요거트 세트·그래놀라·비요뜨 토핑 단독이 한 목록에서
100g당 가격으로 견줘졌다 — 본품끼리만 견주고 나머지는 관계 안내와 함께 따로 둔다 (실제 화면의 상품명으로)."""

from __future__ import annotations

import pytest

from app.services.commerce import product_line as pl

# PDF 화면의 상품명 (12-18 20:35)
LOOPS = "독일산 초코리치 리얼 초코룹스 밀크초코 600g, 600g, 1개"
LUKT_SET = "룩트 아이슬란딕 요거트 마일드 100g + 허니스틱 15g + 초코 클러스터 25g, 140g, 1세트"
LUKT_GRANOLA = "룩트 초코 클러스터 그래놀라, 25g, 2개"
TOPPING = "서울우유 비요뜨 초코링 토핑, 150g, 1개"
# 본품·다른 맛 (상품명 모양만 — 값은 시험용)
CUP = "서울우유 비요뜨 초코링 138g, 12개"
CUP4 = "서울우유 비요뜨 초코링 요거트 138g x 4개"
CRUNCH = "서울우유 비요뜨 크런치볼 138g, 8개"
MIX = "서울우유 비요뜨 초코링 4개 + 크런치볼 4개 세트"
LOW = "서울우유 비요뜨 초코링 당저감 130g, 8개"

LINE = pl.table()["비요뜨"]
ASK = "비요뜨 초코링 추천해 줘"


@pytest.mark.parametrize(
    "title,rel",
    [
        (CUP, "same"),
        (CUP4, "same"),
        (TOPPING, "form"),
        (LOW, "form"),
        (CRUNCH, "flavor"),
        (MIX, "flavor"),
        ("서울우유 비요뜨 138g 12개", "flavor"),  # 맛 표기 없음 — 초코링인지 확인 못 함
        (LOOPS, "other"),
        (LUKT_SET, "other"),
        (LUKT_GRANOLA, "other"),
    ],
)
def test_relation(title, rel):
    assert pl.relation(LINE, title, ASK)["rel"] == rel


def test_notes_say_what_it_is():
    assert "다른 회사의 초코링 시리얼" in pl.relation(LINE, LOOPS, ASK)["note"]
    assert "토핑만" in pl.relation(LINE, TOPPING, ASK)["note"]
    assert "크런치볼" in pl.relation(LINE, CRUNCH, ASK)["note"]
    assert "당" in pl.relation(LINE, LOW, ASK)["note"]


def test_flavor_longest_first():
    assert pl.flavors_in(LINE, "비요뜨 초코링크런치볼") == ["크런치볼", "초코링"]  # '링크'로 다시 세지 않는다
    assert pl.flavors_in(LINE, "비요뜨 링크 138g") == ["링크"]


def test_asking_topping_turns_cup_aside():
    ask = "비요뜨 초코링 토핑 추천해 줘"
    assert pl.relation(LINE, TOPPING, ask)["rel"] == "same"
    assert pl.relation(LINE, CUP, ask)["rel"] == "form"


def test_find():
    assert pl.find("비요뜨 초코링 추천해 줘")["name"] == "비요뜨"
    assert pl.find("불닭볶음면 추천")["name"] == "불닭"
    assert pl.find("비요뜨 같은 요거트 추천해 줘") is None  # 비슷한 것을 찾는 말
    assert pl.find("비요뜨 말고 다른 요거트") is None
    assert pl.find("그릭요거트 추천해 줘") is None


def _c(*titles):
    return [{"title": t, "key": str(n)} for n, t in enumerate(titles)]


def test_split_pdf_case():
    main, related, info = pl.split(LINE, _c(LOOPS, LUKT_SET, LUKT_GRANOLA, TOPPING, CUP, CRUNCH), ASK)
    assert [c["title"] for c in main] == [CUP]
    rels = {c["title"]: c["related_rel"] for c in related}
    assert rels == {TOPPING: "form", CRUNCH: "flavor", LOOPS: "other", LUKT_SET: "other", LUKT_GRANOLA: "other"}
    assert [c["related_rel"] for c in related] == ["form", "flavor", "other", "other", "other"]
    assert "서울우유" in info["note"] and "끼리만 견줬어요" in info["note"]
    assert "비요뜨 크런치볼 추천해 줘" in info["chips"] and "비요뜨 초코링 토핑만 추천해 줘" in info["chips"]


def test_split_without_cup_compares_line_products_only():
    """PDF 실제 결과처럼 본품 컵이 없으면 같은 비요뜨(토핑)를 견주고, 다른 회사 상품은 1등이 될 수 없다."""
    main, related, info = pl.split(LINE, _c(LOOPS, LUKT_SET, LUKT_GRANOLA, TOPPING), ASK)
    assert [c["title"] for c in main] == [TOPPING]
    assert info["promoted"] == "form" and "다른 형태 상품 1개를 견줬어요" in info["note"]
    assert {c["related_rel"] for c in related} == {"other"}


def test_split_no_line_product_keeps_cards():
    cards = _c(LOOPS, LUKT_SET)
    main, related, info = pl.split(LINE, cards, ASK)
    assert main == cards and related == [] and "비요뜨 상품이 없었어요" in info["note"]


def test_pasted_title_stays():
    main, _, _ = pl.split(LINE, _c(LOOPS, CUP), ASK, keep_keys={"0"})
    assert [c["title"] for c in main] == [LOOPS, CUP]


def test_josa():
    assert pl.group_title(LINE, "other") == "비요뜨가 아닌 비슷한 상품"
    assert pl.group_title(pl.table()["불닭"], "other") == "불닭이 아닌 비슷한 상품"
