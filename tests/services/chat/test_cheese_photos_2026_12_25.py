"""나라별 치즈 · 만드는 과정 · 까닭을 묻는 말과 치즈 사진 (2026-12-25 사용자 '자료를 분석해서 고객이 질문하면 대답 · 치즈 사진도 종류별로')."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.services.chat import cheese_talk as ct
from tests.services.chat.carbonara_world import service

FOOD = Path(__file__).parents[3] / "frontend/src/assets/food"


def talk(db, *says):
    s, shop = service(db)
    sid, out = None, []
    for say in says:
        r = s.handle(sid, message=say)
        sid = r["session_id"]
        out.append(r)
    return out, shop


def pics(r) -> list[str]:
    return [i["name"] for b in r["blocks"] if b["type"] == "food_photos" for i in b["data"]["items"]]


def shown(say: str) -> list[str]:
    return [i["photo"] for i in ct.photos(ct.read(say))]


# ── 사진 자료 ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_photo_has_a_file_a_credit_and_a_cheese():
    credits = (FOOD / "CREDITS.md").read_text(encoding="utf-8")
    table = ct.photo_table()
    for key, v in table.items():
        assert key.removesuffix(" (오래 숙성)") in ct.facts()["cheeses"], key
        assert (FOOD / "cheese" / f"{v['photo']}.jpg").is_file(), key
        assert f"cheese/{v['photo']}.jpg" in credits and v["by"] and v["file"], key
        assert v["license"] == "Public domain" or v["license"] in ct._LICENSE_URL, key
    assert {p.stem for p in (FOOD / "cheese").glob("*.jpg")} == {v["photo"] for v in table.values()}


def test_a_cheese_without_its_own_photo_stays_empty():
    assert "자연치즈" not in ct.photo_table()
    assert shown("자연치즈가 뭐야?") == []


@pytest.mark.parametrize(
    "say,photos",
    [
        ("콩테 뭐야?", ["comte"]),
        ("콩테랑 그뤼에르 차이", ["comte", "gruyere"]),
        ("고다 숙성하면 뭐가 달라?", ["gouda", "gouda-aged"]),
        ("에멘탈 구멍은 왜 생겨?", ["emmental"]),
        ("모차렐라랑 물소 모차렐라 차이", ["mozzarella"]),
        ("치즈 어떻게 보관해?", []),
        ("치즈에 곰팡이 폈는데 먹어도 돼?", []),
        ("유당 적은 치즈 있어?", []),
    ],
)
def test_photos_follow_the_answer(say, photos):
    assert shown(say) == photos


def test_no_photo_when_the_food_is_left_out():
    assert ct.photos({**ct.read("콩테 뭐야?"), "out": "우유"}) == []


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,kind",
    [
        ("콩테는 어떻게 만들어?", "make"), ("파르미지아노 레지아노 제조 과정 알려줘", "make"), ("고다 만드는 법", "make"),
        ("치즈는 어떻게 만들어져?", "make"), ("에멘탈 구멍은 왜 생겨?", "hole"), ("모차렐라는 왜 늘어나?", "stretch"),
        ("치즈는 왜 냄새가 나?", "stink"), ("레넷이 뭐야?", "rennet"), ("AOP랑 DOP 차이가 뭐야?", "label"),
        ("생유 치즈가 뭐야?", "raw"), ("프랑스 치즈 뭐 있어?", "country"), ("스위스 치즈 종류", "country"),
        ("이탈리아 대표 치즈 알려줘", "country"), ("고다랑 에담 차이", "compare"), ("냄새 강한 치즈는 뭐야?", "want"),
        ("뮌스터 뭐야?", "what"),
    ],
)  # fmt: skip
def test_reads_the_new_questions(say, kind):
    got = ct.read(say)
    assert got and got["kind"] == kind
    text, chips = ct.answer(got)
    assert text and ".." not in text and "None" not in text
    for chip in chips:
        assert re.search(r"찾아줘$", chip) or ct.read(chip, ct.memo(got, None)), chip


@pytest.mark.parametrize(
    "say",
    [
        "리코타 치즈 만드는 법", "크림치즈 만드는 법", "리코타 치즈 샐러드 어떻게 만들어?", "고다 치즈 샌드위치 어떻게 만들어", "집에서 치즈 만드는 법",
        "치즈케이크 어떻게 만들어?", "치즈 떡볶이 만드는 법", "프랑스 치즈 추천해줘", "콩테 치즈 찾아줘", "버팔로 윙 추천", "버팔로 윙이 뭐야?",
        "뮌스터 여행 뭐가 좋아?", "몬터레이 어때?", "임신 중인데 생유 치즈 먹어도 돼?", "생우유가 뭐야?", "왜 냄새가 나?", "레넷 찾아줘",
    ],
)  # fmt: skip
def test_leaves_recipes_shopping_and_health_alone(say):
    assert ct.read(say) is None


def test_countries_list_only_their_own():
    for land in set(ct._COUNTRY.values()):
        got = {"kind": "country", "names": [], "land": land}
        rows = [n for n, v in ct.facts()["cheeses"].items() if v.get("from") == land]
        assert rows, land
        assert all(n in ct.answer(got)[0] for n in rows), land


def test_sources_are_links():
    f = ct.facts()
    assert all(u.startswith("https://") for u in f["sources"].values())


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_photos_come_above_the_answer_without_searching(sqlite_db):
    out, shop = talk(sqlite_db, "프랑스 치즈 뭐 있어?", "콩테 뭐야?", "어떻게 만들어져?")
    assert len(pics(out[0])) == 6 and pics(out[1]) == ["콩테"] == pics(out[2])
    assert [b["type"] for b in out[1]["blocks"]][:2] == ["food_photos", "text"]
    item = out[1]["blocks"][0]["data"]["items"][0]
    assert item["url"].startswith("https://commons.wikimedia.org/wiki/File:") and item["license_url"].endswith("/by-sa/3.0/")
    assert shop.calls == []
