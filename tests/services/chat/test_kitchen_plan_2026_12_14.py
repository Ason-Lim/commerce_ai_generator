"""2026-12-14 2단계 시작(계획) · 1단계 상태 규칙 보완 — GPT 검토 '기억을 잘 저장하는 것과 그 기억으로 올바르게 답하는 것의 연결'.
시험마다 ① 읽은 것 → ② 기억 → ③ 계획(목적·대상·질문·금지) → ④ 지금 경로를 함께 본다."""

import pytest

from app.services.kitchen import extract, memory
from app.services.kitchen import plan as kplan
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat  # noqa: F401
from tests.services.chat.test_octopus_shop_2026_12_14 import muneo_svc  # noqa: F401


def _run(texts, mem=None):
    st = {"kitchen": mem} if mem else {}
    plan = None
    for t in texts:
        r = extract.read(t, st)
        mem, _ = memory.apply(st.get("kitchen"), r)
        plan = kplan.make(r, mem)
        st = {"kitchen": mem}
    return mem, plan


# ── 1단계 상태 규칙 보완 ─────────────────────────────
def test_unknown_is_released_by_new_info():
    mem, _ = memory.apply(None, {"dish": "문어무국", "unknown": ["servings"]})
    assert not memory.may_ask(mem, "servings")
    mem, _ = memory.apply(mem, {"dish": "문어무국", "servings": 2})
    sess = mem["sessions"]["문어무국"]
    assert "unknown" not in sess and sess["q"]["servings"] == "answered"


def test_declined_only_blocks_that_question():
    mem = memory.mark_asked(memory.apply(None, {"dish": "해물파전"})[0], "answer:sizzle")
    mem, _ = memory.apply(mem, {"dish": "해물파전", "declined": True})
    assert not memory.may_ask(mem, "answer:sizzle") and memory.may_ask(mem, "stage")  # 다른 질문은 막지 않음
    assert mem["sessions"]["해물파전"]["q"] == {"answer:sizzle": "declined"}


def test_unknown_and_declined_are_kept_apart():
    mem, _ = memory.apply(None, {"dish": "해물파전", "unknown": ["weight"]})
    mem = memory.mark_asked(mem, "stage")
    mem, _ = memory.apply(mem, {"dish": "해물파전", "declined": True})
    q = mem["sessions"]["해물파전"]["q"]
    assert q == {"weight": "unknown", "stage": "declined"}


def test_tried_keeps_situation():
    mem, _ = _run(["해물파전 다 구웠는데 처음부터 눅눅해", "다시 구웠는데 겉만 딱딱해졌어"])
    t = mem["sessions"]["해물파전"]["tried"][0]
    assert t["action"] == "recook" and t["result"] == "hard_outside"
    assert t["at"] == {"stage": "done", "symptoms": ["soggy_start"]}


def test_once_exclude_is_not_personal_avoid():
    mem, _ = _run(["해물파전 준비할래", "이번에는 대파 빼 줘"])
    assert "person" not in mem


# ── 2단계 계획 ─────────────────────────────────────
@pytest.mark.parametrize(
    "texts,purpose,ask",
    [
        (["해물파전을 했는데 처음부터 눅눅해."], "consult", "stage"),
        (["해물파전 다 구웠는데 처음부터 눅눅해"], "consult", None),  # 이미 말한 단계는 묻지 않음
        (["해물파전을 했는데 처음부터 눅눅해.", "구웠는지는 잘 몰라"], "consult", None),  # 모른다고 한 칸
        (["주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘"], "prep_plan", "servings"),
        (["내일 저녁 김치찌개 3인분 끓이려는데 레시피랑 장 볼 거 알려줘"], "prep_plan", None),
        (["부족한 재료 상품 보여줘"], "product_search", None),
        (["삶은 문어 추천해 줘"], "product_search", None),
        (["부족한 재료만 다시 정리해 줘"], "shortage_list", None),
        (["지금 조건 정리해 줘"], "summary", None),
        (["가루를 바꾸거나 재료를 더 넣고 싶지는 않아."], "consult", None),
    ],
)
def test_plan_purpose_and_question(texts, purpose, ask):
    _, p = _run(texts, {"active": "해물파전", "sessions": {}})
    assert p["purpose"] == purpose and p["ask"] == ask, p


def test_plan_targets_and_forbids():
    _, p = _run(["부족한 재료 상품 보여줘"], {"active": "문어무국", "sessions": {}})
    assert p["targets"] == ["@shortage"] and "treat_unknown_as_none" in p["forbid"]
    _, p = _run(["삶은 문어 추천해 줘"], {"active": "문어무국", "sessions": {}})
    assert p["targets"] == ["삶은 문어"]
    _, p = _run(
        ["해물파전 다 구웠는데 눅눅해", "가루를 바꾸거나 재료를 더 넣고 싶지는 않아.", "다시 구웠는데 더 눅눅해졌어"]
    )
    assert {"change_flour", "add_ingredient", "product_search"} <= set(p["forbid"]) and p["avoid_tries"] == ["recook"]


def test_octopus_sequence_plan_matches_route(muneo_svc):  # noqa: F811
    """대표 연속 시험(GPT 권장): 차례마다 계획 목적과 실제 경로가 어긋나지 않는다."""
    svc, _ = muneo_svc
    sid = None
    for text, purpose in [
        ("주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘", "prep_plan"),
        ("부족한 재료 상품 보여줘", "product_search"),
        ("삶은 문어 추천해 줘", "product_search"),
        ("부족한 재료만 다시 정리해 줘", "shortage_list"),
    ]:
        r = svc.handle(sid, message=text)
        sid = r["session_id"]
        if text.startswith("주말"):
            svc.handle(sid, message="2인분")
            svc.handle(sid, message="삶은 문어 없어요")
            continue
        p = svc._load(sid)[0]["kitchen_last"]["plan"]
        assert p["purpose"] == purpose and kplan.aligned(p, r["stage"]) is True, (text, p, r["stage"])
