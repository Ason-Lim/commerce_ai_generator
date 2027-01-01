"""떡국 떡 자료를 저장해 답에 쓰고, 되물은 것에 대한 대답을 잇는다 (2026-12-29 사용자 '이 데이터도 db에 저장하고 고객이 대화에 사용해 주세요')."""

from __future__ import annotations

import re

import pytest

from app.services import food_report as fr
from app.services.chat import food_talk as ft
from app.services.chat import rice_cake_talk as rc
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, FIND, chips, md, world

DOC = fr.load_file("rice_cake")
Q = "떡국 떡 종류"


@pytest.fixture(params=["reader", "rules"])
def talk(request, sqlite_db):
    """사이트처럼 AI 가 먼저 읽는 설정과 꺼 둔 설정 둘 다."""

    def make(*reads, **kw):
        say = world(sqlite_db, *reads, **kw)
        if request.param == "rules":
            next(
                c.cell_contents for c in say.__closure__ if hasattr(c.cell_contents, "first_reader")
            ).first_reader = None
        return say

    return make


# ── 저장 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("rice_cake")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    assert [r["payload"]["title"] for r in rows if r["kind"] == "report"] == ["떡국 떡·떡볶이 떡 리포트"]


def test_every_name_and_source_in_the_file_exists():
    items, src = DOC["items"], DOC["sources"]
    for v in [*items.values(), *DOC["topics"].values(), *DOC["pairs"]]:
        assert v["src"] and set(v["src"]) <= set(src)
    assert all(r in items for g in DOC["topics"][rc.KINDS]["groups"] for r in g["rows"])
    assert all(set(p["of"]) <= set(items) for p in DOC["pairs"]) and all(
        set(d["pick"]) <= set(items) for d in DOC["dishes"]
    )
    for n in items:
        assert rc.names_in(n.replace("잡곡·", "")) == [n], n
    for d in DOC["dishes"]:  # 앞의 더 좁은 요리가 이름을 가로채지 않는다
        assert rc.dish_in(d["name"])["name"] == d["name"]


def every_answer():
    asks = [
        {"kind": "list"},
        *({"kind": "pair", "of": p["of"]} for p in DOC["pairs"]),
        *({"kind": "dish", "dish": d["name"]} for d in DOC["dishes"]),
    ]
    asks += [{"kind": "how", "topic": n} for n, v in DOC["topics"].items() if v["kind"] == "how"]
    asks += [{"kind": "want", "want": w["name"], "side": s} for w in DOC["wants"] for s in ("soup", "fry") if s in w]
    return [*asks, *({"kind": "one", "name": n} for n in DOC["items"])]


@pytest.mark.parametrize("ask", every_answer(), ids=str)
def test_every_answer_is_safe_and_every_button_is_answered(ask):
    got = rc.answer(ask)
    text = "\n".join(ft.answer_parts(got))
    assert not ft._BAD.search(text) and got["answer"] and got["find"]
    for n in got["next"]:
        assert ft._NEXT.match(n) and rc.read(f"{n} 알려줘", got["topic"]), n
    assert rc.talking(got["topic"])
    for c in (got["ask"] or {}).get("choices") or []:
        assert rc.read(c, got["topic"], asked=True)["kind"] == "dish"


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_kinds_then_our_question_then_yes(talk):
    say = talk()
    r = say(Q)
    text = md(r)
    assert r["stage"] == ft.STAGE and all(
        x in text for x in ("조랭이떡", "생떡", "현미", "오색", "어떤 떡국을 끓이세요?")
    )
    assert "저장해 둔 떡 자료" in text and "떡국 떡 찾아줘" in chips(r)
    text = md(say("사골 떡국"))
    assert "사골 떡국" in text and "끓이는 요령" in text and "어떤 떡국을 끓이세요?" not in text
    assert "2~4분" in md(say("네"))
    assert "0~4도" in md(say("보관은 어떻게 해?"))
    assert say.asked == [] and say.shop.calls == []


def test_rice_or_wheat(talk):
    say = talk()
    text = md(say("쌀떡과 밀떡의 차이"))
    assert "멥쌀가루" in text and "속까지 배요" in text
    assert "밀떡" in (r := md(say("국물 떡볶이"))) and "졸여요" in r
    assert "원재료명" in md(say("두개의 이미지를 보여주세요. 이미지로 쌀떡과 밀떡을 구별할 수 있나요?"))
    assert say.asked == [] and say.shop.calls == []


@pytest.mark.parametrize("ask", ["조랭이떡 찾아줘", "만원 이하로 떡국 떡 찾아줘", "떡국 떡 추천해줘"])
def test_shopping_is_still_shopping(talk, ask):
    say = talk(FIND)
    say(Q)
    say(ask)
    assert say.shop.calls and say.asked == []


def test_other_questions_get_the_sheet(sqlite_db):
    say = world(sqlite_db, EXPLAIN)
    say(Q)
    say("그럼 색이 예쁜 건 뭐로 만들어?")
    assert any("조랭이떡" in x for x in say.asked[-1]["자료"]) and any("생떡" in x for x in say.asked[-1]["자료"])


def test_texture_is_answered_from_the_sheet(talk):
    """사이트에서 '흰 떡국 떡보다 쌀떡이 더 맞아요'라고 틀리게 답했다 — 흰 떡국 떡도 쌀떡이다."""
    say = talk()
    say(Q)
    text = md(say("그럼 어떤 게 제일 쫄깃해?"))
    assert "**조랭이떡**이 잘 맞아요" in text and "쌀떡이 더" not in text
    say("쌀떡과 밀떡의 차이")
    assert "**밀떡**이 잘 맞아요" in md(say("더 부드러운 건 뭐야?"))
    assert say.asked == [] and say.shop.calls == []


def test_refused_food_is_left_out():
    got = rc.answer({"kind": "dish", "dish": "떡볶이"}, ["밀떡"])
    assert got is None or "밀떡" not in "\n".join(ft.answer_parts(got))
    assert "조랭이떡" not in "\n".join(ft.answer_parts(rc.answer({"kind": "dish", "dish": "떡만둣국"}, ["조랭이떡"])))


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,want",
    [
        ("떡국떡 종류와 특징을 알려주세요", {"kind": "list"}),
        ("떡국에 들어가는 떡은 어떤 게 있어?", {"kind": "list"}),
        ("떡국에는 어떤 떡이 좋아요?", {"kind": "dish", "dish": "떡국"}),
        ("떡볶이에는 쌀떡이 좋아 밀떡이 좋아?", {"kind": "dish", "dish": "떡볶이"}),
        ("떡볶이 떡 종류 알려줘", {"kind": "pair", "of": ["쌀떡", "밀떡"]}),
        ("떡국 떡이랑 떡볶이 떡은 뭐가 달라요?", {"kind": "pair", "of": ["떡국 떡", "떡볶이 떡"]}),
        ("현미떡국떡은 뭐가 달라요?", {"kind": "one", "name": "현미 떡국 떡"}),
        ("조랭이떡이 뭐야?", {"kind": "one", "name": "조랭이떡"}),
        ("생떡국 떡 특징 알려줘", {"kind": "one", "name": "생떡"}),
        ("딱딱하게 굳은 떡국 떡 어떻게 해?", {"kind": "how", "topic": "불리기와 해동"}),
        ("떡국 떡 몇 분 끓여야 해?", {"kind": "how", "topic": "퍼지지 않게"}),
        ("제일 쫄깃한 떡국 떡이 뭐야?", {"kind": "want", "want": "쫄깃한 떡", "side": "soup"}),
        ("떡볶이에 양념이 잘 배는 떡은 뭐야?", {"kind": "want", "want": "양념이 잘 배는 떡", "side": "fry"}),
        ("떡국 떡 안 퍼지게 끓이는 법 알려줘", {"kind": "how", "topic": "퍼지지 않게"}),
        ("떡국 떡 냉동 보관해도 돼?", {"kind": "how", "topic": "보관"}),
    ],
)
def test_read(say, want):
    assert rc.read(say) == want


@pytest.mark.parametrize(
    "say",
    ["떡 종류 알려줘", "찹쌀떡이 뭐야?", "떡국 끓이는 법 알려줘", "떡볶이 레시피", "떡국 떡 있어요?", "떡국 떡 추천해줘", "떡국 떡 얼마야?", "떡국 떡에 곰팡이가 폈는데 먹어도 돼?",
     "떡국 떡으로 뭐 해 먹지?", "떡국 떡이랑 어울리는 재료 뭐야?", "떡볶이 추천해줘", "밀가루 없는 떡볶이 떡", "떡국 떡 칼로리 뭐가 낮아?", "조랭이떡 사진 보여줘", "떡갈비가 뭐야?",
     "꿀떡이랑 송편 차이", "떡국 떡 유통기한", "쌀 종류 알려줘", "쫄깃한 떡국 떡 추천해줘", "제일 쫄깃한 면이 뭐야?"],
)  # fmt: skip
def test_not_read(say):
    assert rc.read(say) is None


@pytest.mark.parametrize(
    "say", ["김치는 어떻게 보관해?", "만두 냉동 보관해도 돼?", "고기 해동하는 법", "제일 쫄깃한 면은 뭐야?"]
)
def test_another_food_is_not_carried(say):
    assert (
        rc.read(say, rc.KINDS) is None
        and rc.read("보관은 어떻게 해?", rc.KINDS)
        and rc.read("보관은 어떻게 해?") is None
    )
    assert not re.search("떡", "".join(rc.material(say)))
