"""요리 준비 목록 1단계 (claude/prep_plan_design_2026-12-09.md · 사용자 결정 '작게 시작' · GPT 검토 통과 대화).

알리오 올리오 만들고 싶어 → 올리브유 추천해 줘 → 엑스트라 버진으로 → 더 저렴한 걸로 → 이건 샐러드에도 쓸 수 있어?
통과 기준: 요리 유지 · 요리 권장은 선호(다른 등급을 빼지 않음) · 고객 제한은 필수 · 불필요한 재검색 없음 · 보여 준 목록 기록.
"""

from __future__ import annotations

from app.services.chat import prep_plan
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp

OILS = [_cp("해표 압착 올리브유", 6900, 1), _cp("Basso 도나파올라 포마스 올리브오일, 1L, 1개", 11990, 2),
        _cp("올리타리아 엑스트라 버진 올리브유, 1L, 1개", 15900, 5), _cp("폰타나 엑스트라버진 올리브유 500ml", 9900, 6)]


def _md(res):
    return "\n".join(b["data"].get("md", "") for b in res["blocks"] if b["type"] in ("text", "notice"))


def _svc(sqlite_db):
    shop = ByQuery({"올리브유": OILS, "엑스트라버진 올리브유": OILS[2:]})
    return ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str)), shop


def test_rules_and_detection():
    assert prep_plan.find_dish("알리오올리오 해 먹을래") == "알리오 올리오"
    assert prep_plan.wants_to_make("알리오 올리오 만들고 싶어") == "알리오 올리오"
    assert prep_plan.wants_to_make("알리오 올리오 레시피 알려줘") is None          # 레시피 질문은 레시피 경로
    assert prep_plan.wants_to_make("알리오 올리오가 뭐야?") is None               # 설명 질문
    plan = prep_plan.new_plan("알리오 올리오", 1)
    oil = prep_plan.item(plan, "올리브유 추천해 줘")
    assert oil["role"] == "main" and oil["status"] == "to_buy" and oil["must"] == []          # 요리 권장은 must 아님
    assert oil["prefer"][0]["value"] == "엑스트라버진" and oil["prefer"][0]["source"] == "dish_rule"
    assert prep_plan.item(plan, "페페론치노")["status"] == "optional"              # 역할과 상태는 따로
    assert prep_plan.servings("2인분") == 2 and prep_plan.servings("2인분이요") == 2


def test_aglio_olio_flow(sqlite_db):
    svc, shop = _svc(sqlite_db)
    r = svc.handle(None, message="알리오 올리오 만들고 싶어")
    assert r["stage"] == "plan" and shop.calls == []                                # 검색하지 않음
    md = _md(r)
    assert "**알리오 올리오 준비**" in md and "몇 인분" in md and "올리브유" in md
    sid = r["session_id"]

    r = svc.handle(sid, message="2인분")
    assert r["stage"] == "plan" and "**알리오 올리오 2인분**" in _md(r) and shop.calls == []

    r = svc.handle(sid, message="올리브유 추천해 줘")
    md = _md(r)
    assert shop.calls == ["올리브유"]                                              # 선호 — 등급으로 거르지 않음
    assert "**알리오 올리오용 올리브유**" in md and "다른 등급도 빼지 않고" in md
    titles = [b["data"].get("title") or "" for b in r["blocks"] if b["type"] == "product_list"]
    assert titles[0].startswith("엑스트라버진 표기")                               # 권하는 칸이 먼저

    r = svc.handle(sid, message="엑스트라 버진으로")
    md = _md(r)
    assert shop.calls[-1] == "엑스트라버진 올리브유"
    assert "알리오 올리오용이라는 목적은 그대로" in md

    r = svc.handle(sid, message="더 저렴한 걸로")
    assert r["stage"] == "shopping_followup" and len(shop.calls) == 2              # 새로 찾지 않음

    r = svc.handle(sid, message="이건 샐러드에도 쓸 수 있어?")
    md = _md(r)
    assert r["stage"] == "plan_use" and len(shop.calls) == 2
    assert "샐러드·드레싱에 흔히 써요" in md and "**알리오 올리오용" in md and "다시 찾지는 않았어요" in md


def test_shown_lists_are_recorded(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    svc.handle(sid, message="엑스트라 버진으로")
    state, _rev, _ok = svc._load(sid)
    oil = prep_plan.item(state["plan"], "올리브유")
    assert len(oil["shown"]) == 2 and oil["must"] == [{"kind": "grade", "value": "엑스트라버진", "source": "user"}]
    last = oil["shown"][-1]
    assert last["list_id"].startswith("t") and [r["no"] for r in last["rows"]] == [1, 2]
    assert all(r["key"] and r["title"] and r["price"] for r in last["rows"])


def test_dish_in_one_sentence_without_plan(sqlite_db):
    """준비 목록 없이 한 문장에 요리를 말해도 (olive_guide) — 권장은 선호, 엑스트라버진을 말했으면 필수."""
    svc, shop = _svc(sqlite_db)
    r = svc.handle(None, message="알리오 올리오에 쓸 올리브유 추천해 주세요")
    assert shop.calls == ["올리브유"] and "다른 등급도 빼지 않고" in _md(r)
    svc2, shop2 = _svc(sqlite_db)
    r = svc2.handle(None, message="알리오 올리오에 사용하는 엑스트라 버진 올리브유를 추천해 주세요")
    assert shop2.calls == ["엑스트라버진 올리브유"] and "엑스트라버진**으로 제한해 찾았어요" in _md(r)
