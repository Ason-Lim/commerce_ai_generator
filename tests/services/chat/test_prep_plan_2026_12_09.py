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


# ── 2단계: 필수 조건 3상태 판정 기록 · '아무거나 괜찮아' 완화 ──────────────────────────
def test_must_check_three_states():
    from app.services.chat import must_check as M

    evoo = [{"kind": "grade", "value": "엑스트라버진", "source": "user"}]
    assert M.check({"title": "올리타리아 엑스트라 버진 올리브유"}, evoo)["result"] == "충족"
    assert M.check({"title": "해표 압착 올리브유"}, evoo)["result"] == "미확인"          # 표기 없음 ≠ 불일치
    assert M.check({"title": "Basso 포마스 올리브오일"}, evoo)["result"] == "불일치"
    r = M.check({"title": "딸기잼 생딸기 500g"}, [{"kind": "exclude", "value": "잼"}])
    assert r["result"] == "불일치" and r["conds"][0]["source"] == "상품명" and r["conds"][0]["checked_at"]
    assert M.summary([{"result": "충족"}, {"result": "미확인"}, {"result": "충족"}]) == "충족 2 · 미확인 1"


def test_shown_rows_carry_check_records(sqlite_db):
    svc, _shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    svc.handle(sid, message="엑스트라 버진으로")
    state, _rev, _ok = svc._load(sid)
    rows = prep_plan.item(state["plan"], "올리브유")["shown"][-1]["rows"]
    assert all(r["check"]["result"] == "충족" for r in rows)
    assert rows[0]["check"]["conds"][0]["reason"] == "상품명에 엑스트라버진 표기"


def test_relax_keeps_dish_prefer(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    svc.handle(sid, message="엑스트라 버진으로")
    r = svc.handle(sid, message="아무거나 괜찮아")
    md_ = _md(r)
    assert shop.calls[-1] == "올리브유"                                            # 고객 제한을 풀고 다시 찾음
    assert "**엑스트라버진** 조건을 풀었어요" in md_ and "권하는 칸을 먼저" in md_
    assert "**알리오 올리오용 올리브유**" in md_                                       # 요리 권장은 남음
    state, _rev, _ok = svc._load(sid)
    oil = prep_plan.item(state["plan"], "올리브유")
    assert oil["must"] == [] and oil["prefer"] and oil.get("relaxed")


def test_relax_all_drops_prefer_too(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    svc.handle(sid, message="엑스트라 버진으로")
    r = svc.handle(sid, message="권장 없이 보여 줘")
    assert shop.calls[-1] == "올리브유" and "권장(일반 정보)도 빼고" in _md(r)
    assert "엑스트라버진을 권해요" not in _md(r)
    state, _rev, _ok = svc._load(sid)
    assert prep_plan.item(state["plan"], "올리브유")["prefer"] == []


def test_grade_relax_is_not_a_budget_answer():
    from app.services.chat.budget import is_budget_answer

    assert is_budget_answer("예산 상관없어") and not is_budget_answer("등급 상관없어")


# ── 4단계: 구매량·포장 수 · 인분 바꾸면 다시 계산(다시 찾지 않음) ─────────────────────────
def test_need_and_packs_math():
    plan = prep_plan.new_plan("알리오 올리오", 1)
    plan["basis"]["value"] = 2
    oil = prep_plan.item(plan, "올리브유")
    nd = prep_plan.need(plan, oil)
    assert nd["amount"] == 90 and nd["unit"] == "mL" and nd["note"] == "약 6큰술"
    assert prep_plan.packs(nd, {"value": 500, "unit": "mL"}) == {"packs": 1, "left": 410, "unit": "mL"}
    assert prep_plan.packs(nd, {"value": 500, "unit": "g"}) is None             # 단위가 다르면 바꾸지 않음
    pasta = prep_plan.need(plan, prep_plan.item(plan, "스파게티면"))
    assert prep_plan.packs(dict(pasta, amount=1200), {"value": 500, "unit": "g"})["packs"] == 3


def test_servings_then_products_then_change_servings(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="2인분")
    r = svc.handle(sid, message="올리브유 추천해 줘")
    md = _md(r)
    assert "**알리오 올리오 2인분 기준 올리브유 약 90mL** (약 6큰술)" in md
    assert "1개면 돼요 (약 910mL 남아요)" in md or "1개면 돼요 (약 410mL 남아요)" in md
    assert "- 2번 폰타나 엑스트라버진 올리브유 500ml: 1개면 돼요 (약 410mL 남아요)" in md
    n_calls = len(shop.calls)
    r = svc.handle(sid, message="4인분으로")
    md = _md(r)
    assert len(shop.calls) == n_calls                                              # 다시 찾지 않음
    assert "**알리오 올리오 2인분 → 4인분**으로 바꿨어요" in md and "올리브유 약 180mL" in md


def test_unknown_size_says_so():
    plan = prep_plan.new_plan("알리오 올리오", 1)
    plan["basis"]["value"] = 2
    md = prep_plan.need_md(plan, prep_plan.item(plan, "올리브유"), [{"no": 4, "title": "해표 압착 올리브유", "size": None}])
    assert "상품명에 용량이 없어" in md


# ── 5단계: 준비 카드 · 조건 판정 · [이 상품으로] ────────────────────────────────────
def _blocks(res, kind):
    return [b["data"] for b in res["blocks"] if b["type"] == kind]


def test_prep_card_and_pick_flow(sqlite_db):
    svc, shop = _svc(sqlite_db)
    r = svc.handle(None, message="알리오 올리오 만들고 싶어")
    card = _blocks(r, "prep_card")[0]
    assert card["dish"] == "알리오 올리오" and [i["name"] for i in card["items"]][:3] == ["스파게티면", "마늘", "올리브유"]
    sid = r["session_id"]
    r = svc.handle(sid, message="2인분")
    card = _blocks(r, "prep_card")[0]
    assert card["basis"] == "2인분" and next(i for i in card["items"] if i["name"] == "올리브유")["need"] == "약 90mL (약 6큰술)"
    svc.handle(sid, message="올리브유 추천해 줘")
    r = svc.handle(sid, message="엑스트라 버진으로")
    assert not _blocks(r, "prep_pick")                       # 따로 칸 대신 상품 카드 안 버튼
    lists = _blocks(r, "product_list")
    cards = [c for d in lists for c in d["items"] if c.get("plan_pick")]
    assert cards and all(c["plan_pick"]["no"] == c["no"] for c in cards)     # 카드 번호 = 보내는 번호
    first = cards[0]["plan_pick"]
    assert first["ingredient"] == "올리브유" and first["check"] == "조건 충족" and not first["selected"]
    assert first["send"] == "1번으로 할게 (올리브유)" and first["cancel"] == "올리브유 선택 취소"
    lead_list = next(d for d in lists if d.get("plan_lead"))
    assert lead_list["plan_lead"] == cards[0]["key"] and "주문" in lead_list["plan_note"]
    assert all(d.get("collapsed") for d in lists if d is not lead_list and any(c.get("plan_pick") for c in d["items"]))
    n_calls = len(shop.calls)
    r = svc.handle(sid, message=cards[1]["plan_pick"]["send"])
    assert r["stage"] == "plan_pick" and len(shop.calls) == n_calls             # 다시 찾지 않음
    md = _md(r)
    assert "**올리브유**은(는) **2번" in md and "주문이 아니에요" in md and "바구니" in md
    oil = next(i for i in _blocks(r, "prep_card")[0]["items"] if i["name"] == "올리브유")
    assert oil["status"] == "고름" and oil["chosen"].startswith("2번") and oil["must"] == ["엑스트라버진"]
    state, _rev, _ok = svc._load(sid)
    chosen = prep_plan.item(state["plan"], "올리브유")["chosen"]
    assert chosen["no"] == 2 and chosen["check"] == "충족" and chosen["key"]
    assert oil["chosen_key"] == chosen["key"] and oil["chosen_card"]["go"] == f"/go/{sid}/k/{chosen['key']}"
    # 바꾸기 — '첫 번째 상품으로 바꿔줘' (다시 찾지 않음)
    r = svc.handle(sid, message="첫 번째 상품으로 바꿔줘")
    assert r["stage"] == "plan_pick" and len(shop.calls) == n_calls and "2번에서 **1번" in _md(r)
    oil = next(i for i in _blocks(r, "prep_card")[0]["items"] if i["name"] == "올리브유")
    assert oil["chosen"].startswith("1번")
    # 취소 — 대화로
    r = svc.handle(sid, message="올리브유 선택 취소")
    assert r["stage"] == "plan_cancel" and "취소했어요" in _md(r) and "바구니" in _md(r)
    oil = next(i for i in _blocks(r, "prep_card")[0]["items"] if i["name"] == "올리브유")
    assert oil["status"] == "살 것" and oil["chosen"] is None and oil["chosen_key"] is None
    r = svc.handle(sid, message="선택 취소")
    assert r["stage"] == "plan_cancel" and "고른 상품이 아직 없어요" in _md(r)


def test_pick_and_cancel_intents():
    assert prep_plan.pick_intent("두 번째 상품으로 바꿔줘") == (2, None)
    assert prep_plan.pick_intent("2번으로 바꿔줘") == (2, None)
    assert prep_plan.pick_intent("3번 걸로 바꿀게") == (3, None)
    assert prep_plan.pick_intent("첫 번째 걸로 할게 (마늘)") == (1, "마늘")
    assert prep_plan.pick_intent("2번째 거 살래") is None
    assert prep_plan.cancel_intent("올리브유 선택 취소") == ("올리브유",)
    assert prep_plan.cancel_intent("선택 취소") == (None,)
    assert prep_plan.cancel_intent("올리브유는 고른 거 취소해줘") == ("올리브유",)
    assert prep_plan.cancel_intent("주문 취소하고 싶어") is None


def test_cancel_without_plan_is_not_captured():
    from app.services.chat.service import _plan_cancel_target

    assert _plan_cancel_target("선택 취소", {"seen": [{"query": "올리브유"}]}) is None


def test_pick_unknown_number(sqlite_db):
    svc, shop = _svc(sqlite_db)
    sid = svc.handle(None, message="알리오 올리오 만들고 싶어")["session_id"]
    svc.handle(sid, message="올리브유 추천해 줘")
    r = svc.handle(sid, message="9번으로 할게")
    assert r["stage"] == "plan_pick" and "9번이 없어요" in _md(r)


def test_pick_without_plan_is_not_captured():
    from app.services.chat.service import _plan_pick_target

    assert _plan_pick_target("2번으로 할게", {"seen": [{"query": "올리브유"}]}) is None
