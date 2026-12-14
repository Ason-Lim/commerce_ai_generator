"""2026-12-14 조리 대화 4단계 구조 1단계 — 지난 PDF 대화(12-11~12-14)를 그대로 돌려 매 차례 ① 읽은 것 ② 기억 변화를 본다.
답은 지금 경로가 만든다(겉 동작 그대로). 이 표가 2단계(계획·지식 카드)로 옮길 때의 기준선이다.

표 보기: KITCHEN_TABLE=/tmp/kitchen.md uv run pytest tests/services/chat/test_kitchen_trace_2026_12_14.py -q
"""

from __future__ import annotations

import json
import os

import pytest

from app.services.kitchen import extract, memory
from tests.services.chat.test_kitchen_gate_2026_12_11 import recipe_svc  # noqa: F401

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
        rows.append((text, got, [c for c in last.get("changes", []) if c["kind"] != "same"], r["stage"]))
        assert _sub(want, got), f"{name} · {text}\n읽은 것: {json.dumps(got, ensure_ascii=False)}"
    if path := os.environ.get("KITCHEN_TABLE"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {name}\n\n| 손님 말 | 읽은 것 | 기억 변화 | 지금 경로 |\n|---|---|---|---|\n")
            for text, got, ch, stage in rows:
                got = {k: v for k, v in got.items() if k != "text"}
                chs = ", ".join(f"{c['slot']}:{c['kind']}" for c in ch)
                f.write(f"| {text} | `{json.dumps(got, ensure_ascii=False)}` | {chs} | {stage} |\n")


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


@pytest.mark.xfail(strict=True, reason="1단계 시험 표에서 찾은 빈틈: 새 대화의 짧은 증상 말이 상품 검색으로 간다 — 2단계(계획)에서 고친다")
def test_gap_short_symptom_fresh(recipe_svc):  # noqa: F811
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전이 눅눅")
    assert extract.read("해물파전이 눅눅")["dish"] == "해물파전"
    assert r["stage"] != "shopping"
