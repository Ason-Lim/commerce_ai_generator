"""버섯에 대해 묻는 말 (2026-12-26 사용자 요청 '버섯 전문가 리포트를 DB 에 저장하고 대화에 사용할 수 있게')."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.services import food_report
from app.services.chat import food_knowledge
from app.services.chat import mushroom_talk as mt
from tests.services.chat.carbonara_world import service

ROOT = Path(__file__).resolve().parents[3]
FOOD = ROOT / "frontend/src/assets/food"


def talk(db, *says, **kw):
    s, shop = service(db, **kw)
    sid, out = None, []
    for say in says:
        r = s.handle(sid, message=say)
        sid = r["session_id"]
        out.append(r)
    return out, shop


def md(r) -> str:
    return "\n".join(str(b["data"].get("md") or "") for b in r["blocks"])


def chips(r) -> list[str]:
    return [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]


def pics(r) -> list[dict]:
    return [i for b in r["blocks"] if b["type"] == "food_photos" for i in b["data"]["items"]]


# ── 자료 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_facts_are_whole_and_sourced():
    f = mt.facts()
    known = set(f["items"])
    assert "참송이버섯" in known
    for name, v in f["items"].items():
        assert v["src"] and set(v["src"]) <= set(f["sources"]), name
        assert mt.names_in(name) == [name], name
        assert v["dishes"] and v["pair"] and v["prep"], name
        assert {s[0] for s in v.get("swap") or []} <= known, name
        assert set(v.get("cook") or {}) <= set(f["ways"]), name
    for p in f["pairs"]:
        assert set(p["of"]) <= known
    for d in [*f["dishes"], *f["wants"]]:
        assert d["picks"] and {p[0] for p in d["picks"]} <= known, d["name"]
    for t in f["topics"].values():
        assert set(t.get("photos") or []) <= known | set(f["photos"])
    for s in f["scenes"]:  # AI 그림은 버섯 종류를 알아보는 사진이 아니다
        assert set(s["of"]) <= known and not mt.names_in(s["name"])
        assert (FOOD / f"{s['photo']}.jpg").stat().st_size < 150_000


def test_every_chip_is_understood():
    """답 아래 버튼을 누르면 다시 이 길이나 상품·레시피로 간다 — 되묻는 버튼을 두지 않는다."""
    f = mt.facts()
    gots = [{"kind": "topic", "names": [], "topic": k} for k in f["topics"]]
    gots += [{"kind": k, "names": [n]} for n in f["items"] for k in ("what", "use", "prep", "sub")]
    gots += [{"kind": "cook", "names": [], "way": w} for w in f["ways"]]
    for g in gots:
        for chip in mt.answer(g)[1]:
            assert mt.read(chip) or chip.endswith(("찾아줘", "레시피 알려줘")), (g, chip)


def test_no_health_claims_or_prices():
    text = str(food_report.load_file("mushroom")["items"]) + str(mt.facts()["topics"])
    assert not re.search(r"면역|항암|혈압|콜레스테롤|다이어트|효능|칼로리|\d원", text)


def test_photos_have_files_and_credits():
    credits = (FOOD / "CREDITS.md").read_text(encoding="utf-8")
    photos = mt.facts()["photos"]
    assert len(photos) >= 10
    for name, v in photos.items():
        assert mt.names_in(name)[0] in mt.facts()["items"]
        assert (FOOD / f"{v['photo']}.jpg").stat().st_size < 150_000, name
        assert f"| {v['photo']}.jpg | {v['url']} | {v['by']} | {v['license']} |" in credits, name
        assert v["license"] in ("CC0", "Public domain") or v["license_url"].startswith(
            "https://creativecommons.org/"
        ), name


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,kind,names",
    [
        ("참송이버섯이 뭐야?", "what", ["참송이버섯"]),
        ("참송이랑 송이버섯 차이가 뭐야?", "compare", ["참송이버섯", "송이버섯"]),
        ("새송이랑 참송이 같은 거야?", "compare", ["새송이버섯", "참송이버섯"]),
        ("참송이버섯 구워 먹는 법", "cook", ["참송이버섯"]),
        ("노루궁뎅이버섯 어떻게 먹어", "use", ["노루궁뎅이버섯"]),
        ("표고 대신 쓸 수 있는 버섯", "sub", ["표고버섯"]),
        ("말린 표고 불리는 법", "topic", ["말린 표고버섯"]),
        ("버섯 볶으면 물이 나와요", "topic", []),
        ("버섯 씻어야 해?", "topic", []),
        ("된장찌개에 어울리는 버섯은?", "dish", []),
        ("잡채에 무슨 버섯 넣어?", "dish", []),
        ("버섯 종류 알려줘", "topic", []),
        ("버섯 종류 뭐 있어?", "topic", []),
        ("향이 안 나는 버섯 뭐 있어?", "want", []),
        ("참송이 향이 약해요 왜 그래?", "topic", ["참송이버섯"]),
        ("버섯 구웠는데 겉은 탔는데 속은 안 익었어", "topic", []),
        ("송이버섯 회로 먹어도 돼?", "topic", ["송이버섯"]),
        ("포르치니 대신 쓸 버섯", "sub", ["포르치니버섯"]),
        ("뒥셀이 뭐예요?", "topic", []),
        ("송로버섯이 뭐예요?", "what", ["트러플"]),
        ("송이버섯이랑 트러플 차이", "compare", ["송이버섯", "트러플"]),
        ("트러플 대신 뭐 써?", "sub", ["트러플"]),
        ("오믈렛에 무슨 버섯 넣어?", "dish", []),
    ],
)
def test_reads(say, kind, names):
    got = mt.read(say)
    assert got and (got["kind"], got["names"]) == (kind, names)


@pytest.mark.parametrize(
    "say",
    [
        "버섯 추천해줘",
        "참송이버섯 1kg 찾아줘",
        "버섯전골 밀키트 추천해줘",
        "버섯볶음 레시피",
        "산에서 딴 버섯 먹어도 돼?",
        "독버섯 구별하는 법",
        "싸리버섯 뭐야?",
        "버섯 효능 알려줘",
        "참송이버섯 칼로리 얼마야?",
        "베타글루칸 많은 버섯 뭐야?",
        "버섯이랑 회 생으로 먹어도 돼?",
        "임산부 버섯 먹어도 돼?",
        "버섯 먹고 배탈 났어요",
        "송이과자 뭐야?",
        "버섯머리 어때?",
        "집에 버섯이랑 두부 있는데 뭐 해 먹지?",
        "참송이버섯이랑 같이 먹을 고기 알려줘",
        "굴이랑 버섯 생으로 먹어도 돼?",
        "버섯 빼고 추천해줘",
        "꽃 한 송이 뭐야?",
        "포도 두 송이 어떻게 보관해?",
    ],
)
def test_leaves_the_rest_alone(say):
    assert mt.read(say) is None


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_chamsongi_talk_goes_on_without_a_search(sqlite_db):
    (what, keep, roast), shop = talk(sqlite_db, "참송이버섯이 뭐야?", "어떻게 보관해?", "굽는 법 알려줘")
    assert {r["stage"] for r in (what, keep, roast)} == {"mushroom"}
    assert "표고버섯" in md(what) and "익혀" in md(what)
    assert "냉장고" in md(keep)
    assert "참송이버섯 굽는 법" in md(roast)
    assert not shop.calls


def test_then_buys_what_we_talked_about(sqlite_db):
    (_a, found), shop = talk(sqlite_db, "참송이버섯이 뭐야?", "그걸로 찾아줘")
    assert found["stage"] != "mushroom" and any("참송이" in c for c in shop.calls)


def test_store_mushrooms_raw_get_the_report_and_foraged_ones_do_not(sqlite_db):
    (raw, wild, oyster), _ = talk(
        sqlite_db, "표고버섯 생으로 먹어도 돼?", "산에서 딴 버섯 먹어도 돼?", "생굴 먹어도 돼?"
    )
    assert raw["stage"] == "mushroom" and "익혀" in md(raw)
    assert wild["stage"] == oyster["stage"] == "domain_health"


def test_photo_is_the_mushroom_we_talk_about(sqlite_db):
    (r,), _ = talk(sqlite_db, "새송이랑 표고버섯 차이가 뭐야?")
    assert [p["name"] for p in pics(r)] == ["새송이버섯", "표고버섯"]


def test_excluded_mushroom_is_not_offered():
    got = mt.read("된장찌개에 어울리는 버섯은?")
    first = got["dish"]["picks"][0][0]
    assert first not in mt.answer(mt.left(got, [first]))[0]
    out = mt.left(mt.read("참송이버섯이 뭐야?"), ["버섯"])
    assert not [c for c in mt.answer(out)[1] if c.endswith("찾아줘")] and mt.photos(out) == []


def test_mixed_question_uses_the_report_instead_of_ai():
    def never(*_a, **_k):
        raise AssertionError("저장한 리포트가 있으면 AI 를 부르지 않는다")

    out = food_knowledge.answer("참송이버섯 구워 먹는 법이랑 어울리는 재료 알려줘", "참송이버섯", never)
    assert "세로로 도톰하게" in out["got"]["cook"]["prep"] and out["got"]["buy_with"]


def test_first_reader_does_not_take_it(sqlite_db):
    def reader(_text):
        raise AssertionError("첫 문장 읽기를 부르지 않는다")

    (r,), _ = talk(sqlite_db, "참송이랑 송이버섯 차이가 뭐야?", first_reader=reader)
    assert r["stage"] == "mushroom"


# ── 트러플 (2026-12-26 사용자가 준 보고서에서 출처로 확인한 것만) ─────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,topic",
    [
        ("트러플 종류 알려줘", "truffle_types"),
        ("화이트 트러플이랑 블랙 트러플 차이", "truffle_types"),
        ("트러플 제철이 언제야?", "truffle_types"),
        ("트러플 생으로 먹어도 돼?", "truffle_heat"),
        ("트러플 굽는 법", "truffle_heat"),
        ("트러플 쌀통에 보관해도 돼?", "truffle_keep"),
        ("트러플 얼려도 돼?", "truffle_keep"),
        ("트러플 오일은 진짜 트러플이야?", "truffle_oil"),
        ("트러플 오일 집에서 만드는 법", "truffle_oil"),
    ],
)
def test_truffle_has_its_own_answers(say, topic):
    """향으로 먹는 버섯이라 '노릇하게 굽기' 같은 버섯 공통 답을 쓰지 않는다."""
    assert mt.read(say)["topic"] == topic


@pytest.mark.parametrize(
    "say",
    [
        "트러플 오일 추천해줘",
        "트러플 초콜릿 뭐야?",
        "트러플 감자칩 어때?",
        "트러플 와인 뭐랑 먹어?",
        "트러플 효능 알려줘",
        "트러플 파스타 레시피 알려줘",
    ],
)
def test_truffle_products_are_not_the_mushroom(say):
    assert mt.read(say) is None


def test_other_mushrooms_are_still_told_to_cook():
    assert mt.read("표고버섯 생으로 먹어도 돼?")["topic"] == "raw"
    assert "다른 버섯은 익혀" in mt.facts()["topics"]["truffle_heat"]["md"]


def test_ai_pictures_say_so_and_never_stand_for_a_mushroom():
    for say in ("참송이버섯 구워 먹는 법", "스테이크에 어울리는 버섯은?", "참송이버섯 어떻게 먹어?"):
        drawn = [p for p in mt.photos(mt.read(say)) if p.get("ai")]
        assert len(drawn) == 1 and "예시" in drawn[0]["name"], say
    for say in ("참송이버섯이 뭐야?", "표고버섯 굽는 법", "버섯 종류 알려줘", "트러플 종류 알려줘"):
        assert not [p for p in mt.photos(mt.read(say)) if p.get("ai")], say
