"""2026-12-15 GPT 검토(대화 정리 문서) — 최종 검사 뒤 복구 · 실패한 조치는 그 조치만 빼기 · 레시피+살 재료 계획."""

from app.services.kitchen import advice, check, memory as M, plan as P


def _md(blocks):
    return "\n\n".join(b["data"]["md"] for b in blocks if b.get("type") == "text")


def test_removed_ask_takes_its_question_and_recovers():
    mem = {"active": "해물파전", "sessions": {"해물파전": {"declined": ["stage"]}}}   # '그건 패스'라고 한 칸
    blocks = [
        {"type": "text", "data": {"md": "언제 드실 건가요?"}},
        {"type": "chips", "data": {"items": ["지금", "나중에"], "ask": {"qid": "cook_when", "dish": "해물파전"}}},
    ]
    out, removed = check.filter_blocks(blocks, {}, mem)
    assert removed and not any(b["type"] == "chips" for b in out)
    assert "언제 드실" not in _md(out) and "다시 묻지 않을게요" in _md(out)     # 질문만 남지 않고 대체 문장


def test_removed_ask_keeps_explanation():
    mem = {"active": "해물파전", "sessions": {"해물파전": {"declined": ["stage"]}}}   # '그건 패스'라고 한 칸
    blocks = [
        {"type": "text", "data": {"md": "가운데가 질면 반죽 물이 많았을 수 있어요.\n\n언제 드실 건가요?"}},
        {"type": "chips", "data": {"items": ["지금"], "ask": {"qid": "cook_when", "dish": "해물파전"}}},
    ]
    out, _ = check.filter_blocks(blocks, {}, mem)
    assert _md(out) == "가운데가 질면 반죽 물이 많았을 수 있어요."              # 설명은 남고 질문만 빠짐


def test_nothing_removed_nothing_added():
    blocks = [{"type": "text", "data": {"md": "언제 드실 건가요?"}}]
    out, removed = check.filter_blocks(blocks, {}, None)
    assert out == blocks and removed == []


def test_failed_action_excludes_only_that_action():
    """센 불이 실패했다고 불 조절 전체를 빼지 않는다 — 중불·약불 같은 다른 조치는 남는다."""
    text, keys = advice.after_try({"action": "heat_up", "result": "burnt"}, stage="cooking",
                                  avoid=advice.avoid_set(["heat_up"]), no_add=False)
    assert "heat_mid" in keys or "press" in keys
    assert "heat_up" not in keys


def test_no_option_left_explains_limit():
    text, keys = advice.family_after_try({"action": "slice_thin", "result": "no_change"}, family="meat",
                                         symptom="tough", avoid={"slice_thin", "sauce_simmer"}, no_add=False)
    assert keys == [] and "마땅치 않아요" in text and "되돌리기는 어려워요" in text   # 지어내지 않고 한계를 말함


def test_recipe_and_buy_list_is_prep_plan():
    p = P.make({"dish": "문어무국", "requests": ["recipe", "buy_list"]}, None)
    assert p["purpose"] == "prep_plan" and "product_search" in p["forbid"]
