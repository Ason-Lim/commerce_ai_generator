"""빵 발효에 대해 묻는 말 (2026-12-26 사용자가 준 효모·온도·냉장 발효·유산균·배양 자료를 대화에)."""

from __future__ import annotations

import re

import pytest

from app.services import food_report
from app.services.chat import ferment_talk as ft
from scripts import import_food_report as imp
from tests.services.chat.test_mushroom_talk_2026_12_26 import chips, md, talk

FACTS = food_report.load_file("fermentation")


def kind(got) -> str | None:
    return got and (got.get("topic") or got["kind"])


# ── 자료 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_facts_are_whole_and_sourced():
    known = set(FACTS["sources"])
    for name, v in FACTS["items"].items():
        assert v["src"] and set(v["src"]) <= known, name
        assert ft.names_in(name) == [name], name
    for name, v in FACTS["topics"].items():
        assert v["src"] and set(v["src"]) <= known, name
        assert v["md"] and "__" not in v["md"] and set(v["about"]) <= {"dough", "yeast", "starter", "fruit"}, name
        re.compile(v["say"])
    for p in FACTS["pairs"]:
        assert set(p["of"]) <= set(FACTS["items"])
    used = {s for v in [*FACTS["items"].values(), *FACTS["topics"].values()] for s in v["src"]}
    assert used == known


def test_every_chip_is_understood():
    for v in FACTS["topics"].values():
        for c in v["chips"]:
            assert ft.read(c), c
    for n in FACTS["items"]:
        for c in ft.answer({"kind": "what", "names": [n]})[1]:
            assert ft.read(c) or c.endswith("찾아줘"), c


def test_no_health_claims_or_prices():
    assert not re.search(r"면역|장\s*건강|소화가|혈당|다이어트|효능|\d원", str(FACTS["topics"]) + str(FACTS["items"]))


def test_rows_go_to_the_shared_table_and_come_back():
    rows = food_report.rows_of("fermentation")
    imp.plan(rows, {})  # 이름이 겹치면 여기서 막힌다
    back = food_report.assemble(rows)
    assert back["topics"] == FACTS["topics"] and list(back["topics"]) == list(
        FACTS["topics"]
    )  # 먼저 적힌 물음이 먼저다
    titles = [r["payload"]["title"] for r in rows if r["kind"] == "report"]
    assert titles == ["빵 발효 전문가 리포트", "효모 배양과 발효종 리포트"]


def test_checked_numbers_stay():
    """받은 글과 자료가 달랐던 곳 — 자료 쪽으로 적었다."""
    t = {k: v["md"] for k, v in FACTS["topics"].items()}
    assert "조금 더 따뜻하게" in t["proof_temp"] and "32~38℃" in t["proof_temp"]
    assert "반죽하며 오르는 온도" in t["water_calc"] and 26 * 3 - 22 - 21 - 12 == 23 and "23℃ 물" in t["water_calc"]
    assert "55~60℃" in t["yeast_heat"] and "더 시어질 수 있어요" in t["temp_flavor"]
    assert "12시간마다" in t["starter_make"] and "일주일에 한 번" in t["starter_keep"]
    assert "전부 버리세요" in t["starter_bad"] and "전부 버리세요" in t["fruit_make"]


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,want",
    [
        ("빵 발효 온도 몇 도가 좋아?", "proof_temp"),
        ("2차 발효는 몇 도에서 해?", "proof_temp"),
        ("식빵 1차 발효 얼마나 해?", "proof_done"),
        ("반죽이 안 부풀어요", "not_rising"),
        ("겨울에 빵 반죽 어디에 둬?", "place"),
        ("빵 반죽 냉장고에 하룻밤 둬도 돼?", "cold"),
        ("사워도우 냉장 발효 며칠까지 돼?", "cold"),
        ("이스트 몇 도에서 죽어?", "yeast_heat"),
        ("이스트 산 지 오래됐는데 써도 돼?", "yeast_test"),
        ("생이스트 대신 드라이이스트 써도 돼?", "yeast_amount"),
        ("생이스트랑 드라이이스트 차이", "compare"),
        ("이스트가 뭐야?", "yeast_types"),
        ("르방이 뭐야?", "what"),
        ("천연발효종 만드는 법", "starter_make"),
        ("스타터에 분홍색 줄이 생겼어", "starter_bad"),
        ("건포도 액종에 곰팡이가 생겼어요", "starter_bad"),
        ("스타터 거품이 사라졌어요", "starter_quiet"),
        ("스타터 맛봐도 돼?", "raw"),
        ("건포도 발효종 만드는 법", "fruit_make"),
        ("사워도우 신맛 줄이는 법", "sour"),
        ("젖산이랑 초산 차이", "acid"),
    ],
)
def test_reads(say, want):
    assert kind(ft.read(say)) == want


@pytest.mark.parametrize(
    "say",
    [
        "이스트 추천해줘",
        "빵 추천해줘",
        "사워도우 찾아줘",
        "식빵 레시피 알려줘",
        "이스트 없는 빵 뭐 있어?",
        "김치 발효 온도 몇 도?",
        "막걸리 효모 온도",
        "요거트 스타터 만드는 법",
        "유산균 종류 알려줘",
        "맥주효모 효능",
        "토마토 페이스트 대신 뭐 써?",
        "부침개 반죽 비율 알려줘",
        "쿠키 반죽 냉장고에 며칠 둬도 돼?",
        "빵에 곰팡이 폈어",
        "빵 냉장고에 며칠 둬도 돼?",
        "인스턴트 뭐 먹을까",
        "액티브한 음식 뭐 있어",
        "스타터로 먹을 샐러드 뭐가 좋아?",
        "사워도우 샌드위치에 뭐 넣어?",
        "글루텐 없는 빵 발효",
        "임산부가 사워도우 발효 빵 먹어도 돼?",
        "",
    ],
)
def test_leaves_alone(say):
    assert ft.read(say) is None


def test_follow_up_only_in_known_words():
    before = ft.memo(ft.read("사워도우 스타터 만드는 법"))
    assert kind(ft.read("냉장고에 넣어도 돼?", before)) == "starter_keep"
    assert kind(ft.read("언제 써도 돼?", before)) == "starter_ready"
    assert ft.read("고기는 며칠 둬도 돼?", before) is None
    assert ft.read("귤 보관법", before) is None
    assert ft.read("냉장고에 넣어도 돼?") is None


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_talk_answers_without_shopping(sqlite_db):
    out, shop = talk(
        sqlite_db, "사워도우 스타터 만드는 법 알려줘", "냉장고에 넣어도 돼?", "스타터에 곰팡이가 폈는데 먹어도 돼?"
    )
    assert [r["stage"] for r in out] == ["fermentation"] * 3
    assert "12시간마다" in md(out[0]) and "일주일에 한 번" in md(out[1]) and "전부 버리세요" in md(out[2])
    assert chips(out[0]) and not shop.calls


def test_first_reader_does_not_take_it(sqlite_db):
    def reader(_text):
        raise AssertionError("첫 문장 읽기를 부르지 않는다")

    (r,), _ = talk(sqlite_db, "빵 발효 온도 몇 도가 좋아?", first_reader=reader)
    assert r["stage"] == "fermentation"


def test_excluded_food_is_not_offered():
    got = ft.read("생이스트가 뭐야?")
    assert "생이스트 찾아줘" in ft.answer(got)[1]
    assert not [c for c in ft.answer(got, ["이스트"])[1] if c.endswith("찾아줘")]


def test_moldy_bread_still_goes_the_old_way(sqlite_db):
    (r,), _ = talk(sqlite_db, "빵에 곰팡이가 폈는데 먹어도 돼?")
    assert r["stage"] != "fermentation"
