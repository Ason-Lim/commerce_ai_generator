"""2026-12-14 조리 대화 4단계 구조 1단계 — 지난 PDF 대화(12-11~12-14)를 그대로 돌려 매 차례 ① 읽은 것 ② 기억 변화를 본다.
답은 지금 경로가 만든다(겉 동작 그대로). 이 표가 2단계(계획·지식 카드)로 옮길 때의 기준선이다.

표 보기: KITCHEN_TABLE=/tmp/kitchen.md uv run pytest tests/services/chat/test_kitchen_trace_2026_12_14.py -q
"""

from __future__ import annotations

import json
import os

import pytest

from app.services.kitchen import extract, memory
from app.services.kitchen import plan as kplan
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401

# (이름, [(손님 말, 기대 — 읽기 칸의 부분 일치)])
SCENARIOS = [
    ("PDF 12-14 해물파전 조건·이력", [
        ("해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.",
         {"dish": "해물파전", "symptoms": ["soggy_center", "soggy_start"]}),
        ("이미 다 구웠어. 지금 먹으려고 해.", {"dish": "해물파전", "stage": "done"}),
        ("가루를 바꾸거나 재료를 더 넣고 싶지는 않아.", {"cond": {"keep_flour": True, "no_add": True}}),
        ("오징어, 부침가루로 반죽을 만들고, 식용유로 팬에 넉넉하게 두르고 만들었어", {"history": {"oil": "plenty"}}),
        ("지금 조건 정리해 줘", {"requests": ["summary"]}),
    ]),
    ("PDF 12-14 국으로 바꿈", [
        ("해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해.", {"dish": "해물파전"}),
        ("마른오징어무국을 만들었는데 눅눅해", {"dish": "마른오징어무국", "switch": True, "symptoms": ["vague_soggy"]}),
        ("무가 너무 물러졌다는 뜻이야.", {"dish": "마른오징어무국", "symptoms": ["mushy_radish"]}),
        ("이미 다 끓였어.", {"stage": "done"}),
    ]),
    ("PDF 12-14 단계 버튼", [
        ("해물파전 다 구웠는데 처음부터 눅눅해", {"stage": "done", "symptoms": ["soggy_start"]}),
        ("다음에 잘 만들고 싶어", {"stage": "next"}),
    ]),
    ("PDF 12-14 정정", [
        ("해물파전을 했는데 처음부터 눅눅해.", {"dish": "해물파전", "symptoms": ["soggy_start"]}),
        ("팬에 반죽을 넣자마자 바로 지글지글했어", {"answers": {"sizzle": "sizzled"}}),
        ("아까 잘못 말했어. 반죽을 넣고 한동안 조용했어.", {"correction": True, "answers": {"sizzle": "quiet"}}),
    ]),
    ("PDF 12-13 준비 재료", [
        ("해물파전 2인분 준비할래.", {"dish": "해물파전"}),
        ("쪽파랑 식용유는 집에 있어.", {"inventory": [["have", ["쪽파", "식용유"], None]]}),
        ("쪽파 사실 집에 없어.", {"inventory": [["unhave", ["쪽파"], None]]}),
        ("오징어는 집에 없어. 그렇지만 아직 상품은 고르지 마.", {"prohibits": ["search"]}),
        ("새우는 빼 줘.", {"inventory": [["exclude", ["새우"], None]]}),
        ("달걀은 선택 재료야? 안 넣어도 돼?", {"questions": [["optional", "달걀"]]}),
    ]),
    ("PDF 12-11 국 상담", [
        ("된장찌개 국물이 싱거워", {"dish": "된장찌개", "symptoms": ["bland"]}),
        ("소금은 이미 넣었어. 짠맛은 나는데 맛이 없어", {"tried": ["salt"]}),
        ("물 넣으면 너무 묽어질 것 같아", {"cond": {"keep_thick": True}}),
    ]),
    ("PDF 12-14 문어무국 계획", [
        ("주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘",
         {"dish": "문어무국", "stage": "plan", "when": "주말", "pace": "여유 있게", "requests": ["recipe", "buy_list"]}),
        ("2인분", {"servings": 2}),
    ]),
    ("PDF 12-11 검색 부탁", [
        ("된장찌개 짜지 않은 된장 추천해 줘", {"requests": ["search"]}),
    ]),
]

# 2026-12-14 GPT 설계 '구현 완료 기준': PDF 문장 그대로 + 표현·요리를 바꾼 말 — 읽기만 본다 (요리 기억은 ctx 로 줌)
VARIANTS = [
    # (검증 유형, 지금 요리, 손님 말, 기대)
    ("복합 요청", None, "이번 주말 손님 오는데 해물파전 만들 거야. 레시피랑 장 볼 거 정리해 줘",
     {"dish": "해물파전", "stage": "plan", "when": "이번 주말", "requests": ["recipe", "buy_list"]}),
    ("복합 요청", None, "내일 저녁 김치찌개 끓이려는데 필요한 재료랑 레시피 알려줄래?",
     {"dish": "김치찌개", "stage": "plan", "when": "내일 저녁", "requests": ["recipe", "buy_list"]}),
    ("부정 범위", "해물파전", "가루는 안 바꾸고 다른 재료도 추가하기 싫어", {"cond": {"keep_flour": True, "no_add": True}}),
    ("부정 범위", "해물파전", "재료 추가는 하지 말아줘", {"cond": {"no_add": True}}),
    ("상태 갱신", "해물파전", "벌써 다 부쳤어", {"stage": "done"}),
    ("상태 갱신", "해물파전", "아직 팬에 있어", {"stage": "cooking"}),
    ("정정", "해물파전", "아니, 사실은 처음엔 조용했어", {"correction": True, "answers": {"sizzle": "quiet"}}),
    ("요리 전환", "해물파전", "파전 말고 된장찌개 얘기할게. 너무 짜", {"dish": "된장찌개", "switch": True, "symptoms": ["salty"]}),
    ("실패한 조치", "해물파전", "다시 구웠는데 겉만 딱딱해졌어", {"tried": [{"action": "recook", "result": "hard_outside"}]}),
    ("실패한 조치", "해물파전", "다시 부쳤는데 더 눅눅해졌어", {"tried": [{"action": "recook", "result": "worse"}]}),
    ("실패한 조치", "해물파전", "뚜껑 덮었는데 그대로야", {"tried": [{"action": "lid", "result": "no_change"}]}),
    ("모름·거절", "해물파전", "무게는 몰라. 저울도 없어.", {"unknown": ["weight"]}),
    ("모름·거절", "해물파전", "그건 패스할게", {"declined": True}),
    ("적용 범위", "해물파전", "해물파전에는 대파 빼 줘", {"inventory": [["exclude", ["대파"], None]]}),
    ("적용 범위", "해물파전", "나는 원래 고수 안 먹어", {"avoid_always": ["고수"]}),
]
_NO_SEARCH = ["지금 반죽 어떻게 해", "이미 끓였어", "지금 먹을 국을 어떻게 하면 좋을까?", "부족한 재료만 보여줘",
              "주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘"]


@pytest.mark.parametrize("kind,dish,text,want", VARIANTS, ids=[f"{v[0]}:{v[2][:12]}" for v in VARIANTS])
def test_variant_readings(kind, dish, text, want):
    got = extract.read(text, {"kitchen": {"active": dish}} if dish else {})
    assert _sub(want, got), f"{kind} · {text}\n읽은 것: {json.dumps(got, ensure_ascii=False)}"


@pytest.mark.parametrize("text", _NO_SEARCH)
def test_search_block_words(text):
    """'지금·반죽·이미 끓였어'·재료 정리 부탁은 상품 검색 부탁으로 읽지 않는다."""
    assert "search" not in (extract.read(text, {"kitchen": {"active": "마른오징어무국"}}).get("requests") or [])


def test_question_rules():
    """GPT 설계 ③ — 이미 아는 칸 · 모른다고 한 칸 · 거절한 칸은 묻지 않는다."""
    mem, _ = memory.apply(None, {"dish": "해물파전", "stage": "done", "unknown": ["weight"]})
    assert not memory.may_ask(mem, "stage") and not memory.may_ask(mem, "weight") and memory.may_ask(mem, "servings")
    mem = memory.mark_asked(mem, "answer:sizzle")
    mem, ch = memory.apply(mem, {"dish": "해물파전", "declined": True})
    assert not memory.may_ask(mem, "answer:sizzle") and {"slot": "declined:answer:sizzle", "before": None,
                                                         "after": "answer:sizzle", "kind": "new"} in ch


def test_failed_try_then_new_result_is_fix():
    mem, _ = memory.apply(None, {"dish": "해물파전", "tried": [{"action": "recook"}]})
    mem, ch = memory.apply(mem, {"dish": "해물파전", "tried": [{"action": "recook", "result": "hard_outside"}]})
    assert {"slot": "tried:recook", "before": "tried", "after": "hard_outside", "kind": "fix"} in ch
    assert mem["sessions"]["해물파전"]["tried"] == [{"action": "recook", "result": "hard_outside"}]


def test_always_avoid_survives_dish_switch():
    mem, _ = memory.apply(None, {"dish": "해물파전", "avoid_always": ["고수"]})
    mem, _ = memory.apply(mem, {"dish": "된장찌개", "switch": True})
    assert mem["person"]["avoid"] == ["고수"] and "avoid" not in mem["sessions"]["된장찌개"]


def test_declined_pending_question_recorded(recipe_svc):  # noqa: F811
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    pq = svc._load(sid)[0].get("pending") or {}
    sid2 = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    svc.handle(sid, message="그건 패스할게")
    sess = svc._load(sid)[0]["kitchen"]["sessions"]["해물파전"]
    assert pq.get("kind") == "cook_q" and f"answer:{pq['id']}" in sess.get("declined", [])
    r = svc.handle(sid2, message="그건 패스할게")
    assert "잘 모르겠어요" not in flat(r["blocks"])                 # 거절한 질문을 다시 묻지 않는다


# 계획과 지금 경로가 어긋나는 알려진 곳 — 다음 단계(경로를 계획으로 바꾸기)에서 지운다
KNOWN_MISROUTE: set[tuple[str, str]] = set()


# 같은 말이 두 번 오면 기억은 'same' — 앞 답을 다시 쓰지 않는 재료
_SAME = [("해물파전 다 구웠는데 처음부터 눅눅해", "이미 다 구웠어.")]


def _sub(want, got) -> bool:
    if isinstance(want, dict):
        return isinstance(got, dict) and all(_sub(v, got.get(k)) for k, v in want.items())
    if isinstance(want, list) and isinstance(got, list) and want and not isinstance(want[0], list):
        return all(w in got for w in want)
    return want == got


@pytest.mark.parametrize("name,turns", SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_scenario_readings(recipe_svc, name, turns):  # noqa: F811
    svc, shop = recipe_svc
    sid, rows = None, []
    for text, want in turns:
        r = svc.handle(sid, message=text)
        sid = r["session_id"]
        last = svc._load(sid)[0].get("kitchen_last") or {}
        got = last.get("reading") or {}
        plan = dict(last.get("plan") or {}, _routed=last.get("routed") == "plan")
        rows.append((text, got, [c for c in last.get("changes", []) if c["kind"] != "same"], r["stage"], plan))
        assert _sub(want, got), f"{name} · {text}\n읽은 것: {json.dumps(got, ensure_ascii=False)}"
        # 2단계: 계획 목적과 지금 경로가 어긋나지 않는다 (어긋나면 '행동 선택 실패' — 알려진 것만 따로 둔다)
        # 3단계 ⑦ 최종 검사: 답이 계획의 금지를 어기지 않는다
        from app.services.kitchen import check

        assert check.violations(r["blocks"], plan, svc._load(sid)[0].get("kitchen")) == [], (name, text)
        if (name, text) not in KNOWN_MISROUTE:
            assert kplan.aligned(plan, r["stage"]) is not False, f"{name} · {text}: 계획 {plan} ↔ 경로 {r['stage']}"
    if path := os.environ.get("KITCHEN_TABLE"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {name}\n\n| 손님 말 | ① 읽은 것 | ② 기억 변화 | ③ 계획 | ④ 지금 경로 |\n|---|---|---|---|---|\n")
            for text, got, ch, stage, plan in rows:
                got = {k: v for k, v in got.items() if k != "text"}
                chs = ", ".join(f"{c['slot']}:{c['kind']}" for c in ch)
                pl = plan.get("purpose", "") + (f" · 질문 {plan['ask']}" if plan.get("ask") else "")
                ok = {True: "", False: " ⚠", None: ""}[kplan.aligned(plan, stage)]
                ok += " (계획)" if plan.get("_routed") else ""
                f.write(f"| {text} | `{json.dumps(got, ensure_ascii=False)}` | {chs} | {pl} | {stage}{ok} |\n")


def test_memory_marks_repeat_as_same():
    mem, st = None, {}
    for text in [*_SAME[0], _SAME[0][1]]:
        reading = extract.read(text, st)
        mem, changes = memory.apply(mem, reading)
        st = {"kitchen": mem}
    assert [c["kind"] for c in changes if c["slot"] == "stage"] == ["same"]


def test_correction_replaces_value():
    mem, ch = memory.apply(None, {"dish": "해물파전", "stage": "cooking"})
    mem, ch = memory.apply(mem, {"dish": "해물파전", "stage": "done", "correction": True})
    assert {"slot": "stage", "before": "cooking", "after": "done", "kind": "fix"} in ch


def test_corrected_answer_is_fix():
    mem, _ = memory.apply(None, {"dish": "해물파전", "answers": {"sizzle": "sizzled"}})
    mem, ch = memory.apply(mem, {"dish": "해물파전", "answers": {"sizzle": "quiet"}, "correction": True})
    assert {"slot": "answer:sizzle", "before": "sizzled", "after": "quiet", "kind": "fix"} in ch
    assert mem["sessions"]["해물파전"]["answers"] == {"sizzle": "quiet"}


def test_apply_is_pure():
    before = {"active": "해물파전", "sessions": {"해물파전": {"stage": "done"}}}
    snap = json.dumps(before, sort_keys=True)
    memory.apply(before, {"dish": "해물파전", "stage": "next", "symptoms": ["soggy_start"]})
    assert json.dumps(before, sort_keys=True) == snap


def test_non_food_leaves_no_trace(recipe_svc):  # noqa: F811
    svc, _ = recipe_svc
    sid = svc.handle(None, message="배송은 언제 와?")["session_id"]
    assert "kitchen" not in svc._load(sid)[0]


def test_gap_short_symptom_fresh(recipe_svc):  # noqa: F811
    """1단계 시험 표에서 찾은 빈틈(2단계에서 고침): 새 대화의 짧은 증상 말이 상품 검색으로 갔다."""
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전이 눅눅")
    assert extract.read("해물파전이 눅눅")["dish"] == "해물파전"
    assert r["stage"] != "shopping"
