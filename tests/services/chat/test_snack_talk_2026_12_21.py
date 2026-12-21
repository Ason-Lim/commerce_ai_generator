"""2026-12-21 사용자 시험 ①~⑥ · 기본 연속 대화 36차례 · '잼과 스프레드 차이점' — 낱말 단위 시험.

대화 전체는 tests/dialog_eval/regression/{c_scenarios_1_6, d_basic_flow_36, e_food_compare}.yaml 이 본다.
"""

from __future__ import annotations

import pytest

from app.services.chat import food_compare, snack_find, snack_talk, taste_pref, trend_snack
from app.services.chat import service as svc
from app.services.direct_buy import items as db_items


# ── 첫 문장에 예산·말투가 섞여도 맛으로 찾기 (①·②·④·⑤·⑥ 첫 줄) ──────────────────────────────────────────────
@pytest.mark.parametrize(
    "text",
    [
        "달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.",
        "달콤하고 쫀득한 간식 배송비 포함 만 원 이하로 추천해 줘.",
        "존맛탱 간식 찾자. 달달 쫀득한 걸루.",
    ],
)
def test_first_sentence_is_taste_find(text):
    got = snack_find.read(text)
    assert got and set(got["taste"]["want"]) == {"sweet", "chewy"}


def test_budget_words_are_not_food_names():
    assert not snack_find.named("달고 쫀득한 간식, 배송비까지 만 원 이하로 찾아줘.")
    assert snack_find.named("달콤한 고구마 간식 추천해줘")


@pytest.mark.parametrize(
    ("text", "cap"),
    [("예산만 만이천 원으로 올릴게.", 12000), ("택배비까지 마넌 컷.", 10000), ("배송비까지 만 원 안으로.", 10000)],
)
def test_cap(text, cap):
    assert trend_snack.follow(text)["cap"] == cap


def test_slang_dislike():
    assert taste_pref.read("느끼한건 좀 시러.") == {"avoid": ["greasy"]}


# ── 조건 일부만 바꾸기 (②·기본 8~17) ───────────────────────────────────────────────────────────────────────
def test_exclude_and_restore_kind():
    c = snack_talk.apply({"want": ["sweet", "chewy"]}, snack_talk.follow("떡은 빼 줘."))
    assert c["no"] == ["떡"] and snack_talk.kind_hit("인절미", c["no"]) == "떡"
    assert snack_talk.kind_hit("떡볶이", c["no"]) is None
    c = snack_talk.apply(c, snack_talk.follow("떡도 조금은 괜찮아. 너무 끈적이지 않는 걸로."))
    assert "no" not in c


def test_texture_loosened_not_added():
    got = trend_snack.follow("쫀득함은 꼭 아니어도 돼. 바삭한 것도 괜찮아.")
    c = snack_talk.apply(taste_pref.merge({"want": ["sweet", "chewy"]}, got["taste"] if "taste" in got else {}), got)
    assert c["want"] == ["sweet"] and set(c["loose"]) == {"chewy", "crispy"}
    assert taste_pref.verdict("딸기 머랭 쿠키", c)[0] == "ok"  # 달콤 + (쫀득 또는 바삭)


def test_cream_allowed_but_greasy_still_avoided():
    t = "크림은 조금 들어가도 괜찮아. 너무 느끼하지만 않으면 돼."
    got = trend_snack.follow(t)
    c = snack_talk.apply(taste_pref.merge({"want": ["sweet"], "avoid": ["greasy"]}, got.get("taste") or {}), got)
    assert c["avoid"] == ["greasy"] and c["allow"] == ["크림"]
    assert taste_pref.verdict("딸기 크림 찹쌀떡", c)[0] != "avoid"
    assert taste_pref.verdict("버터 쿠키", c)[0] == "avoid"


def test_sticky_avoid_keeps_chewy():
    got = taste_pref.read("쫀득한 건 좋은데 이에 너무 달라붙는 건 싫어.")
    assert got == {"want": ["chewy"], "avoid": ["sticky"]}


def test_changes_lists_only_what_changed():
    old = {"want": ["sweet", "chewy"], "cap": 10000}
    new = {"want": ["sweet"], "loose": ["chewy", "crispy"], "cap": 10000, "no": ["떡"]}
    rows = snack_talk.changes(old, new)
    assert any("떡" in r for r in rows) and any("바삭" in r for r in rows) and not any("예산" in r for r in rows)
    assert "배송비 포함 1만 원 이하" in snack_talk.same(old, new)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("단맛이랑 예산은 그대로야.", "keep"),
        ("지금 뭐가 바뀌었는지 알려줘.", "changed"),
        ("방금 바뀐 조건만 알려줘.", "changed_last"),
        ("쫀득하다는 건 어디서 확인했어?", "evidence"),
        ("지금 후보가 완제품인 근거도 알려줘.", "form"),
        ("가격 낮은 순으로 다시 정렬해 줘.", "sort"),
        ("이번 건 별로야. 아까 목록으로 돌아가 줘.", "back"),
        ("오늘은 안 살게. 후보는 남겨 줘.", "hold"),
        ("지금은 추가로 찾지 마.", "stop"),
        ("지금 조건으로도 맞는지 다시 점검해 줘.", "recheck"),
        ("지금 예산을 넘는 건 빼고, 나머지만 보여줘.", "over"),
        ("그럼 지금 조건에 맞춰 두 개만 골라줘.", "pick2"),
        ("왜 이 후보들을 골랐어?", "why"),
        ("이건 좀 센데?", "strong"),
        ("가격 말한 거야. 맛이 세다는 뜻은 아니고.", "price_meant"),
        ("포장 개수만 다른 같은 상품은 말고.", "same_pack"),
        ("이제 가격이랑 배송비는 다시 확인해 줘.", "fresh"),
        ("없으면 오늘은 여기까지만 할게.", "end"),
        ("첫 번째 상품은 왜 골랐어?", None),  # 카드 질문이 받는다
        ("아까 추천과 뭐가 달라?", None),  # trend_snack.talk 의 diff
        ("달달하고 쫀득한 거", None),
    ],
)
def test_talk_kinds(text, kind):
    assert snack_talk.talk(text) == kind


# ── 이름을 댄 간식 + 바로 먹기 (③) ────────────────────────────────────────────────────────────────────────────
def test_named_snack_only_with_ready():
    assert snack_find.named_snack("바로 먹을 수 있는 쫀득쿠키 찾아줘.") == "쫀득쿠키"
    assert snack_find.named_snack("두바이쫀득쿠키 추천해줘") is None  # 이름 속 '쫀득'은 조건이 아니다
    assert snack_find.named_snack("바삭한 과자 추천해 줘") is None


def test_material_titles_are_not_ready():
    assert not trend_snack.ready_title("누피 피스타치오 스프레드 300g 두쫀쿠 쫀득쿠키", "쫀득쿠키")
    assert not trend_snack.ready_title("쫀득쿠키 만들기 키트", "쫀득쿠키")
    assert trend_snack.ready_title("두바이 쫀득쿠키 6개입", "쫀득쿠키")


# ── 식품 개념 비교 ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(
    ("text", "ab"),
    [
        ("잼과 스프레드 차이점이 무언가요?", ("잼", "스프레드")),
        ("잼이 스프레드에 포함되는 거야?", ("잼", "스프레드")),
        ("버터랑 마가린 차이가 뭐야?", ("버터", "마가린")),
        ("땅콩버터는 버터랑 다른 거야?", ("땅콩버터", "버터")),
    ],
)
def test_compare_read(text, ab):
    got = food_compare.read(text)
    assert got and (got["a"], got["b"]) == ab


@pytest.mark.parametrize("text", ["딸기잼 추천해줘", "잼 만드는 법", "스프레드 보여줘", "꿀떡이랑 약과 사고 싶어"])
def test_not_compare(text):
    assert food_compare.read(text) is None


def test_compare_answer_has_no_made_up_numbers():
    md, _chips = food_compare.concept_md("잼", "스프레드")
    assert "한 종류" in md and not any(ch.isdigit() for ch in md)
    assert "단정" in food_compare.sub_md({"a": "잼", "b": "스프레드"})


def test_compare_follow():
    cmp = {"a": "잼", "b": "스프레드"}
    assert food_compare.follow("그럼 스프레드가 덜 달아?", cmp)["kind"] == "sugar"
    got = food_compare.follow("피스타치오 스프레드 얘기야.", cmp)
    assert got["kind"] == "narrow" and got["detail"] == "피스타치오 스프레드"
    assert food_compare.follow("쿠키 속에 넣으려고.", cmp)["use"] == "쿠키 속재료"
    assert food_compare.follow("잼이랑 같은 양 넣으면 돼?", cmp)["kind"] == "sub"
    assert food_compare.follow("잼병 말고 먹는 제품만.", cmp)["kind"] == "container"
    assert food_compare.follow("그러면 조건 맞는 상품 찾아줘.", cmp)["kind"] == "find"


def test_and_josa():
    assert svc._and_josa("잼과") == "잼"
    assert svc._and_josa("약과") == "약과" and svc._and_josa("사과") == "사과"


def test_overseas_jar_is_not_food():
    jam = db_items.by_key("jam")
    assert "jar" not in jam.query
    assert db_items.relevant(jam, "Bonne Maman Strawberry Preserves 13oz")
    assert not db_items.relevant(jam, "Kilner Jam Jar 0.4L")
    assert not db_items.relevant(jam, "Glass Jam Jars with Lids")
    assert not db_items.relevant(jam, "Mason Jars 12oz with lids")
