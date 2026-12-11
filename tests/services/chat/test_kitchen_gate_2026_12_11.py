"""2026-12-11 사용자 PDF '지금 조건 정리해 줘' — 고정 회귀 시험 + 변형 묶음 (재발 방지 1·2).

어제(12-10) 고친 문장이 오늘 다시 틀어진 까닭: 시험이 '레시피 없음 · AI 질문 직후 · 붙여 쓴 말'만 다뤘다.
여기서는 같은 문장을 레시피 있음/없음 × AI 질문 직후/아님 × 띄어쓰기·채움말 × 뺐음/안 뺐음으로 돌린다.
판정은 app/services/chat/kitchen_gate.py 한 곳.
"""

from __future__ import annotations

import json

import pytest

from app.services.chat import dish_ctx as D, kitchen_gate as G
from tests.services.chat import test_recipe_discover as RD

PAJEON = {
    "title": "해물파전",
    "summary": "실파와 해물을 듬뿍 넣어 바삭하게 부치는 해물파전입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "실파", "amount": "100g"},
        {"name": "오징어", "amount": "150g"},
        {"name": "새우", "amount": "100g"},
        {"name": "부침가루", "amount": "150g"},
        {"name": "달걀", "amount": "1개"},
        {"name": "물", "amount": "200mL"},
        {"name": "식용유", "amount": "4큰술"},
    ],
    "tools": ["볼", "프라이팬", "뒤집개"],
    "steps": [
        "볼에 부침가루와 물, 달걀을 넣고 섞어 반죽을 만들어 주세요.",
        "실파는 팬 길이로 자르고 오징어와 새우는 잘게 썰어 주세요.",
        "프라이팬에 식용유를 넉넉히 두르고 중불로 달군 뒤 실파를 깔고 반죽과 해물을 올려 주세요.",
        "가장자리가 노릇해지면 뒤집개로 뒤집어 3~4분 더 부쳐 주세요.",
    ],
    "tips": ["반죽은 차갑게 하면 더 바삭해요."],
}


def flat(x):
    return json.dumps(x, ensure_ascii=False)


def _flour():
    return [
        {
            "product_name": "백설 부침가루, 1kg",
            "price": 5000,
            "product_url": "https://s.example.com/1",
            "platform_name": "coupang",
        }
    ]


@pytest.fixture
def recipe_svc(sqlite_db):
    import sqlite3

    from app.services.chat.service import ChatService
    from app.services.recipe_chat import ai_recipe as AI
    from app.services.recipe_chat.service import RecipeChat

    raw = sqlite3.connect(sqlite_db.path)
    raw.executescript(
        "CREATE TABLE IF NOT EXISTS recipe_easy_view (recipe_id TEXT, content_hash TEXT, prompt_version TEXT, "
        "view_json TEXT, model TEXT, UNIQUE(recipe_id, content_hash, prompt_version));"
    )
    raw.close()

    class Shop:
        def __init__(self):
            self.calls = []

        def __call__(self, query, priority, session_id):
            self.calls.append((query, priority, session_id))
            return {"items": _flour(), "summary": "ok"}

    def identify(_text):
        return {
            "known": True,
            "what": "해물과 파를 넣어 부치는 전",
            "core_ingredients": ["실파", "부침가루"],
            "method": "팬에 부치기",
        }

    disc = RD.D.Discovery(
        RD.D.NaverSearch("id", "secret", http_get=RD.FakeNaver({"blog": []})), RD.fake_llm, now=lambda: RD.NOW
    )
    ai = AI.AiRecipes(lambda _t: PAJEON, db=sqlite_db, statement_factory=str, model="test-model", identifier=identify)
    chat = RecipeChat(
        statement_factory=str,
        catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)),
        discovery=disc,
        ai_recipes=ai,
    )
    shop = Shop()
    return ChatService(sqlite_db, shopping=shop, recipe_chat=chat), shop


def _open_recipe(svc):
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    r = svc.handle(sid, message="해물파전 AI 레시피 만들어 줘")
    if not any(b["type"] == "recipe_card" for b in r["blocks"]):
        r = svc.handle(sid, message="해물파전 레시피 알려줘")
    return sid, r


def _card(res):
    return next((b["data"] for b in res["blocks"] if b["type"] == "recipe_card"), None)


# ── 1. 고정 회귀: 오늘 PDF 순서 그대로 (레시피 열림) ──────────────────────────


def test_pdf_flow_with_recipe_open(recipe_svc):
    svc, shop = recipe_svc
    sid, r = _open_recipe(svc)
    assert _card(r) is not None, [b["type"] for b in r["blocks"]]
    n = len(shop.calls)

    r = svc.handle(sid, message="처음 부터 눅눅해요.")  # AI 질문 없이 증상만 — 레시피 화면이어도 조리 상담
    assert r["stage"] == "cooking_tip", r["stage"]
    assert "레시피와 관련해 무엇을" not in flat(r["blocks"])

    r = svc.handle(sid, message="쪽파 사실 집에 없어")  # 채움말 · 레시피 이름은 '실파'
    s = flat(r["blocks"])
    assert r["stage"] != "cooking_tip" and r["stage"] != "recipe_unclear", r["stage"]
    assert "사실" not in [x.get("name") for x in (_card(r) or {}).get("ingredients", [])]
    assert "레시피와 관련해 무엇을" not in s
    ctx = D.current(svc._load(sid)[0])
    if ctx is not None:
        assert "실파" in D.said(ctx, "none") and "사실" not in flat(ctx) and "집에" not in D.said(ctx, "none")

    r = svc.handle(sid, message="새우도 다시 넣을래.")  # 뺀 적 없음 — 이미 들어가 있다고
    assert r["stage"] == "dish_fix" and "빼지 않았어요" in flat(r["blocks"])

    r = svc.handle(sid, message="지금 조건 정리해 줘")
    s = flat(r["blocks"])
    assert r["stage"] == "summary" and "해물파전" in s and "실파" in s and "레시피와 관련해 무엇을" not in s
    # 레시피 화면의 '없어요'는 레시피 규칙대로 장보기 칸에 담으며 그 재료(실파)만 찾는다 — 그 밖의 검색은 없다
    assert [q for q, *_ in shop.calls[n:]] in ([], ["실파"]), shop.calls[n:]


# ── 2. 변형 묶음 ─────────────────────────────────────────────


@pytest.mark.parametrize("symptom", ["처음 부터 눅눅해요.", "처음부터 눅눅해요", "첨부터 눅눅해", "가운데가 축축해요"])
@pytest.mark.parametrize("after_tip", [True, False])
def test_symptom_without_recipe(make_service, shopping, symptom, after_tip):
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    if after_tip:
        svc.handle(sid, message="해물 파전을 빠삭하게 구울려고 하는데 팁을 줘")
    n = len(shopping.calls)
    r = svc.handle(sid, message=symptom)
    assert r["stage"] == "cooking_tip" and len(shopping.calls) == n, (symptom, r["stage"])


@pytest.mark.parametrize(
    "text,want",
    [
        ("쪽파 사실 집에 없어", ["쪽파"]),
        ("쪽파 실은 없어요", ["쪽파"]),
        ("쪽파는 확인해 보니 없네", ["쪽파"]),
        ("쪽파 집에 없어", ["쪽파"]),
        ("쪽파 없어", ["쪽파"]),
    ],
)
def test_filler_words_are_not_ingredients(make_service, shopping, text, want):
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    r = svc.handle(sid, message=text)
    card = next(b["data"] for b in r["blocks"] if b["type"] == "ingredient_actions")
    rows = {x["name"]: x["state"] for x in card["rows"]}
    assert r["stage"] == "dish_fix", (text, r["stage"])
    assert all(rows.get(w) == "none" for w in want) and not ({"사실", "집에", "실은", "확인"} & set(rows)), rows


@pytest.mark.parametrize("excluded_before", [True, False])
def test_reinclude(make_service, shopping, excluded_before):
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    if excluded_before:
        svc.handle(sid, message="새우는 빼 줘")
    r = svc.handle(sid, message="새우도 다시 넣을래.")
    s = flat(r["blocks"])
    assert r["stage"] == "dish_fix"
    assert ("다시 넣기로 했어요" in s) == excluded_before and ("빼지 않았어요" in s) == (not excluded_before)


def test_summary_without_recipe(make_service, shopping):
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파랑 식용유는 집에 있어.")
    svc.handle(sid, message="새우는 빼 줘")
    r = svc.handle(sid, message="지금 조건 정리해 줘")
    s = flat(r["blocks"])
    assert r["stage"] == "summary" and "해물파전" in s and "쪽파" in s and "새우" in s and "부침가루" in s


def test_summary_on_empty_conversation(make_service):
    r = make_service().handle(None, message="지금 조건 정리해 줘")
    assert r["stage"] == "summary" and "아직 정리할 조건이 없어요" in flat(r["blocks"])


# ── 3. 단위: 이름 맞춤 · 판정 ─────────────────────────────────


def test_alias_and_known_names():
    assert D.same("쪽파", "실파") and D.same("계란", "달걀") and D.same("부침가루", "부침가루(시판)")
    assert not D.same("새우", "오징어")
    ctx = {"dish": "해물파전", "recipe_items": ["실파", "오징어", "새우", "부침가루", "달걀", "식용유"]}
    assert D.known_names(ctx, ["쪽파"]) == ["실파"]
    assert D.known_names(ctx, ["사과"]) == []
    assert D._names("쪽파 사실 집에") == ["쪽파"]


def test_gate_does_not_take_recipe_edits():
    state = {
        "dish_ctx": {"dish": "해물파전", "have": [], "exclude": [], "none": [], "src": {}, "turn": 1},
        "recipe_id": "ai-x",
        "mode": "recipe",
    }
    assert G.judge("3인분으로 바꿔 줘", state) is None
    assert G.judge("처음 부터 눅눅해요", state)[0] == "cook"
    assert G.judge("지금 조건 정리해 줘", {})[0] == "summary"


# ── 4. GPT 검토 12:38 추가 기준 ─────────────────────────────


def test_symptom_without_active_dish_asks_which_dish(make_service, shopping):
    svc = make_service()
    n = len(shopping.calls)
    r = svc.handle(None, message="처음부터 눅눅해요")
    assert "어떤 요리를 만들고 계신가요" in flat(r["blocks"]) and len(shopping.calls) == n


def test_mapping_is_said_and_not_blind():
    assert not D.same("대파", "쪽파") and not D.same("카놀라유", "식용유")
    assert "실파" in D.mapping_note(["쪽파"], ["실파"]) and D.mapping_note(["새우"], ["새우"]) == ""


def test_recipe_mapping_note_in_reply(recipe_svc):
    svc, _shop = recipe_svc
    sid, _r = _open_recipe(svc)
    r = svc.handle(sid, message="쪽파 사실 집에 없어")
    assert "목록의 **실파**" in flat(r["blocks"])


def test_summary_only_said_facts_and_flip(make_service, shopping):
    """조건 번복(있음 → 없음) 뒤 요약은 마지막 말만 · 말하지 않은 식용유는 만들지 않는다."""
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파는 집에 있어")
    svc.handle(sid, message="쪽파 사실 없어")
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "없음(살 재료): 쪽파" in s and "있음(양 미확인)" not in s and "식용유" not in s.split("준비 재료")[0]


def test_reinclude_twice_no_duplicate(make_service, shopping):
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="새우는 빼 줘")
    svc.handle(sid, message="새우도 다시 넣을래")
    r = svc.handle(sid, message="새우도 다시 넣을래")
    assert "빼지 않았어요" in flat(r["blocks"])
    ctx = D.current(svc._load(sid)[0])
    assert D.said(ctx, "exclude") == [] and flat(ctx).count('"새우"') <= 2


def test_state_survives_reload(make_service, shopping):
    """새로고침 전·후 — 서버 기록이 기준이라 같은 세션으로 다시 열어도 조건이 그대로다."""
    svc = make_service()
    shopping.items = _flour()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="쪽파 사실 없어")
    svc2 = make_service()
    r = svc2.handle(sid, message="지금 조건 정리해 줘")
    assert "없음(살 재료): 쪽파" in flat(r["blocks"])
    r = svc2.handle(sid, message="처음 부터 눅눅해요")
    assert r["stage"] == "cooking_tip"
