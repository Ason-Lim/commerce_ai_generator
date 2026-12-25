"""치즈에 대해 묻는 말 (2026-12-24 사용자 요청 '고객이 질문하면 답변할 수 있도록')."""

from __future__ import annotations

import re

import pytest

from app.services.chat import cheese_talk as ct
from tests.services.chat.carbonara_world import service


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


# ── 자료 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_facts_are_whole_and_sourced():
    f = ct.facts()
    known = set(f["cheeses"])
    for name, v in f["cheeses"].items():
        assert v["src"] and set(v["src"]) <= set(f["sources"]), name
        assert v["kind"] in ("fresh", "soft", "hard", "blue", "other"), name
        assert ct.names_in(name) == [name], name
        assert {s[0] for s in v.get("swap") or []} <= known, name
    for p in f["pairs"]:
        assert set(p["of"]) <= known
    for d in [*f["dishes"], *f["wants"]]:
        assert d["picks"] and {p[0] for p in d["picks"]} <= known, d["name"]


@pytest.mark.parametrize(
    "say,kind,names",
    [
        ("페코리노 로마노 vs 파르미지아노 레지아노 차이점", "compare", ["페코리노 로마노", "파르미지아노 레지아노"]),
        ("모짜렐라랑 부라타 차이", "compare", ["모차렐라", "부라타"]),
        ("브리치즈랑 까망베르 차이가 뭐야", "compare", ["브리", "카망베르"]),
        ("파마산 가루랑 파르미지아노 레지아노 같은 거야?", "compare", ["파마산", "파르미지아노 레지아노"]),
        ("페코리노 로마노 숙성 단계별로 맛이 어떻게 달라?", "age", ["페코리노 로마노"]),
        ("페코리노 5개월이랑 8개월 차이", "age", ["페코리노 로마노"]),
        ("그라나 파다노가 뭐야", "what", ["그라나 파다노"]),
        ("블루치즈 맛이 어때?", "what", ["블루치즈"]),
        ("리코타 치즈 어디에 써?", "use", ["리코타"]),
        ("페코리노 없으면 뭘로 대신해?", "sub", ["페코리노 로마노"]),
        ("모짜렐라 대신 체다 써도 돼?", "may", ["모차렐라", "체다"]),
        ("브리치즈 껍질 먹어도 돼?", "rind", ["브리"]),
        ("체다치즈가 잘 안 녹아", "melt", ["체다"]),
        ("파르미지아노에 하얀 알갱이 뭐야?", "grain", ["파르미지아노 레지아노"]),
        ("치즈 어떻게 보관해?", "keep", []),
        ("모짜렐라 치즈 얼려도 돼?", "freeze", ["모차렐라"]),
        ("치즈 종류 알려줘", "types", []),
        ("치즈 고르는 법 알려줘", "choose", []),
        ("치즈는 왜 짜?", "salty", []),
        ("치즈 DOP가 뭐야", "label", []),
        ("피자에는 어떤 치즈가 좋아?", "dish", []),
        ("피자에 어울리는 치즈 추천해줘", "dish", []),
        ("안 짠 치즈 추천해줘", "want", []),
        ("냄새 안 나는 치즈 뭐 있어?", "want", []),
    ],
)
def test_reads_what_is_asked(say, kind, names):
    got = ct.read(say)
    assert got and (got["kind"], got["names"]) == (kind, names)


@pytest.mark.parametrize(
    "say",
    [
        "치즈 추천해줘", "고다치즈 추천해줘", "모짜렐라 치즈 찾아줘", "파티에 쓸 치즈 찾아줘", "피자치즈 추천해 줘", "해외 직구 치즈 뭐가 좋아?",
        "치즈 선물세트 어떤 게 좋아?", "모짜렐라랑 고다 중에 뭐가 더 싸?", "체다치즈 3만원 이하", "치즈케이크 추천해줘", "치즈케이크가 뭐야?", "치즈볼 어떤 게 맛있어?",
        "크림치즈 케이크랑 티라미수 차이", "리코타 치즈 샐러드 어떻게 만들어?", "브리또가 뭐야?", "브리오슈가 뭐야?", "치즈 빼고 추천해줘",
        "치즈랑 달걀은 괜찮고 우유 맛은 싫어", "냉장고에 치즈 있는데 뭐 해먹지", "모차렐라 100g 있는데 뭐 만들 수 있어?", "까르보나라 레시피 알려줘",
        "임산부가 브리치즈 먹어도 돼?", "아기 치즈는 뭐가 좋아?", "치즈 칼로리 알려줘", "받은 치즈에 곰팡이가 폈는데 환불돼?",
        "체다치즈 유통기한 지났는데 먹어도 돼?", "그릭요거트랑 크림치즈 차이", "떡볶이가 뭐야?",
    ],
)  # fmt: skip
def test_leaves_other_asks_to_their_own_way(say):
    assert ct.read(say) is None


def test_every_question_button_is_answered_here():
    asks = [n + " 뭐야?" for n in ct.facts()["cheeses"]] + [
        "페코리노랑 파르미지아노 차이", "페코리노 숙성별 차이", "치즈 종류 알려줘", "치즈 고르는 법", "치즈 왜 짜?", "치즈 보관법", "치즈 얼려도 돼?",
        "치즈가 안 녹아", "브리 껍질 먹어?", "치즈 숙성하면 뭐가 달라?", "리코타 어디에 써?", "치즈에 곰팡이 폈는데 먹어도 돼?",
    ]  # fmt: skip
    for ask in asks:
        got = ct.read(ask)
        assert got, ask
        for chip in ct.answer(got)[1]:
            if not re.search(r"찾아줘$|레시피", chip):
                assert ct.read(chip, ct.memo(got, None)), (ask, chip)


def test_answers_read_well():
    for name in ct.facts()["cheeses"]:
        text = ct.answer({"kind": "what", "names": [name]})[0]
        assert ".." not in text and "None" not in text and "**이에요" not in text


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_difference_then_dish_then_recipe(sqlite_db):
    out, shop = talk(
        sqlite_db,
        "페코리노 로마노랑 파르미지아노 차이가 뭐야?",
        "까르보나라에는 뭐가 더 어울려?",
        "그걸로 레시피 알려줘",
    )
    assert "양젖" in md(out[0]) and "소젖" in md(out[0]) and "12개월 이상" in md(out[0])
    assert "까르보나라" in md(out[1]) and "까르보나라 레시피 알려줘" in chips(out[1])
    assert any(b["type"] == "recipe_card" for b in out[2]["blocks"])
    assert shop.calls == []


def test_follow_ups_without_the_name_then_shop(sqlite_db):
    out, shop = talk(
        sqlite_db, "페코리노 로마노가 뭐야?", "숙성은?", "12개월은?", "어디에 써?", "대신 쓸 거 있어?", "그걸로 찾아줘"
    )
    assert all(r["stage"] == ct.STAGE for r in out[:5])
    assert "5개월 이상" in md(out[1]) and "8개월 이상" in md(out[1])
    assert "파르미지아노 레지아노" in md(out[4])
    assert shop.calls == ["페코리노 로마노"]


def test_two_cheeses_ask_which_to_find(sqlite_db):
    out, shop = talk(sqlite_db, "고다랑 체다 중에 뭐가 더 순해?", "둘 다 찾아줘")
    assert chips(out[1]) == ["고다 치즈 찾아줘", "체다 치즈 찾아줘"] and shop.calls == []


def test_open_recipe_keeps_its_own_answers(sqlite_db):
    out, _ = talk(
        sqlite_db,
        "까르보나라 레시피 알려줘",
        "페코리노랑 파르미지아노 차이가 뭐야?",
        "파르미지아노로 바꿔서 알려줘",
        "치즈가 자꾸 뭉쳐",
    )
    assert out[1]["stage"] == out[2]["stage"] == "recipe_talk" and "50g 그대로" in md(out[2])
    assert out[3]["stage"] == ct.STAGE and "약한 불" in md(out[3])


@pytest.mark.parametrize(
    "say,has,no",
    [
        ("모짜렐라에 곰팡이 폈는데 잘라내고 먹어도 돼?", "통째로 버리", "2.5cm"),
        ("슬라이스 체다에 곰팡이 폈는데 떼고 먹어도 돼?", "통째로 버리", "2.5cm"),
        ("브리치즈에 초록 곰팡이 생겼는데 괜찮아?", "흰 껍질", "2.5cm"),
        ("치즈에 곰팡이 폈는데 잘라내고 먹어도 돼?", "2.5cm 이상", "드셔도 돼요"),
    ],
)
def test_mold_depends_on_the_cheese(sqlite_db, say, has, no):
    out, _ = talk(sqlite_db, say, "그럼 익혀 먹을까?")
    assert out[0]["stage"] == "eat_safe" and has in md(out[0]) and no not in md(out[0])
    assert "안전해진다고 볼 수 없어요" in md(out[1])


def test_lactose_gives_facts_only_and_is_not_kept(sqlite_db):
    s, _ = service(sqlite_db)
    r = s.handle(None, message="유당불내증인데 치즈 먹어도 돼?")
    assert "정해 드릴 수 없어요" in md(r) and "알레르기" in md(r)
    assert "유당불내증" not in str(s._load(r["session_id"])[0])


def test_refused_dairy_gets_no_shopping_buttons(sqlite_db):
    out, shop = talk(sqlite_db, "유제품은 빼줘", "피자에 무슨 치즈가 좋아?")
    assert "빼 달라고" in md(out[1]) and not any(c.endswith("찾아줘") for c in chips(out[1])) and shop.calls == []


def test_refused_cheese_is_not_suggested():
    got = ct.left(ct.read("와인이랑 먹기 좋은 치즈 뭐야"), ["고르곤졸라"])
    assert "고르곤졸라" not in ct.answer(got)[0]
