"""좁혀 생각하기 시험판 (narrow.py) — 켜고 끄기 · 칩을 보일 때 · 정리 · 조건을 지킨 좁혀 찾기 · 후보가 적을 때."""

from __future__ import annotations

import pytest

from app.services.chat import narrow
from app.services.chat.state_store import new_state


def state_with(*queries, conds=None, turns=None):
    s = new_state()
    s["seen"] = [{"query": q, "cards": []} for q in queries]
    s["buy_conds"] = dict(conds or {})
    s["turns"] = list(turns or [])
    return s


def resp(stage="shopping", product=True):
    return {"stage": stage, "blocks": [{"type": "product_list", "data": {"items": [{}]}}] if product else []}


def test_switch_is_off_by_default():
    assert narrow.enabled({}) is False
    assert narrow.enabled({"CHAT_NARROW": "on"}) is True
    assert narrow.enabled({"CHAT_NARROW": "0"}) is False


def test_labels_are_distinct_and_trimmed():
    s = state_with("사과 추천해 줘", "사과", "배 추천해줘", "사 과")
    assert narrow.labels(s) == ["사과", "배"]


@pytest.mark.parametrize(
    ("n", "offer"), [(1, False), (2, False), (3, True), (4, False), (5, True), (6, False), (7, True)]
)
def test_offer_on_third_fifth_seventh_search(n, offer):
    s = state_with(*[f"식품{i}" for i in range(n)])
    assert narrow.should_offer(s, resp()) is offer


def test_no_offer_without_product_list_or_right_after_narrow():
    s = state_with("가", "나", "다")
    assert narrow.should_offer(s, resp(product=False)) is False
    assert narrow.should_offer(s, resp(stage="narrow_recap")) is False
    assert (
        narrow.should_offer(state_with("가", "나", "다", turns=[{"text": "x", "stage": "narrow_recap"}]), resp())
        is False
    )


@pytest.mark.parametrize("text", [narrow.LABEL, "좁혀 생각해 보자", "좁혀서 보여줘", "지금까지 이야기 좁혀줘"])
def test_detect_recap(text):
    assert narrow.detect(text, state_with("가", "나")) == {"kind": "recap"}


@pytest.mark.parametrize(
    "text", ["김치 정리해 줘", "재료 정리해줘", "좁은 냄비 추천", "사과 추천해 줘", "지금까지 얼마야"]
)
def test_other_talk_is_left_alone(text):
    assert narrow.detect(text, state_with("가", "나")) is None


def test_detect_pick_only_for_known_label():
    """찾아본 적 없는 이름이면 고르기가 아니라 정리부터 (찾아본 것 중에서 고르게)."""
    s = state_with("사과", "배")
    assert narrow.detect("배 좁혀서 찾기", s) == {"kind": "pick", "label": "배"}
    assert narrow.detect("귤 좁혀서 찾기", s) == {"kind": "recap"}


def test_recap_lists_searches_conditions_and_picks():
    s = state_with("사과", "배", "귤", conds={"budget": "3만원 이하", "solo": True})
    md, picks = narrow.recap(s)
    assert "3가지" in md and "- 사과" in md and "- 귤" in md and "정해 두신 조건" in md
    assert picks[0] == "귤 좁혀서 찾기" and len(picks) == 3  # 최근 것부터


def test_recap_with_one_search_does_not_pretend():
    md, picks = narrow.recap(state_with("사과"))
    assert picks == [] and "아직" in md


def test_few_note_is_honest():
    assert narrow.few_note(5) is None
    assert "2개" in narrow.few_note(2)
    assert "찾지 못했어요" in narrow.few_note(0) and "풀지는 않았어요" in narrow.few_note(0)


# ── 대화 전체 (서비스) ─────────────────────────────────────────────────────────
def labels_of(res):
    return [i for b in res["blocks"] if b["type"] == "chips" for i in b["data"]["items"]]


def talk(svc, sid, text):
    return svc.handle(sid, text)


def test_chip_only_when_switched_on(make_service, monkeypatch):
    monkeypatch.delenv("CHAT_NARROW", raising=False)
    svc, sid = make_service(), None
    for q in ("사과 추천해줘", "부사 사과 추천해줘", "청송 사과 추천해줘"):
        res = talk(svc, sid, q)
        sid = res["session_id"]
    assert narrow.LABEL not in labels_of(res)


def test_conversation_offer_recap_and_pick(make_service, monkeypatch):
    monkeypatch.setenv("CHAT_NARROW", "on")
    svc, sid = make_service(), None
    res = None
    for q in ("사과 추천해줘", "부사 사과 추천해줘", "청송 사과 추천해줘"):
        res = talk(svc, sid, q)
        sid = res["session_id"]
    assert narrow.LABEL in labels_of(res), [b["type"] for b in res["blocks"]]
    recap = talk(svc, sid, narrow.LABEL)
    assert recap["stage"] == "narrow_recap"
    picks = [x for x in labels_of(recap) if x.endswith(narrow.PICK_SUFFIX)]
    assert picks and picks[0].startswith("청송 사과")
    found = talk(svc, sid, picks[0])
    assert any(b["type"] == "product_list" for b in found["blocks"])
    assert narrow.LABEL not in labels_of(found)  # 좁힌 뒤에는 또 권하지 않는다
