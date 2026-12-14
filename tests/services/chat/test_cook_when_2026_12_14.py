"""2026-12-14 사용자 검토(화면): 증상을 들으면 '다음 장은 작고 얇게'로 바로 가지 않고 지금 상태를 먼저 —
굽는 중 · 다 구움 · 다음에 잘 만들기에 따라 안내가 달라진다. 상태를 이미 말했으면 묻지 않는다."""

from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401

FIRST = "해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해."


def test_asks_state_first_with_matching_buttons(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message=FIRST)
    s = flat(r["blocks"])
    assert "처음부터 눅눅했고 가운데도 축축했군요" in s and "굽는 중인가요" in s
    assert "다음 장은" not in s and "해물을 많이 넣었나요" not in s
    chips = next(b["data"] for b in r["blocks"] if b["type"] == "chips")
    assert (
        chips["items"] == ["아직 굽고 있어", "다 구워서 꺼냈어", "다음에 잘 만들고 싶어"]
        and chips["ask"]["qid"] == "cook_when"
    )
    assert not shop.calls


def test_each_state_answer(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message=FIRST)["session_id"]
    r = svc.handle(sid, message="아직 굽고 있어")
    assert "지금 팬에 있는 전은" in flat(r["blocks"])
    sid = svc.handle(None, message=FIRST)["session_id"]
    r = svc.handle(sid, message="이미 다 구웠어. 지금 먹으려고 해.")
    assert "지금 완성된 해물파전" in flat(r["blocks"]) and svc._load(sid)[0]["cook_tip"]["state"] == "done"
    sid = svc.handle(None, message=FIRST)["session_id"]
    r = svc.handle(sid, message="다음에 잘 만들고 싶어")
    s = flat(r["blocks"])
    assert "팬 예열" in s and "다음 장은 더 작고 얇게" in s
    st = svc._load(sid)[0]["cook_tip"]["answers"]["stages"]
    assert "from_start" in st and "wet_center" in st


def test_state_in_sentence_or_method_request_not_asked(recipe_svc):
    svc, _ = recipe_svc
    r = svc.handle(None, message="해물파전 다 구웠는데 처음부터 눅눅해")
    assert "굽는 중인가요" not in flat(r["blocks"]) and "지금 있는 전은" in flat(r["blocks"])
    r = svc.handle(None, message="해물파전 가운데가 축축한데 굽는 방법 알려줘")
    assert "굽는 중인가요" not in flat(r["blocks"])
