"""읽은 조건을 상품 고를 때 쓰고, 다른 식품으로 넘어가면 앞 조건을 접는다 (chat/first_traits.py · first_read.py).

새 23묶음에서 받은 것은 실패 종류뿐이고, 아래 문장은 모두 새로 지었다.
"""

import json
import re

import pytest

from app.services.chat import first_read as fr
from app.services.chat import first_traits as ft
from tests.dialog_eval.world import World, md
from tests.services.chat.test_evoo_retry_2026_11_22 import _cp

SHELF = (
    (
        "삼겹살",
        [
            _cp("양념 삼겹살 주물럭 500g", 7900, 1),
            _cp("냉동 삼겹살 국내산 한돈 500g", 8900, 2),
            _cp("국내산 한돈 냉장 삼겹살 구이용 500g", 12900, 3),
            _cp("냉장 삼겹살 스페인산 500g", 9900, 4),
        ],
    ),
    ("상추", [_cp("상추 200g 산지직송", 3900, 11), _cp("친환경 상추 150g", 4200, 12)]),
    ("어묵", [_cp("사각 어묵 400g", 3900, 21), _cp("모둠 어묵 2kg 대용량", 11900, 22)]),
    ("약과", [_cp("미니약과 1kg 봉지", 9900, 31), _cp("찹쌀약과 개별포장 20개입 600g", 12900, 32)]),
    ("유과", [_cp("찹쌀유과 300g", 8900, 41)]),
)


def _ok(**kw):
    return {"confidence": "high", **kw}


def _world(db, *outs):
    w, rows = World(db), iter(outs)
    w.asked = []

    def ask(text):
        w.asked.append(json.loads(text))
        return next(rows)

    def shop(query, priority, session_id):
        w.shop.calls.append(query)
        items = next((x for rx, x in SHELF if re.search(rx, query)), [])
        return {"items": [dict(i) for i in items], "recommendation_path": "canonical_provider"}

    w.s.first_reader = ask
    w.s.shopping = shop
    return w


def _titles(r):
    return [x["title"] for x in r["items"]]


def _state(w):
    return w.s._load(w.sid)[0]


PORK = _ok(act="find", new=True, place="집들이", people=6, keep=["냉장", "국내산"], avoid=["양념된 것"], kinds=["삼겹살"], named=True)  # fmt: skip
PORK_SAY = "집들이에 여섯 명이 구워 먹을 삼겹살인데 냉장이고 국내산이면 좋겠고 양념된 것 말고"


def test_read_conditions_choose_the_product(sqlite_db):
    w = _world(sqlite_db, PORK)
    r = w.ask(PORK_SAY)
    assert _titles(r)[0] == "국내산 한돈 냉장 삼겹살 구이용 500g"
    assert "양념 삼겹살 주물럭 500g" not in _titles(r)[:1]
    assert _state(w)["want_food"]["marks"] == ["국내산", "냉장"] or set(_state(w)["want_food"]["marks"]) == {
        "국내산",
        "냉장",
    }


def test_another_food_leaves_the_first_ones_conditions(sqlite_db):
    w = _world(
        sqlite_db,
        PORK,
        _ok(act="find", kinds=["상추"], named=True),
        _ok(act="resume", kinds=["삼겹살"]),
    )
    w.ask(PORK_SAY + " 3만 원 이하")
    assert _state(w)["buy_conds"].get("budget")
    r = w.ask("같이 싸 먹게 상추도 좀 있어야겠네요 상추 찾아줘")
    st = _state(w)
    assert "상추" in _titles(r)[0] and "냉장" not in r["queries"][0] and "국내산" not in r["queries"][0]
    assert not st["buy_conds"].get("budget") and not st["talk_read"].get("keep")
    assert st["talk_read"]["people"] == 6 and st["talk_read"]["place"] == "집들이"  # 같은 자리에 쓸 것이다
    r = w.ask("그럼 고기 쪽으로 다시 가 봅시다")
    st = _state(w)
    assert "삼겹살" in r["queries"][-1] and st["buy_conds"].get("budget")
    assert set(st["talk_read"]["keep"]) == {"냉장", "국내산"}


def test_swapping_the_food_keeps_the_conditions(sqlite_db):
    w = _world(sqlite_db, PORK)
    w.ask(PORK_SAY)
    st = _state(w)
    assert fr.turn_to(st, "삼겹살 말고 어묵으로 바꿔줘") == st
    assert fr.turn_to(st, "목살도 보여줘") == st
    assert fr.turn_to(st, "어묵 찾아줘")["want_food"]["food"] == "어묵"


def test_our_own_kinds_are_choices_not_new_subjects(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", new=True, who="할머니", keep=["개별 포장"], kinds=["약과", "유과"]))
    r = w.ask("할머니 노인정에 들고 가실 거 개별 포장이면 해요")
    assert _titles(r)[0] == "찹쌀약과 개별포장 20개입 600g"
    st = _state(w)
    for say in ("유과 찾아줘", "어묵 찾아줘"):
        assert fr.turn_to(st, say) == st


def test_opposite_condition_replaces_the_old_one():
    st = fr.keep({}, {"act": "find", "keep": ["냉장"], "avoid": ["양념된 것"], "text": ""})
    st = fr.keep(st, {"act": "change", "keep": ["냉동"], "avoid": [], "text": ""})
    assert st["talk_read"]["keep"] == ["냉동"] and st["talk_read"]["avoid"] == ["양념된 것"]
    st = fr.keep(st, {"act": "change", "keep": ["양념된 걸로"], "avoid": [], "text": ""})
    assert st["talk_read"]["keep"] == ["냉동", "양념된 걸로"] and not st["talk_read"].get("avoid")


@pytest.mark.parametrize(
    ("row", "label"),
    [("냉장", "냉장"), ("냉동 아닌", "냉동 아닌 것"), ("호주산", "호주산"), ("낱개로 된", "개별 포장"), ("아이가 좋아할", None), ("냉장고에 넣기 편한", None)],
)  # fmt: skip
def test_what_a_title_can_show(row, label):
    got = ft.of(row)
    assert (got.label if got else None) == label


@pytest.mark.parametrize(
    ("row", "label"),
    [("냉동", "냉동 아닌 것"), ("큰 봉지", "큰 묶음이 아닌 것"), ("수입산", "국내산"), ("훈제한 거", "훈제 아닌 것"), ("냄새 심한 것", None), ("매운 것", None)],
)  # fmt: skip
def test_what_a_title_can_refuse(row, label):
    got = ft.refused(row)
    assert (got.label if got else None) == label


def _cards(*titles):
    return [{"key": str(i), "title": t, "price": 1000} for i, t in enumerate(titles)]


def test_titles_are_marked_only_by_what_they_say():
    ft.WANT.set((ft.refused("설탕"), ft.of("개별 포장")))
    try:
        got = ft.mark(_cards("설탕 무첨가 두유 스틱", "설탕 두유 1병", "두유 1L"))
        assert [c["title"] for c in got] == ["설탕 무첨가 두유 스틱", "두유 1L"]
        assert "off_ask" not in got[0] and "개별 포장" in got[1]["off_ask"]
        none = ft.mark(_cards("두유 1L", "두유 2병"))
        assert not any(c.get("off_ask") for c in none)  # 아무 데도 없으면 줄 세우지 않고 못 찾았다고 밝힌다
        assert "개별 포장" in ft.unseen(none)
    finally:
        ft.WANT.set(())


def test_a_question_gets_an_explanation(sqlite_db):
    w = _world(
        sqlite_db,
        PORK,
        _ok(act="change", kinds=["어묵"], named=True),
        _ok(act="explain", food="어묵", say="국물에는 도톰한 어묵을 많이 써요. 볶음에는 얇은 사각 어묵이 양념이 잘 배요. 3분이면 익어요."),
    )  # fmt: skip
    w.ask(PORK_SAY)
    r = w.ask("근데 어묵은 국에 넣는 거랑 볶는 거랑 뭐가 다른 거야")
    assert r["stage"] == "fr_explain" and not r["queries"]
    assert "사각 어묵" in r["text"] and "3분" not in r["text"] and "삼겹살** 조건은 그대로" in r["text"]
    assert "설명" in w.asked[2]["꼭"]


@pytest.mark.parametrize("say", ["상추랑 깻잎 차이 알려주고 하나 추천해줘", "기준이 뭐든 삼겹살 찾아줘"])
def test_asking_for_a_product_too_is_still_shopping(say):
    assert "act 를 explain" not in fr.lacking(_ok(act="find", kinds=["상추"], named=True), say, {})


def test_must_have_is_not_a_refusal():
    got, _ = fr.validate(
        _ok(act="find", avoid=["냉장", "뼈 있는 거"], kinds=["닭고기"], named=True),
        "닭고기 냉장이어야 해요, 뼈 있는 거 빼고",
    )
    assert got["keep"] == ["냉장"] and got["avoid"] == ["뼈 있는 거"]


def test_cleared_conditions_do_not_pile_up():
    st = {}
    for x in ("부드러운", "안 부서지는", "예쁜 상자에 든", "아침에 먹을", "냄새 적은", "낱개로 된", "가벼운"):
        st = fr.keep(st, {"act": "change", "keep": [x], "avoid": [], "text": ""})
    assert len(st["talk_read"]["keep"]) <= 6


def test_time_only_comparison_points_to_the_package():
    got, how = fr.validate(
        _ok(act="compare", pair=["현미", "백미"], say="현미는 오래 불려야 해요. 백미는 짧게 불려도 돼요."),
        "현미랑 백미 불리는 시간 달라?",
    )
    assert how == "compare" and "포장" in fr.compare_md(got)


def test_loosened_wish_is_gone(sqlite_db):
    w = _world(sqlite_db, PORK)
    w.ask(PORK_SAY)
    r = w.ask("국내산 아니어도 괜찮으니까 다시 볼래")
    st = _state(w)
    assert st["talk_read"]["keep"] == ["냉장"] and st["want_food"]["marks"] == ["냉장"]
    assert "냉장 삼겹살 스페인산 500g" in _titles(r)


def test_allowing_a_taste_is_not_wanting_it(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야근", avoid=["단 것"], kinds=["어묵", "유과"]))
    w.ask("야근하면서 먹을 거요 단 것 말고")
    r = w.ask("단맛은 조금 있어도 돼")
    assert r["queries"] == ["어묵"] and not _state(w)["talk_read"].get("avoid")


@pytest.mark.parametrize("say", ["전부 해서 이만 원 선에서", "총 이만원 밑으로", "총액 2만원 안으로"])
def test_budget_only_goes_on_with_the_chosen_food(sqlite_db, say):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야근", kinds=["김말이튀김", "어묵"]))
    w.ask("야근하면서 먹을 거요")
    assert _state(w)["want_food"]["food"] == "어묵"  # 상품이 있던 종류가 남는다
    r = w.ask(say)
    assert r["queries"] == ["어묵"] and r["items"]
    assert len(w.asked) == 1 and "2만원" in _state(w)["buy_conds"]["budget"]


@pytest.mark.parametrize("say", ["왜 이리 비싸요?", "단가도 싼 거예요?", "양이 너무 많네요"])
def test_price_talk_about_shown_products_is_not_taken(sqlite_db, say):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야근", kinds=["어묵"]))
    w.ask("야근하면서 먹을 거요")
    assert not fr.worth(say, _state(w))
    assert fr.worth("다크초콜릿은 왜 밀크초콜릿보다 쓴 거야", _state(w))


# ── 두 번째로 잰 뒤 고친 것 (받은 것은 실패 종류뿐, 문장은 새로 지음) ──────────────────────────────────────────────


@pytest.mark.parametrize("say", ["아 그냥 다 취소요", "처음부터 다시 할게요", "말한 거 전부 없던 걸로 해줘"])
def test_wiping_everything_drops_the_budget_too(sqlite_db, say):
    w = _world(sqlite_db, PORK)
    w.ask(PORK_SAY + " 3만 원 이하")
    r = w.ask(say)
    st = _state(w)
    assert not r["queries"] and "모두 지웠어요" in r["text"]
    assert not st.get("talk_read") and not (st.get("buy_conds") or {}).get("budget")


def test_wiping_then_a_new_food(sqlite_db):
    w = _world(sqlite_db, PORK, _ok(act="find", kinds=["어묵"], named=True))
    w.ask(PORK_SAY + " 3만 원 이하")
    r = w.ask("다 취소하고 어묵 찾아줘")
    st = _state(w)
    assert r["queries"] == ["어묵"] and not st["buy_conds"].get("budget")
    assert not (st.get("talk_read") or {}).get("place") and not (st.get("talk_read") or {}).get("keep")


@pytest.mark.parametrize("say", ["주문 다 취소해 줘", "예산은 다 취소하고", "방금 말한 거 다 취소"])
def test_other_cancels_are_not_a_wipe(say):
    assert fr.wiped({"talk_read": {"keep": ["냉장"]}}, say) is None


def test_meat_to_fruit_leaves_meat_conditions(sqlite_db):
    w = _world(sqlite_db, PORK, _ok(act="change", kinds=["사과"], named=True))
    w.ask(PORK_SAY + " 3만 원 이하")
    w.ask("삼겹살 말고 사과로 볼래요")
    st = _state(w)
    assert st["want_food"]["food"] == "사과"
    assert not st["talk_read"].get("keep") and not st["buy_conds"].get("budget")


def test_answer_says_what_the_title_really_shows():
    st = {"talk_read": {"keep": ["냉장", "1.5kg"]}, "buy_conds": {"budget": "2만원 이하", "with_ship": True}}
    yes = ft.seen_md(st, {"title": "냉장 삼겹살 500g", "price": 9000})
    assert "**냉장** 표기가 있어요" in yes and "**3개**" in yes and "27,000원" in yes and "11,000원" in yes
    no = ft.seen_md(st, {"title": "한돈 삼겹살 1.5kg", "price": 9000, "shipping_fee": 0})
    assert "확인되지 않아요" in no and "표기가 있어요" not in no and "배송비" not in no


def test_storage_must_be_written_to_come_first():
    ft.WANT.set((ft.of("냉장"),))
    try:
        got = ft.mark(_cards("한돈 삼겹살 500g", "냉장 삼겹살 500g", "냉동 삼겹살 500g"))
        assert [bool(c.get("off_ask")) for c in got] == [True, False, True]
    finally:
        ft.WANT.set(())


def test_glued_storage_word_is_split():
    got, _ = fr.validate(_ok(act="find", kinds=["냉장삼겹살"], named=True), "냉장삼겹살 두툼한 거 있을까")
    assert got["kinds"] == ["삼겹살"] and "냉장" in got["keep"] and got["named"]
    from app.services.commerce import as_asked

    assert as_asked.reader("냉장삼겹살", "냉장삼겹살 추천해줘")("냉동 삼겹살 1kg")


@pytest.mark.parametrize(("row", "title", "ok"), [("1.5cm 두께", "삼겹살 15mm 구이용", True), ("5mm", "대패 0.5cm", True), ("1cm", "삼겹살 11cm", False)])  # fmt: skip
def test_thickness_numbers(row, title, ok):
    assert bool(re.search(ft.of(row).need, title)) is ok


def test_the_food_asked_for_is_not_a_refusal():
    got, _ = fr.validate(
        _ok(act="find", avoid=["어묵", "당면"], kinds=["어묵"], named=True), "어묵인데 당면 없는 걸로 있나요"
    )
    assert got["avoid"] == ["당면"] and got["kinds"] == ["어묵"]
    got, _ = fr.validate(
        _ok(act="change", avoid=["어묵"], kinds=["유과"]), "어묵은 빼고 다른 거", {"want_food": {"food": "어묵"}}
    )
    assert got["avoid"] == ["어묵"]


def test_one_product_is_put_away_not_its_kind(sqlite_db):
    w = _world(
        sqlite_db,
        _ok(act="find", new=True, place="야근", kinds=["어묵"]),
        _ok(act="change", avoid=["모둠 어묵"]),
    )
    r = w.ask("야근하면서 먹을 거요")
    assert "모둠 어묵 2kg 대용량" in _titles(r)
    r = w.ask("그 모둠 어묵은 하나만 빼줘요")
    st = _state(w)
    assert _titles(r) == ["사각 어묵 400g"], r
    assert st["talk_read"]["hide"] == ["모둠 어묵 2kg 대용량"] and not st["talk_read"].get("avoid")


def test_sums_have_no_empty_pack_line():
    got, _ = fr.validate(_ok(act="calc", count="4*3", pack=1, pack_won=2500), "넷이서 세 개씩, 하나에 2500원")
    md = fr.calc_md(got)
    assert "묶음" not in md and "30,000원" in md
    assert "금액" in fr.lacking(_ok(act="calc", count="4*3"), "넷이서 세 개씩, 하나에 2500원", {})


def test_unknown_things_are_not_explained():
    got, how = fr.validate(_ok(act="explain", say=""), "무슨무슨이라는 품종은 뭐야")
    assert how == "explain" and "정확히 알지 못해서" in fr.explain_md(got, {})


# ── 세 번째로 잰 뒤 고친 것 ─────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("say", "want"),
    [
        ("부사 말고 감홍으로 볼래", "감홍 사과"),
        ("설향 있어요?", "설향 딸기"),
        ("호박고구마로 바꿔줘", "호박고구마"),
        ("감홍은 별로", None),
        ("추청하는 가게", None),
    ],
)
def test_named_variety(say, want):
    assert fr.variety(say) == want


def test_said_variety_is_not_swapped_by_ai(sqlite_db):
    w = _world(
        sqlite_db, _ok(act="find", kinds=["사과"], named=True, keep=["낱개"]), _ok(act="change", kinds=["홍로 사과"])
    )
    w.ask("아침마다 하나씩 먹을 사과인데 낱개로 된 게 좋아요")
    w.ask("부사 말고 감홍으로 볼래")
    st = _state(w)
    assert st["want_food"]["food"] == "감홍 사과" and st["talk_read"]["named"]


def test_food_asked_for_is_not_barred_by_rules():
    st = {"buy_conds": {"out": ["삼겹살"]}, "want_food": {"food": "삼겹살"}}
    got, _ = fr.validate(_ok(act="change", avoid=["삼겹살"], kinds=["삼겹살"]), "삼겹살 양념 빼고 볼게", st)
    assert fr.keep(st, got)["buy_conds"].get("out") == [] and got["kinds"] == ["삼겹살"]
    got, _ = fr.validate(_ok(act="change", avoid=["삼겹살"], kinds=["어묵"]), "삼겹살이랑 유과는 빼고 볼게", st)
    assert fr.keep(st, got)["buy_conds"]["out"] == ["삼겹살"]


def test_coming_back_keeps_the_wishes(sqlite_db):
    w = _world(
        sqlite_db,
        PORK,
        _ok(act="find", kinds=["상추"], named=True),
        _ok(act="find", kinds=["삼겹살"], named=True, drop=["냉장"]),
    )
    w.ask(PORK_SAY)
    w.ask("같이 싸 먹게 상추도 좀 있어야겠네요 상추 찾아줘")
    w.ask("역시 냉장 삼겹살부터 다시 정해야겠어요")
    assert set(_state(w)["talk_read"]["keep"]) == {"냉장", "국내산"}


def test_history_keeps_the_first_food():
    from app.services.chat import cond_change

    st = {"want_food": {"food": "삼겹살"}, "buy_conds": {"budget": "3만원 이하"}}
    st = cond_change.record(st, "shopping")
    for n in range(20):
        st = cond_change.record(
            dict(st, want_food={"food": "상추"}, buy_conds={"budget": f"{n + 1}천원 이하"}), "shopping"
        )
    assert len(st["cond_hist"]) <= cond_change.HIST_MAX
    assert cond_change.find_back(st, "삼겹살")["conds"]["budget"] == "3만원 이하"


def test_budget_change_is_not_a_sum():
    st = {"want_food": {"food": "어묵"}, "talk_read": {"calc": {"count": "4*3", "count_unit": "개"}}}
    out = _ok(act="calc", count="4*3", cap_won=20000)
    assert fr.validate(out, "예산은 이만 원으로 올릴게요", st)[1] == "change"
    assert fr.validate(out, "이만 원까지면 하나에 얼마야", st)[1] == "calc"


def test_explanation_is_not_left_out():
    say = "국물용이랑 볶음용 어묵 차이 알려주고 하나 골라줘"
    assert "설명" in fr.lacking(_ok(act="find", kinds=["어묵"], named=True), say, {})
    text = "국물용은 도톰하고 볶음용은 얇은 편이에요."
    got, _ = fr.validate(_ok(act="find", kinds=["어묵"], named=True, say=text), say, {})
    assert text in fr.find_lead({}, got, ["어묵"])


def test_budget_only_after_nothing_was_found(sqlite_db):
    w = _world(sqlite_db, _ok(act="find", new=True, place="야근", kinds=["김말이튀김", "초코머핀"]))
    w.ask("야근하면서 먹을 거요")
    r = w.ask("총 만팔천원 밑으로")
    assert r["stage"] == "shopping" and r["queries"] and len(w.asked) == 1


# ── 예산 안에 드는 상품이 없을 때 (2026-12-24 맥에서 실제 상품으로 확인하다 찾음) ────────────────────────────────

BEEF = [
    _cp("한우 국거리 1등급 1kg", 99700, 1),
    _cp("한우 사태 국거리 600g", 45900, 2),
    _cp("한우 국거리 500g", 38900, 3),
]


FIVE = _ok(act="find", new=True, cap=50000, kinds=["한우 국거리"], named=True)


def _beef(db, items, *outs):
    w = _world(db, *outs)
    w.s.shopping = lambda query, priority, session_id: {
        "items": [dict(i) for i in items],
        "recommendation_path": "canonical_provider",
    }
    return w


def test_nothing_in_budget_is_not_recommended(sqlite_db):
    """'2만원으로 줄여줘'에 99,700원짜리가 1번 추천으로 나왔다 — 없다고 말하고 값이 가까운 것만 참고로."""
    w = _beef(sqlite_db, BEEF, FIVE, _ok(act="change", cap=20000, kinds=["한우 국거리"]))
    w.ask("한우 국거리 5만원 이하 추천해줘")
    raw = w.s.handle(w.sid, message="예산 2만원으로 줄여줘")
    lists = [b["data"] for b in raw["blocks"] if b["type"] == "product_list"]
    text = md(raw)
    assert "2만원 이하" in text and "찾지 못했어요" in text
    assert [[x["price"] for x in d["items"]] for d in lists] == [[38900, 45900]]
    assert "참고용" in lists[0]["title"] and "비교했어요" not in text


def test_lowered_budget_shows_what_fits(sqlite_db):
    w = _beef(
        sqlite_db,
        [*BEEF, _cp("한우 양지 국거리 300g", 19800, 4), _cp("한우 국거리 320g", 21500, 5)],
        FIVE,
        _ok(act="change", cap=20000, kinds=["한우 국거리"]),
    )
    w.ask("한우 국거리 5만원 이하 추천해줘")
    r = w.ask("예산 2만원으로 줄여줘")
    assert _titles(r)[0] == "한우 양지 국거리 300g" and "찾지 못했어요" not in r["text"]
    assert _state(w)["buy_conds"]["budget"] == "2만원 이하"  # '정도'가 아니라 21,500원은 예산 밖이다
    assert "한우 국거리 320g" not in _titles(r)


@pytest.mark.parametrize(
    "say, label",
    [
        ("예산 2만원으로 줄여줘", "2만원 이하"),
        ("예산 2만원 정도로 줄여줘", "2만원 정도"),
        ("2만원짜리로", "2만원 정도"),
    ],
)
def test_lowering_is_a_limit_unless_about(say, label):
    assert fr.firm_cap({"buy_conds": {"budget": "2만원 정도"}}, say)["buy_conds"]["budget"] == label


def test_cheapest_first_when_nothing_fits_the_budget(sqlite_db):
    """규칙이 답하는 첫 문장도 '가격이 낮은 순'이라고 했으면 그 순서여야 한다."""
    r = _beef(sqlite_db, BEEF).ask("한우 국거리 2만원 이하 추천해줘")
    prices = [x["price"] for x in r["items"]]
    assert "가격이 낮은 순" in r["text"] and prices == sorted(prices)


@pytest.mark.parametrize(
    "kind, say, name",
    [
        ("한우", "한우 국거리 5만원 이하 추천해줘", "한우 국거리"),
        ("한우", "국거리용 한우 좀 찾아줘", "한우 국거리용"),
        ("한우", "한우 선물세트 말고 그냥 한우", "한우"),
        ("한우", "한우 추천해줘", "한우"),
        ("한우 양지", "한우 국거리 추천해줘", "한우 양지"),
        ("돼지고기", "돼지고기 앞다리살로 보여줘", "돼지고기 앞다리살"),
    ],
)
def test_use_said_next_to_the_food_is_searched_too(kind, say, name):
    assert fr.whole_name(kind, say) == name


APPLES = [_cp("부사 사과 2kg", 15900, 1), _cp("청송 꿀사과 5kg", 32900, 2), _cp("감홍 사과 3kg", 35900, 3)]


def test_named_variety_comes_first(sqlite_db):
    r = _beef(sqlite_db, APPLES).ask("감홍 사과 추천해줘")
    assert _titles(r)[0] == "감홍 사과 3kg"


def test_missing_variety_is_told(sqlite_db):
    r = _beef(sqlite_db, APPLES[:2]).ask("감홍 사과 추천해줘")
    assert "'감홍'" in r["text"] and "이번 검색에 없었어요" in r["text"]


def test_food_seen_before_the_last_one_comes_back(sqlite_db):
    """샤인머스캣을 본 뒤 '아까 사과 다시 보여줘'에 사과가 없었다고 답했다."""
    w = _world(sqlite_db)
    w.s.first_reader = None
    grapes = [_cp("샤인머스캣 500g", 3790, 11), _cp("샤인머스캣 2kg", 13790, 12)]
    w.s.shopping = lambda query, priority, session_id: {
        "items": [dict(i) for i in (grapes if "샤인" in query else APPLES)],
        "recommendation_path": "canonical_provider",
    }
    w.ask("감홍 사과 추천해줘")
    assert _titles(w.ask("샤인머스캣 추천해줘"))[0].startswith("샤인머스캣")
    r = w.ask("아까 사과 다시 보여줘")
    assert _titles(r)[0] == "감홍 사과 3kg" and "없어요" not in r["text"]
    assert _state(w)["last_items"][0]["title"] == "감홍 사과 3kg"  # 이어서 '1번'이라고 하면 사과다


GIFTS = [_cp("황금향 선물세트 3kg", 34900, 1), _cp("곶감 선물세트 30구", 22500, 2), _cp("사과 소과 1kg", 6180, 3)]


@pytest.mark.parametrize("reader", [True, False])
@pytest.mark.parametrize("say", ["3만원으로 줄여줘", "예산 삼만원으로 낮춰줄래"])
def test_gift_set_stays_when_the_budget_moves(sqlite_db, reader, say):
    """'과일 선물세트'를 보던 중 예산만 줄였는데 낱개 과일을 새로 찾았다 — 보던 선물세트에서 다시 고른다."""
    w = _beef(sqlite_db, GIFTS, *[_ok(act="change", cap=30000, kinds=["과일"])] * 2)
    if not reader:
        w.s.first_reader = None
    w.ask("과일 선물세트 5만원 이하 추천해줘")
    r = w.ask(say)
    assert _titles(r) == ["곶감 선물세트 30구"], r["text"]


def test_use_with_a_verb_is_read_too():
    assert fr.whole_name("한우", "국거리로 쓸 한우 추천해줘") == "한우 국거리"


SNACKS = [_cp("천하장사 간식 소시지 50개", 10270, 1), _cp("간식 모둠 세트 100개", 28800, 2)]


@pytest.mark.parametrize("reader", [True, False])
@pytest.mark.parametrize("first", ["간식 추천해줘", "간식 5만원 이하 추천해줘"])
def test_wide_food_is_kept_when_the_budget_moves(sqlite_db, reader, first):
    """'간식 추천해줘' 뒤 '만원으로 줄여줘'에 어떤 종류가 좋은지 다시 물었다."""
    for items, title in ((SNACKS, None), ([*SNACKS, _cp("미니약과 간식 500g", 6900, 3)], "미니약과 간식 500g")):
        w = _beef(sqlite_db, items, *[_ok(act="change", cap=10000, kinds=[])] * 2)
        if not reader:
            w.s.first_reader = None
        w.ask(first)
        r = w.ask("만원으로 줄여줘")
        assert _state(w)["buy_conds"]["budget"] == "1만원 이하"
        if title:
            assert _titles(r) == [title]
        else:  # 맞는 것이 없으면 간식 가운데 없다고 말하고, 값이 가까운 것은 참고로만
            assert not r["items"] and "간식" in r["text"] and "찾지 못했어요" in r["text"]
