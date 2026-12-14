"""2026-12-14 2단계 — 계획이 경로·지식 선택을 바꾼다 (GPT 검토 5절·완료 기준 4번: 실패한 조치와 손님 제한을 지식 선택에 쓴다).
시험은 문구 전체가 아니라 ① 읽은 것 ② 기억 ③ 계획 ④ 경로·답의 핵심(되풀이하지 않음·조건 위반 없음·검색 0회)을 본다."""

from app.services.kitchen import advice
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


def _last(svc, sid):
    return svc._load(sid)[0].get("kitchen_last") or {}


def test_fresh_vague_symptom_asks_when(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="해물파전이 눅눅")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "앞서 여쭌" not in s and "언제부터" in s and not shop.calls
    assert _last(svc, r["session_id"])["plan"]["purpose"] == "consult"


def test_failed_try_is_not_repeated(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 다 구웠는데 처음부터 눅눅해")["session_id"]
    r = svc.handle(sid, message="다시 구웠는데 겉만 딱딱해졌어")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "같은 방법을 또 권하지는 않을게요" in s and "다시 구워" not in s
    assert "잘 모르겠어요" not in s and "지글지글" not in s  # 기다리던 질문을 되묻지 않음
    st = svc._load(sid)[0]
    assert st["pending"] is None and st["cook_tip"]["tried"][-1] == {"action": "recook", "result": "hard_outside"}
    assert _last(svc, sid)["plan"]["avoid_tries"] == ["recook"]

    r = svc.handle(sid, message="그 방법도 해 봤는데 안 됐어")  # 앞 답에서 권한 방법(잘라서 펼쳐 두기)
    s = flat(r["blocks"])
    assert "잘라서 펼쳐 두기" in s and "단면이 위로" not in s and "다시 구워" not in s
    md = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "해 본 조치: 팬에 다시 굽기(겉만 딱딱해짐) · 잘라서 펼쳐 두기(그대로)" in md
    assert not shop.calls


def test_no_add_condition_filters_advice(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message="해물파전 다 구웠는데 처음부터 눅눅해")["session_id"]
    svc.handle(sid, message="가루를 바꾸거나 재료를 더 넣고 싶지는 않아.")
    svc.handle(sid, message="다시 구웠는데 겉만 딱딱해졌어")
    r = svc.handle(sid, message="그 방법도 해 봤는데 안 됐어")
    assert "양념장" not in flat(r["blocks"])  # 재료 추가 없음 조건


def test_advice_unit():
    md, given = advice.after_try(
        {"action": "recook", "result": "hard_outside"}, stage="done", avoid={"recook"}, no_add=True
    )
    assert given == ["rack", "air_fryer"] and "양념장" not in md and "되돌리기는 어려워요" in md
    md, given = advice.after_try(
        {"action": "recook", "result": "no_change"}, stage="done", avoid={"recook", "rack", "air_fryer"}, no_add=True
    )
    assert given == [] and "마땅치 않아요" in md  # 지어내지 않고 한계를 말한다
    md, _ = advice.after_try({"action": "air_fryer", "result": "better"}, stage="done", avoid=set(), no_add=False)
    assert "나아졌군요" in md and "같은 방법" not in md


def test_ingredient_question_plan(recipe_svc):
    svc, shop = recipe_svc
    sid = svc.handle(None, message="해물파전 준비할래")["session_id"]
    r = svc.handle(sid, message="달걀은 선택 재료야?")
    p = _last(svc, sid)["plan"]
    assert p["purpose"] == "ingredient_question" and r["stage"] == "dish_update" and not shop.calls
