"""2026-12-20 말뜻은 AI 가, 검사는 규칙이 (meaning) + 차례 처리기 표 (turn_router)."""

from __future__ import annotations

import pytest

from app.services.chat import meaning, turn_router
from app.services.nlu import llm_client


def _v(out, text):
    return meaning.validate({"confidence": "high", **out}, text)


def test_validate_keeps_only_known_values():
    got, how = _v({"act": "taste", "want": ["chewy", "umami"], "avoid": ["greasy"]}, "씹는 맛 있는 거. 버터는 질색이야")
    assert got == {"act": "taste", "want": ["chewy"], "avoid": ["greasy"]} and how == "taste"


def test_avoid_needs_negative_word():
    got, _ = _v({"act": "taste", "want": ["sweet"], "avoid": ["greasy"]}, "달콤한 거 좋아")
    assert got == {"act": "taste", "want": ["sweet"], "avoid": []}
    assert _v({"act": "taste", "want": [], "avoid": ["greasy"]}, "버터 들어간 거")[0] is None


def test_budget_uses_our_number_not_ais():
    got, _ = _v({"act": "budget", "cap_won": 99999}, "택배비 포함해서 만오천 원 넘으면 안 돼")
    assert got == {"act": "budget", "cap": 15000}
    assert _v({"act": "budget"}, "좀 싸게")[1] == "made_up"  # 문장에 금액이 없다


@pytest.mark.parametrize("act", ["unclear", "new_search", "smalltalk"])
def test_old_path_acts(act):
    assert _v({"act": act}, "아무 말")[0] is None


def test_low_confidence_and_bad_output():
    assert meaning.validate({"act": "why", "confidence": "low"}, "왜?")[1] == "low"
    assert meaning.validate({"act": "sing"}, "노래해")[1] == "bad"
    assert meaning.validate("not json", "x")[1] == "bad"


def test_read_off_and_errors(monkeypatch):
    assert meaning.read(None, "아무 말", None) == (None, "off")

    def boom(_):
        raise TimeoutError

    assert meaning.read(boom, "아무 말이야", None) == (None, "error")
    monkeypatch.setenv("CHAT_MEANING_AI", "0")
    assert meaning.read(lambda _: {"act": "why", "confidence": "high"}, "왜 골랐어", None) == (None, "off")


def test_to_follow_and_router_table_cover_all_acts():
    for act in meaning.ACTS:
        if act in ("unclear", "new_search", "smalltalk"):
            continue
        assert act in turn_router.TS_ACTS
    assert meaning.to_follow({"act": "taste", "want": ["sweet"], "avoid": []}) == {
        "taste": {"want": ["sweet"]},
        "sweet": True,
    }
    assert meaning.to_follow({"act": "strict"})["none_ok"] is True


def test_customer_route_never_deepseek():
    assert "meaning_read" in llm_client.CUSTOMER_FAST_TASKS
    assert llm_client.THINKING_BY_TASK["meaning_read"] is False


def test_prompt_does_not_carry_products():
    assert "상품명" not in meaning.PROMPT or "만들지" in meaning.__doc__


def test_talk_routes_keep_order():
    assert [r.name for r in turn_router.TALK_ROUTES] == ["attr_ask", "shown_ask"]


def test_examples_one_per_act_until_dynamic():
    from app.services.chat import meaning as m

    acts = [e["해석"]["act"] for e in m.examples("아무 말")]
    assert len(acts) == len(set(acts)) and set(acts) <= set(m.ACTS)


def test_examples_never_copy_heldout():
    """평가 문장을 예시로 옮기면 평가가 암기가 된다."""
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[3]
    ex = {e["say"] for e in yaml.safe_load((root / "data" / "meaning_examples.yaml").read_text(encoding="utf-8"))}
    for f in (root / "tests" / "dialog_eval" / "heldout").glob("*.yaml"):
        held = {t["say"] for t in (yaml.safe_load(f.read_text(encoding="utf-8")) or {}).get("turns") or []}
        assert not ex & held, (f.name, ex & held)


def test_examples_use_known_keys():
    from pathlib import Path

    import yaml

    from app.services.chat import taste_pref

    root = Path(__file__).resolve().parents[3]
    for e in yaml.safe_load((root / "data" / "meaning_examples.yaml").read_text(encoding="utf-8")):
        o = e["out"]
        assert o["act"] in meaning.ACTS
        assert set(o.get("want") or []) <= set(taste_pref.ATTRS) and set(o.get("avoid") or []) <= set(taste_pref.AVOIDS)


def test_payload_carries_examples_but_no_products():
    seen = {}

    def ask(payload):
        seen["p"] = payload
        return {"act": "why", "confidence": "high"}

    meaning.read(ask, "이건 왜 골랐어?", "달콤")
    import json

    p = json.loads(seen["p"])
    assert p["비슷한 예시"] and "상품" not in json.dumps(p, ensure_ascii=False).replace("상품명", "")


@pytest.mark.parametrize("text", ["이제 물렸어", "단 거 질렸어", "버터는 지겨워", "느끼한 건 안 땡겨"])
def test_negative_past_forms(text):
    """2026-12-20 실제 AI 평가: 지난 꼴(물렸·질렸)도 피하는 말이다."""
    got, _ = _v({"act": "taste", "want": [], "avoid": ["too_sweet"]}, text)
    assert got and got["avoid"] == ["too_sweet"]
