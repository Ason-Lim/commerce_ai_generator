"""버터 자료를 저장해 답에 쓴다 (2026-12-30 사용자 'db에 저장하고 대화할때 활용해 주세요')."""

from __future__ import annotations

import pytest

from app.services import food_report as fr
from app.services.chat import butter_talk as bt
from app.services.chat import food_talk as ft
from app.services.chat import rice_cake_talk as rc
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, FIND, chips, md, world
from tests.services.chat.test_rice_cake_talk_2026_12_29 import talk  # noqa: F401

DOC = fr.load_file("butter")


def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("butter")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    assert [r["payload"]["title"] for r in rows if r["kind"] == "report"] == ["버터 리포트"]


def test_every_name_and_source_in_the_file_exists():
    items, src = DOC["items"], DOC["sources"]
    for v in [*items.values(), *DOC["topics"].values(), *DOC["pairs"]]:
        assert v["src"] and set(v["src"]) <= set(src)
    assert all(r in items for v in DOC["topics"].values() for g in v.get("groups") or [] for r in g["rows"])
    assert all(set(p["of"]) <= set(items) for p in DOC["pairs"])
    assert all(set(d["pick"]) <= set(items) for d in DOC["dishes"]) and all(w["of"] in items for w in DOC["wants"])
    for n in items:
        assert bt.names_in(n) == [n], n
    for d in DOC["dishes"]:
        assert bt.dish_in(d["name"])["name"] == d["name"]


def every_answer():
    asks = [{"kind": v["kind"], "topic": n} for n, v in DOC["topics"].items()]
    asks += [{"kind": "pair", "of": p["of"]} for p in DOC["pairs"]]
    asks += [{"kind": "dish", "dish": d["name"]} for d in DOC["dishes"]]
    asks += [{"kind": "want", "want": w["name"]} for w in DOC["wants"]]
    return [*asks, *({"kind": "one", "name": n} for n in DOC["items"])]


@pytest.mark.parametrize("ask", every_answer(), ids=str)
def test_every_answer_is_safe_and_every_button_is_answered(ask):
    got = bt.answer(ask)
    text = "\n".join(ft.answer_parts(got))
    assert not ft._BAD.search(text) and got["answer"] and got["find"]
    assert bt.talking(got["topic"]) and not rc.talking(got["topic"])
    for n in got["next"]:
        assert bt.read(f"{n} 알려줘", got["topic"]) and bt.read(f"{n} 알려줘"), n
    for c in (got["ask"] or {}).get("choices") or []:
        assert bt.read(c, got["topic"], asked=True)["kind"] == "dish"


# ── 대화 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_kinds_then_use_then_storage(talk):  # noqa: F811
    say = talk()
    r = say("버터 종류 알려줘")
    text = md(r)
    assert r["stage"] == ft.STAGE and all(x in text for x in ("무염 버터", "발효 버터", "가공버터", "기버터"))
    assert "저장해 둔 버터 자료" in text and "버터 찾아줘" in chips(r)
    text = md(say("크루아상"))
    assert "크루아상" in text and "82%" in text and "어디에 쓰실" not in text
    assert "한 달 안에" in md(say("보관은 어떻게 해?"))
    assert "기버터" in md(say("스테이크에는?"))
    assert say.asked == [] and say.shop.calls == []


def test_garlic_butter_is_butter_not_vegetable(talk):  # noqa: F811
    say = talk()
    assert "5일 안에" in md(say("마늘버터 만드는 법 알려줘"))
    assert "안쪽 칸" in md(say("버터 보관법"))
    assert say.asked == [] and say.shop.calls == []


@pytest.mark.parametrize("ask", ["무염버터 찾아줘", "만원 이하로 버터 찾아줘", "버터 추천해줘"])
def test_shopping_is_still_shopping(talk, ask):  # noqa: F811
    say = talk(FIND)
    say("버터 종류")
    say(ask)
    assert say.shop.calls and say.asked == []


def test_other_questions_get_the_sheet(sqlite_db):
    say = world(sqlite_db, EXPLAIN)
    say("버터 종류")
    say("그럼 색이 노란 건 왜 그래?")
    assert any("발효 버터" in x for x in say.asked[-1]["자료"])


def test_refused_food_is_left_out():
    got = bt.answer({"kind": "how", "topic": "가향 버터 만들기"}, ["마늘"])
    assert "마늘" not in "\n".join(ft.answer_parts(got))
    assert bt.answer({"kind": "how", "topic": "보관"}, ["버터"]) is None


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,want",
    [
        ("버터 종류와 특징을 알려주세요", {"kind": "list", "topic": "버터 종류"}),
        ("버터는 어떤 종류가 있어?", {"kind": "list", "topic": "버터 종류"}),
        ("국가별 버터 상품 및 특징 알려줘", {"kind": "list", "topic": "나라별 버터"}),
        ("유명한 버터 브랜드 뭐가 있어?", {"kind": "list", "topic": "나라별 버터"}),
        ("가염버터랑 무염버터 차이가 뭐야?", {"kind": "pair", "of": ["가염 버터", "무염 버터"]}),
        ("가염 무염 버터 뭐가 달라요?", {"kind": "pair", "of": ["가염 버터", "무염 버터"]}),
        ("버터랑 가공버터 차이", {"kind": "pair", "of": ["스위트크림 버터", "가공버터"]}),
        ("기버터는 일반 버터랑 뭐가 달라?", {"kind": "pair", "of": ["기버터", "스위트크림 버터"]}),
        ("에쉬레랑 이즈니 버터 차이", {"kind": "pair", "of": ["에쉬레 버터", "이즈니 버터"]}),
        ("무염버터 대신 가염버터 써도 돼?", {"kind": "how", "topic": "무염 대신 가염"}),
        ("발효버터가 뭐야?", {"kind": "one", "name": "발효 버터"}),
        ("고메버터가 뭐예요?", {"kind": "one", "name": "발효 버터"}),
        ("AOP 버터가 뭐야?", {"kind": "one", "name": "AOP 버터"}),
        ("기버터가 뭐야?", {"kind": "one", "name": "기버터"}),
        ("크루아상에는 어떤 버터가 좋아요?", {"kind": "dish", "dish": "크루아상"}),
        ("쿠키 만들 때 어떤 버터 써야 해?", {"kind": "dish", "dish": "쿠키"}),
        ("빵에 발라 먹기 좋은 버터는 뭐야?", {"kind": "dish", "dish": "바게트"}),
        ("쿠키에는 가염 무염 버터 중 뭐가 좋아?", {"kind": "dish", "dish": "쿠키"}),
        ("버터 어떻게 보관해?", {"kind": "how", "topic": "보관"}),
        ("버터 냉동 보관해도 돼?", {"kind": "how", "topic": "보관"}),
        ("무염버터 보관법", {"kind": "how", "topic": "보관"}),
        ("버터 고르는 법 알려줘", {"kind": "how", "topic": "고르는 법"}),
        ("버터 만드는 법", {"kind": "how", "topic": "집에서 버터 만들기"}),
        ("집에서 생크림으로 버터 만드는 방법", {"kind": "how", "topic": "집에서 버터 만들기"}),
        ("버터 제조과정 알려줘", {"kind": "how", "topic": "공장에서 만드는 순서"}),
        ("태운 버터 만드는 법", {"kind": "how", "topic": "태운 버터 만들기"}),
        ("유자버터 레시피", {"kind": "how", "topic": "가향 버터 만들기"}),
        ("기버터 만드는 법", {"kind": "how", "topic": "정제 버터 만들기"}),
        ("스테이크에 버터 언제 넣어?", {"kind": "how", "topic": "스테이크에 끼얹기"}),
        ("파스타 버터가 분리됐어 어떻게 해?", {"kind": "how", "topic": "소스가 분리됐을 때"}),
        ("마늘버터 보관법", {"kind": "how", "topic": "가향 버터 보관"}),
        ("버터 몇 도에서 보관해?", {"kind": "how", "topic": "보관"}),
        ("버터 고를 때 뭐 봐야 해?", {"kind": "how", "topic": "고르는 법"}),
        ("가공버터인지 어떻게 알아?", {"kind": "how", "topic": "고르는 법"}),
        ("언 버터 어떻게 녹여?", {"kind": "how", "topic": "실온에서 부드럽게"}),
        ("스콘에는 무염버터야 가염버터야?", {"kind": "dish", "dish": "쿠키"}),
        ("루어팍 버터 어때?", {"kind": "one", "name": "루어팍 버터"}),
        ("가염버터는 어디에 써?", {"kind": "one", "name": "가염 버터"}),
        ("제일 향이 진한 버터는 뭐야?", {"kind": "want", "want": "향이 진한 버터"}),
    ],
)
def test_read(say, want):
    assert bt.read(say) == want


@pytest.mark.parametrize(
    "say",
    ["땅콩버터 종류", "땅콩버터랑 버터 차이", "버터구이 오징어", "버터쿠키 만드는 법", "버터떡이 뭐야?", "버터 넣은 빵 보관법", "버터와 마가린 차이", "버터 대신 뭐 써?",
     "버터 없이 쿠키 만드는 법", "버터 추천해줘", "버터 얼마야?", "버터에 곰팡이 폈는데 어떡해?", "버터 칼로리 뭐가 낮아?", "버터 먹으면 살쪄?", "버터 사진 보여줘", "버터 유통기한",
     "간장버터밥 레시피", "가리비 버터구이 만드는 법", "버터 향 나는 간식 뭐 있어?", "버터 싫어해요", "버터 50g 있어요", "버터 치킨 카레 레시피", "느끼한 버터 향 싫어", "보관은 어떻게 해?",
     "기본 버터롤", "새우 버터구이에 어울리는 술 뭐야?", "앵커 추천해줘", "아기가 먹을 버터 종류"],
)  # fmt: skip
def test_not_read(say):
    assert bt.read(say) is None


@pytest.mark.parametrize("say", ["김치는 어떻게 보관해?", "치즈 종류 알려줘", "크루아상 추천해줘", "크루아상 만드는 법", "제일 고소한 견과류 뭐야?", "스테이크 굽는 법"])  # fmt: skip
def test_another_food_is_not_carried(say):
    assert bt.read(say, "버터 종류") is None
