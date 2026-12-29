"""야채 보고서를 저장해 답에 쓰고, 되물은 것에 대한 대답을 잇는다 (2026-12-29 사용자 '구글 ai 처럼 자세하게 정보를 제공하고 대화할 수 있게')."""

from __future__ import annotations

import re

import pytest

from app.services import food_report as fr
from app.services.chat import food_talk as ft
from app.services.chat import veg_talk as vt
from scripts import import_food_report as imp
from tests.services.chat.test_food_talk_2026_12_29 import EXPLAIN, FIND, LEAF, chips, md, of, world

Q = "샌드위치에 들어가는 야채는 무엇인가요?"
DOC = fr.load_file("vegetable")


# ── 저장 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_report_becomes_rows_and_comes_back_the_same():
    rows = fr.rows_of("vegetable")
    assert imp.plan(rows, {})["insert"] == rows
    got = fr.assemble(rows)
    assert all(got[k] == (DOC.get(k) or type(got[k])()) for k in (*fr.MAPS, *fr.LISTS))
    assert [r["payload"]["title"] for r in rows if r["kind"] == "report"] == ["야채 활용 전문가 리포트"]


def test_order_does_not_hang_on_json_keys():
    """JSONB 는 키 순서를 지키지 않는다 — 순서가 뜻인 것은 목록으로 적는다."""
    assert all(isinstance(g["rows"], list) for v in vt._lists().values() for g in v["groups"])


def test_every_name_and_source_in_the_file_exists():
    items, src = DOC["items"], DOC["sources"]
    for kind in ("items", "topics"):
        for n, v in DOC[kind].items():
            assert v["src"] and set(v["src"]) <= set(src), n
            re.compile(v["say"])
    for n, v in vt._lists().items():
        assert all(r in items for g in v["groups"] for r in g["rows"]), n
        assert all(ft.photo_of(f) for f in v["foods"]), n
    assert all(set(p["of"]) <= set(items) for p in DOC["pairs"])
    for n in items:  # 스스로 적은 이름은 스스로 읽는다
        assert n in vt.names_in(" ".join(n.split("·")) + " 보관하는 법"), n


def test_nothing_about_health_or_price_goes_out():
    for use in vt._lists():
        got = vt.list_answer(use)
        text = "\n".join(ft.answer_parts(got))
        assert not ft._BAD.search(text), use
        assert len(got["groups"]) >= 2 and got["ask"]["q"] and len(got["ask"]["choices"]) >= 2
        for n in got["next"]:
            assert ft._NEXT.match(n), n
    said = [x for v in DOC["topics"].values() for x in v.get("facts") or []]
    said += [str(x) for v in DOC["items"].values() for x in (v["what"], v.get("prep"), v.get("keep"))]
    assert not [x for x in said if ft._BAD.search(x)]


# ── 답 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_sandwich_question_gets_groups_and_a_question_back(sqlite_db):
    say = world(sqlite_db)
    r = say(Q)
    text = md(r)
    assert r["stage"] == ft.STAGE and say.asked == [] and say.shop.calls == []
    for name in ("양상추", "로메인", "토마토", "오이", "적양파", "루꼴라", "파프리카", "아보카도", "가지"):
        assert name in text
    assert "**1. 아삭한 식감과 볼륨을 주는 잎채소**" in text and "10~15분" in text
    assert "어떤 샌드위치를 만드세요?" in text and "알려 드릴까요?" not in text
    assert chips(r)[:2] == ["햄치즈 샌드위치", "닭가슴살 샌드위치"] and of(r, "food_photos")


@pytest.mark.parametrize("answer", ["닭가슴살 샌드위치", "닭가슴살이요", "참치로 만들 거예요", "연어"])
def test_the_answer_to_our_question_stays_in_the_talk(sqlite_db, answer):
    say = world(sqlite_db)
    say(Q)
    r = say(answer)
    assert r["stage"] == ft.STAGE and say.shop.calls == []
    sent = say.asked[-1]
    assert sent["물음"] == answer and sent["방금 우리가 물은 것"].startswith("어떤 샌드위치")
    assert any("샌드위치에 어울리는 야채" in x for x in sent["자료"]) and any(
        "순서로 쌓아요" in x for x in sent["자료"]
    )


@pytest.mark.parametrize("other", ["닭가슴살 추천해줘", "참치캔 찾아줘"])
def test_shopping_after_our_question_is_still_shopping(sqlite_db, other):
    say = world(sqlite_db, FIND)
    say(Q)
    say(other)
    assert say.shop.calls and say.asked == []


def test_answer_from_the_sheet_when_ai_is_down(sqlite_db):
    say = world(sqlite_db, talk={"참치 샌드위치": RuntimeError("down")})
    say(Q)
    r = say("참치 샌드위치")
    assert r["stage"] == ft.STAGE and "다진 셀러리" in md(r) and say.shop.calls == []


def test_yes_to_our_question_gets_the_next_story(sqlite_db):
    say = world(sqlite_db)
    say(Q)
    say("네")
    assert say.asked[-1]["물음"] == "샌드위치 야채 쌓는 순서 알려줘" and "방금 우리가 물은 것" not in say.asked[-1]


def test_an_old_question_is_not_answered(sqlite_db):
    say = world(sqlite_db)
    say(Q)
    say("상추 추천해줘")
    n = len(say.asked)
    say("닭가슴살")
    assert len(say.asked) == n


def test_refused_vegetable_is_left_out():
    got = vt.list_answer("샌드위치", ["오이"])
    assert "오이" not in "\n".join(ft.answer_parts(got)) and "로메인" in ft.answer_md(got)


def test_blue_vegetables_means_the_green_ones(sqlite_db):
    say = world(sqlite_db)
    text = md(say("샌드위치에 들어가는 파란 야채는 무언가요?"))
    assert "로메인" in text and "루꼴라" in text and "토마토**:" not in text and "양배추" not in text
    assert say.asked == []


def test_making_it_with_something_goes_on_without_our_question(sqlite_db):
    say = world(sqlite_db, EXPLAIN)
    say("카레에 들어가는 향신료는 뭐예요?")
    assert say("닭고기로 만들 거예요")["stage"] == ft.STAGE and say.shop.calls == []


def test_sheet_for_one_vegetable_leaves_out_the_others():
    got = "\n".join(vt.material("양상추 보관법 알려줘"))
    assert "양상추:" in got and "가장 찬 안쪽" not in got and "고구마" not in got
    assert "가장 찬 안쪽" in "\n".join(vt.material("오이 보관법 알려줘"))


# ── AI 답 검사 ──────────────────────────────────────────────────────────────────────────────────────────────────────
WIDE = dict(
    LEAF,
    points=[],
    groups=[
        {
            "name": "매운맛을 내는 향신료",
            "items": [
                {"name": "고추", "text": "칼칼한 맛을 내요."},
                {"name": "후추", "text": "마지막에 갈아 넣어요."},
            ],
        },
        {
            "name": "향을 내는 향신료",
            "items": [
                {"name": "커민", "text": "기름에 먼저 볶으면 향이 살아요."},
                {"name": "강황", "text": "염증에 좋은 효과가 있어요."},
            ],
        },
    ],
    ask={"q": "어떤 카레를 만드세요?", "choices": ["닭고기 카레", "채소 카레", "알레르기 없는 카레"]},
)


def test_groups_and_question_from_ai():
    got = ft.checked(WIDE, "카레 향신료 뭐 있어?")
    text = ft.answer_md(got)
    assert "**1. 매운맛을 내는 향신료**" in text and "커민" in text and "강황" not in text
    assert got["ask"] == {"q": "어떤 카레를 만드세요?", "choices": ["닭고기 카레", "채소 카레"]}
    assert ft.chips(got)[:2] == ["닭고기 카레", "채소 카레"]


@pytest.mark.parametrize(
    "ask",
    [
        None,
        "어떤 것?",
        {"q": "", "choices": ["가나", "다라"]},
        {"q": "어떤 카레를 만드세요?", "choices": ["하나뿐"]},
        {"q": "알레르기가 있으신가요?", "choices": ["있어요", "없어요"]},
        {"q": "보관법도 알려 드릴까요?", "choices": ["알려줘요", "괜찮아요"]},
    ],
)
def test_question_that_should_not_be_asked(ask):
    assert ft.checked(dict(LEAF, ask=ask), "카레 향신료 뭐 있어?")["ask"] is None


def test_only_numbers_from_the_sheet_are_said():
    out = dict(
        LEAF, points=[{"name": "양파", "text": "찬물에 10~15분 담가요."}, {"name": "무", "text": "3일 안에 드세요."}]
    )
    assert "10~15분" not in ft.answer_md(ft.checked(out, "양파 매운맛 빼는 법"))
    got = ft.answer_md(ft.checked(out, "양파 매운맛 빼는 법", sheet=["양파: 찬물에 10~15분 담갔다가 물기를 털어요."]))
    assert "10~15분" in got and "3일" not in got


# ── 읽기 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    "say,use",
    [
        ("샌드위치에 들어가는 야채는 무엇인가요?", "샌드위치"),
        ("샐러드에 넣을 채소 추천해줘", "샐러드"),
        ("김밥에 들어가는 야채 뭐가 있어?", "김밥"),
        ("쌈 채소 종류 알려줘", "쌈"),
        ("나물 종류 알려줘", "나물"),
        ("된장찌개에 들어가는 야채는?", "국물"),
    ],
)
def test_list_is_read(say, use):
    got = vt.read(say)
    assert (got["kind"], got["use"]) == ("list", use)


@pytest.mark.parametrize(
    "say",
    ["양상추 보관법", "깻잎 씻는 법 알려줘", "상추랑 깻잎 차이가 뭐야?", "양파 매운맛 빼는 법", "참치 샌드위치에 어울리는 야채는?", "샌드위치 야채 쌓는 순서 알려줘"],
)  # fmt: skip
def test_ask_is_read(say):
    assert vt.read(say)["kind"] == "ask" and vt.material(say)


@pytest.mark.parametrize(
    "say",
    ["쌈 채소 추천해줘", "샌드위치 추천해줘", "샐러드 채소 만원 이하로 찾아줘", "시금치나물 레시피", "김치 추천해줘", "김치찌개 맛있게 끓이는 법", "감자 싹 난 거 먹어도 돼?",
     "고추장 보관법", "감자칩 차이", "대파 냉동 보관해도 돼?", "당근마켓 뭐야?", "버섯 보관법", "타임세일 보관", "상추 키우는 법", "아기 이유식에 넣는 야채 뭐가 있어?",
     "삼겹살 구이에 어울리는 채소 뭐가 있어?"],
)  # fmt: skip
def test_not_read(say):
    assert vt.read(say) is None


@pytest.mark.parametrize("say", ["고등어 비린내 없애는 법", "떡국 떡이랑 떡볶이 떡 차이", "카레 향신료 종류"])
def test_other_food_gets_no_vegetable_sheet(say):
    assert vt.material(say) == []


def test_salad_question_is_not_taken_for_a_pairing(sqlite_db):
    r = world(sqlite_db)("샐러드에 넣을 채소 추천해줘")
    assert r["stage"] == ft.STAGE and "로메인" in md(r) and "국물로 끓" not in md(r)


def test_a_narrower_dish_goes_on_and_offers_the_goods(sqlite_db):
    """카레 향신료 이야기를 하다 '닭고기 카레' — 바로 상품으로 넘어갔다."""
    curry = dict(LEAF, topic="카레 향신료", foods=["강황", "카레"])
    q = "카레에 들어가는 향신료는 뭐예요?"
    say = world(sqlite_db, EXPLAIN, talk={q: curry})
    say(q)
    r = say("닭고기 카레")
    assert r["stage"] == ft.STAGE and say.shop.calls == [] and "닭고기 카레 찾아줘" in chips(r)
    say("닭고기 카레 찾아줘")
    assert say.shop.calls


def test_we_do_not_ask_again_after_an_answer(sqlite_db):
    asks = dict(LEAF, ask={"q": "어떤 샐러드를 만드세요?", "choices": ["연어 샐러드", "과일 샐러드"]})
    say = world(sqlite_db, EXPLAIN, talk={"연어 샐러드": asks, "드레싱은 뭐가 어울려?": asks})
    say("샐러드에 넣을 채소 추천해줘")
    assert "어떤 샐러드를 만드세요?" not in md(say("연어 샐러드"))
    r = say("드레싱은 뭐가 어울려?")
    assert r["stage"] == ft.STAGE and "어떤 샐러드를 만드세요?" not in md(r) and "자료" not in say.asked[-1]


def test_each_use_has_its_own_dishes():
    assert vt.material("참치 김밥", "김밥 야채")[0].startswith("참치 김밥에 어울리는 야채: 깻잎")
    assert vt.material("참치 샌드위치", "샌드위치 야채")[0].startswith("참치 샌드위치에")
    for n, v in vt._lists().items():
        if n in ("샌드위치", "샐러드", "김밥", "쌈"):
            assert all(vt.dish_in(c, n) for c in v["ask"]["choices"]), n


def test_kinds_already_told_are_not_offered():
    state = {"turns": [{"text": "샐러드에 넣을 채소 추천해줘"}, {"text": "연어 샐러드"}]}
    assert ft.fresh(["연어 샐러드 채소 종류", "연어 굽는 법"], state, "연어 샐러드") == ["연어 굽는 법"]


def test_half_cooked_meat_is_not_advised():
    bad = dict(LEAF, tip="목살은 센 불에 오래 굽기보다 겉면만 잘 익히는 게 좋아요.")
    assert ft.checked(bad, "삼겹살이랑 목살 차이")["tip"] == ""
    ok = dict(LEAF, tip="불이 너무 세면 겉만 타고 속은 덜 익기 쉬워요.")
    assert ft.checked(ok, "삼겹살이랑 목살 차이")["tip"]


def test_thick_meat_is_not_called_easy_to_cook():
    for tip, kept in (
        ("목살은 두껍게 구울수록 속까지 골고루 익히기 좋아요.", False),
        ("두꺼운 고기는 속이 덜 익기 쉬워요.", True),
        ("두껍게 썰었으면 속까지 익었는지 보고 드세요.", True),
    ):
        assert bool(ft.checked(dict(LEAF, tip=tip), "삼겹살이랑 목살 차이")["tip"]) is kept, tip


def test_a_question_about_the_dish_at_hand_goes_on():
    """연어 샐러드 이야기를 하다 '드레싱은 뭐가 어울려?' — 말뜻을 읽는 AI 가 때때로 상품 찾기로 보냈다."""
    on = {"food_talk": {"topic": "연어 샐러드"}, "turns": [{"text": "연어 샐러드", "stage": ft.STAGE}]}
    for t in ("드레싱은 뭐가 어울려?", "그럼 소스는 어떤 게 좋아요?", "빵은 뭘 쓰면 좋아?"):
        assert ft.goes_on(t, on), t
    for t in ("드레싱 찾아줘", "선물은 뭐가 좋아?", "저녁은 뭐가 좋을까?", "드레싱은 어떤 상품이 좋아?"):
        assert not ft.goes_on(t, on), t
    assert not ft.goes_on("드레싱은 뭐가 어울려?", {"turns": [{"text": "샐러드", "stage": "shopping"}]})


def test_pork_and_chicken_always_come_with_cook_it_through():
    row = {"name": "구울 때", "text": "삼겹살은 기름이 많이 나와서 센 불에 재빨리 굽기 좋아요."}
    slow = {"name": "맛", "text": "삼겹살은 구우면 고소하고 목살은 담백해요."}
    got = ft.checked(dict(LEAF, groups=[], points=[row, slow], tip=""), "삼겹살이랑 목살 차이")
    assert [p["name"] for p in got["points"]] == ["맛"] and got["tip"] == ft.DONE
    told = dict(LEAF, groups=[], points=[slow], tip="속까지 익었는지 보고 드세요.")
    assert ft.DONE not in ft.checked(told, "삼겹살이랑 목살 차이")["tip"]
    assert ft.DONE not in ft.checked(dict(LEAF), "양상추와 로메인 차이")["tip"]
