"""2026-12-08 사용자 결정 — 대화 기억 통합 (convo_ctx.py). 예시 50개 중 38·39·41~46 + 첫 질문 용도(3).

김장: 쇼핑으로 시작해도 김장 맥락으로 — 속재료 · 완성 양념 · 보유('배추는 이미 샀어'·'마늘이랑 액젓은 집에 있어') ·
선호('젓갈 맛은 너무 강하지 않게') · 양 바꾸기('20kg 말고 10kg만 할래').
떡에 감싸는 과일: '딸기는 단 게 좋아'(용도 유지 + 선호) · '잼은 안 넣을 거야'(빼기).
"""

from __future__ import annotations

import pytest

from app.services.chat import convo_ctx, purpose
from app.services.chat.service import ChatService
from app.services.recipe_chat.service import RecipeChat
from tests.services.chat.conftest import FakeShopping

BAECHU = [("해남 절임배추 20kg", 39000), ("괴산 절임배추 10kg 2박스 총 20kg", 42000), ("절임배추 20kg 김장용", 36000)]
STRAW = [("설향 딸기 500g", 12000), ("금실 딸기 500g 2팩", 21000), ("킹스베리 딸기 1kg", 35000)]


def _items(rows):
    return [{"product_name": t, "price": p, "product_url": f"https://www.coupang.com/{i}", "is_coupang": True}
            for i, (t, p) in enumerate(rows)]


def _svc(sqlite_db, rows):
    shop = FakeShopping(items=_items(rows))
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=RecipeChat(statement_factory=str),
                      food_tips=lambda t: {"food": "딸기", "tips": ["일반 정보 한 줄이에요"]})
    return svc, shop


def _md(res):
    return "\n".join(str((b.get("data") or {}).get("md", "")) for b in res["blocks"] if isinstance(b.get("data"), dict))


@pytest.mark.parametrize("text,kind", [("배추는 이미 샀어.", "have"), ("마늘이랑 액젓은 집에 있어.", "have"),
                                       ("젓갈 맛은 너무 강하지 않게.", "pref"), ("20kg 말고 10kg만 할래.", "kg"),
                                       ("양념은 만들어진 걸 사고 싶어.", "ready_made"), ("젓갈은 안 넣을래", "skip")])
def test_kimchi_intents(text, kind):
    assert convo_ctx.kimchi_intent(text)["kind"] == kind


@pytest.mark.parametrize("text", ["사과 추천해줘", "10kg 추천해줘", "김치 추천해줘", "배추 20kg 얼마야"])
def test_not_kimchi_intents(text):
    assert convo_ctx.kimchi_intent(text) is None


def test_kimchi_ctx_derived_from_shopping_start():
    state = {"turns": [{"text": "김장용 절임배추 20kg 추천해줘"}], "seen": [{"query": "절임배추 20kg", "cards": []}],
             "said_kg": {"절임배추": 20.0}}
    ctx = convo_ctx.kimchi_ctx(state)
    assert ctx["kimchi"] == "배추김치" and ctx["main_kg"] == 20.0 and "절임배추" in ctx["shown"]
    assert convo_ctx.kimchi_ctx({"turns": [{"text": "사과 추천"}], "seen": [{"query": "사과"}]}) is None


def test_kimchi_conversation_started_by_shopping(sqlite_db):
    svc, shop = _svc(sqlite_db, BAECHU)
    sid = svc.handle(None, message="김장용 절임배추 20kg 추천해줘")["session_id"]
    res = svc.handle(sid, message="김치 속재료도 추천해 줘")
    assert res["stage"] == "kimchi_stuffing" and "절임배추 20kg" in _md(res)
    res = svc.handle(sid, message="배추는 이미 샀어.")
    assert res["stage"] == "kimchi_have" and "절임배추는 구매 목록에서 뺐어요" in _md(res) and "20kg 기준" in _md(res)
    n = len(shop.calls)
    res = svc.handle(sid, message="마늘이랑 액젓은 집에 있어.")
    md = _md(res)
    assert res["stage"] == "kimchi_have" and len(shop.calls) == n
    assert "**마늘·액젓**은 있는 재료로" in md and "**마늘은 대략 얼마나 있으세요?**" in md   # 2026-12-09 GPT 검토
    res = svc.handle(sid, message="젓갈 맛은 너무 강하지 않게.")
    assert res["stage"] == "kimchi_pref" and "젓갈은 그 분량보다 줄여서" in _md(res)
    res = svc.handle(sid, message="20kg 말고 10kg만 할래.")
    md = _md(res)
    assert res["stage"] == "kimchi_plan" and "절임배추 10kg**으로 바꿨어요" in md and "앞의 20kg 기준과 섞지 않을게요" in md
    res = svc.handle(sid, message="양념은 만들어진 걸 사고 싶어.")
    assert "완성 김장양념" in _md(res) and "배추 10kg에 맞는지" in _md(res)
    assert shop.calls[-1][0] == "김장양념"


def test_wrap_fruit_keeps_use(sqlite_db):
    svc, shop = _svc(sqlite_db, STRAW)
    sid = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")["session_id"]
    res = svc.handle(sid, message="딸기는 단 게 좋아.")
    md = _md(res)
    assert "**인절미**에 넣을 딸기라는 목적은 유지하고 **단맛 선호**를 반영할게요" in md
    res = svc.handle(sid, message="잼은 안 넣을 거야.")
    md = _md(res)
    assert res["stage"] == "wrap_skip" and "**딸기잼**은 재료와 구매 목록에서 뺄게요" in md and "생딸기를 인절미에" in md


def test_first_turn_purpose_lead():
    got = purpose.detect("샐러드에 넣을 단감 추천해 줘", "단감")
    md, _chips = purpose.render("단감", got, {"cards": [{"title": "아삭 단감 3kg", "weight_g": 3000, "rank": 1}]}, first=True)
    assert md.startswith("**샐러드용 단감**을 찾으셨어요") and "**후보에서 상품명으로 볼 수 있는 것** ① '아삭'" in md


# ── 2026-12-08 사용자: '지금 조건'을 화면에도 ─────────────────────────────────────────


def _conds(res):
    got = [b["data"]["items"] for b in res["blocks"] if b.get("type") == "conditions"]
    return got[0] if got else None


def test_conditions_block_follows_kimchi_conversation(sqlite_db):
    svc, _shop = _svc(sqlite_db, BAECHU)
    sid = svc.handle(None, message="김장용 절임배추 20kg 추천해줘")["session_id"]
    assert _conds(svc.handle(sid, message="김치 속재료도 추천해 줘")) == ["절임배추 20kg", "직접 담그기"]
    svc.handle(sid, message="배추는 이미 샀어.")
    res = svc.handle(sid, message="마늘이랑 액젓은 집에 있어.")
    assert _conds(res) == ["절임배추 20kg", "직접 담그기", "절임배추 구매 완료", "마늘·액젓 있음"]
    res = svc.handle(sid, message="젓갈 맛은 너무 강하지 않게.")
    assert "젓갈 맛 덜 진하게" in _conds(res)
    res = svc.handle(sid, message="20kg 말고 10kg만 할래.")
    c = _conds(res)
    assert c[0] == "절임배추 10kg" and "마늘·액젓 있음" in c and "젓갈 맛 덜 진하게" in c   # 바꾼 것만 바뀜
    res = svc.handle(sid, message="양념은 만들어진 걸 사고 싶어.")
    assert "완성 양념" in _conds(res) and "직접 담그기" not in _conds(res)


def test_conditions_block_for_wrap_and_purpose(sqlite_db):
    svc, _shop = _svc(sqlite_db, STRAW)
    sid = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")["session_id"]
    assert _conds(svc.handle(sid, message="딸기는 단 게 좋아.")) == ["인절미용 딸기", "생딸기 그대로", "단맛 선호 · 신맛 적게"]
    assert _conds(svc.handle(sid, message="잼은 안 넣을 거야."))[-1] == "잼 빼기"


def test_plain_shopping_has_no_conditions(sqlite_db):
    svc, _shop = _svc(sqlite_db, STRAW)
    assert _conds(svc.handle(None, message="딸기 추천해줘")) is None


# ── 2026-12-09 준비 목록 3단계: 생딸기 인절미를 준비 목록에 비춘다 (옛 경로 답은 그대로) ─────────────
def test_wrap_mirrors_into_plan_and_filters_excluded(sqlite_db):
    from app.services.chat import prep_plan

    svc, shop = _svc(sqlite_db, STRAW)
    sid = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")["session_id"]
    svc.handle(sid, message="딸기는 단 게 좋아.")
    res = svc.handle(sid, message="잼은 안 넣을 거야.")
    assert res["stage"] == "wrap_skip"                                             # 옛 경로 답 그대로
    state, _rev, _ok = svc._load(sid)
    plan = state["plan"]
    assert plan["dish"]["name"] == "딸기 인절미" and plan.get("mirror")
    straw = prep_plan.item(plan, "딸기")
    assert {"kind": "exclude", "value": "잼", "source": "user"} in straw["must"]
    assert any(p["kind"] == "taste" and p["source"] == "user" for p in straw["prefer"])   # 맛 선호는 필수 아님
    assert any(p["source"] == "dish_rule" and p["value"] == "한입 크기" for p in straw["prefer"])
    assert prep_plan.wants_to_make("딸기 인절미 만들고 싶어") is None               # 이전 중 — 준비 시작은 옛 경로


def test_wrap_plan_does_not_change_other_answers(sqlite_db):
    svc, shop = _svc(sqlite_db, STRAW)
    sid = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")["session_id"]
    res = svc.handle(sid, message="더 저렴한 걸로")
    assert "딸기 인절미용" not in _md(res)                                       # 미러 준비 목록은 첫 줄을 바꾸지 않음


def test_wrap_variety_list_drops_excluded_and_records_checks(sqlite_db):
    from app.services.chat import prep_plan

    rows = STRAW + [("설향 딸기잼 500g", 6900), ("금실 딸기잼 수제", 8900)]
    svc, shop = _svc(sqlite_db, rows)
    sid = svc.handle(None, message="인절미에 넣을 딸기 추천해 줘")["session_id"]
    svc.handle(sid, message="잼은 안 넣을 거야.")
    res = svc.handle(sid, message="딸기 추천해 줘")
    titles = [i["title"] for b in res["blocks"] if b["type"] == "product_list" for i in b["data"]["items"]]
    assert titles and not any("잼" in t for t in titles)
    state, _rev, _ok = svc._load(sid)
    shown = prep_plan.item(state["plan"], "딸기")["shown"]
    if any("딸기잼" in r for r, _p in rows) and "**잼** 표기 상품" in _md(res):
        assert shown and all(r["check"]["result"] == "충족" for r in shown[-1]["rows"])
    assert shown and shown[-1]["rows"][0]["check"]["conds"][0]["source"] == "상품명"


# ── 3단계 나머지: 김장 비추기 · 두 경로 비교 기록 ──────────────────────────────────
def test_kimchi_mirrors_into_plan_and_shadow_agrees(sqlite_db):
    import json

    from app.services.chat import plan_shadow, prep_plan

    svc, shop = _svc(sqlite_db, [("절임배추 20kg", 59000), ("고춧가루 1kg", 30000)])
    sid = svc.handle(None, message="절임배추 20kg 사서 김장하려고 해")["session_id"]
    svc.handle(sid, message="전라도식으로 할게")
    svc.handle(sid, message="마늘은 집에 있어")
    state, _rev, _ok = svc._load(sid)
    ctx = state.get("kimchi_ctx") or {}
    plan = state.get("plan")
    assert plan and plan.get("mirror") and plan["dish"]["name"] == "김장"
    assert plan["basis"]["value"] == ctx.get("main_kg") == 20
    assert (plan.get("style") or {}).get("region") == ctx.get("region")
    assert prep_plan.item(plan, "마늘")["status"] == "have_unknown"
    rows = [json.loads(x) for x in plan_shadow.PATH.read_text(encoding="utf-8").splitlines()]
    assert rows and all(r["dish"] == "김장" for r in rows) and rows[-1]["same"] is True
    dumped = json.dumps(rows, ensure_ascii=False)
    assert "김장하려고" not in dumped and "절임배추 20kg" not in dumped                  # 문장·상품명은 남기지 않음


def test_user_started_plan_is_not_overwritten_by_mirror(sqlite_db):
    from app.services.chat import prep_plan

    st = {"plan": prep_plan.new_plan("알리오 올리오", 1), "wrap_dish": {"food": "딸기", "use": "인절미", "no": ["잼"]}}
    assert prep_plan.mirror(st)["plan"]["dish"]["name"] == "알리오 올리오"


def test_shadow_report_summary():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("rep", Path("scripts/plan_shadow_report.py"))
    rep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rep)
    rows = [{"dish": "김장", "same": True, "checks": {}}] * 30 + [{"dish": "딸기 인절미", "same": False, "old": {}, "plan": {}}]
    s = rep.summarize(rows)
    assert s["김장"]["ready"] is True and s["딸기 인절미"]["ready"] is False
