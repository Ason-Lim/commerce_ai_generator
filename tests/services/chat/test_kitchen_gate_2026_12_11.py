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
    assert "없음(구매 미정): 쪽파" in s and "있음(양 미확인)" not in s and "식용유" not in s.split("준비 재료")[0]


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
    assert "없음(구매 미정): 쪽파" in flat(r["blocks"])
    r = svc2.handle(sid, message="처음 부터 눅눅해요")
    assert r["stage"] == "cooking_tip"


def test_pdf_1309_exact_flow(make_service, shopping):
    """13:09 사용자 PDF 원문 그대로 (레시피 없음) — 넷 다 상품을 찾지 않고, 부정형 '지글지글하지 않아'는 '조용'으로."""

    def mk(t, p, i):
        return {
            "product_name": t,
            "price": p,
            "product_url": f"https://www.coupang.com/vp/products/{i}",
            "platform_name": "coupang",
        }

    shopping.items = [
        mk("백설 바삭 부침가루", 3910, 1),
        mk("백설 부침가루", 5500, 2),
        mk("삼양사 큐원 참부침가루 1kg 1box( 1kg X 10봉) / 부침개/ 전/, 1kg, 10개", 22000, 3),
        mk("곰표 노릇노릇 고소하고 쫄깃한 부침가루", 15860, 4),
    ]
    svc = make_service()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    n = len(shopping.calls)
    r = svc.handle(sid, message="처음 부터 눅눅해요.")
    assert r["stage"] == "cooking_tip" and "부사" not in flat(r["blocks"])
    r = svc.handle(sid, message="반죽을 올려도 지글지글하지 않아.")
    assert r["stage"] == "cooking_tip" and "예열" in flat(r["blocks"]), flat(r["blocks"])[:300]
    r = svc.handle(sid, message="지금 조건 정리해 줘.")
    s = flat(r["blocks"])
    assert r["stage"] == "summary" and "한동안 조용" in s and "바로 지글지글" not in s
    assert len(shopping.calls) == n


def test_pdf_1319_long_flow_with_recipe(recipe_svc):
    """13:19 사용자 PDF '부족한 재료만 보여줘' 원문 순서 (레시피를 중간에 엶)."""
    svc, shop = recipe_svc
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    assert svc.handle(sid, message="처음 부터 눅눅해요.")["stage"] == "cooking_tip"
    assert svc.handle(sid, message="반죽을 올려도 지글지글하지 않아.")["stage"] == "cooking_tip"
    assert svc.handle(sid, message="지금 조건 정리해 줘.")["stage"] == "summary"
    r = svc.handle(sid, message="해물파전 AI 레시피 만들어 줘")
    assert _card(r) is not None
    seen = []
    for msg, want in [
        ("처음부터 눅눅하고 가운데가 축축해.", "cooking_tip"),
        ("가루는 바꾸지 않고 해결하고 싶어.", "cooking_tip"),
        ("소스 말고 굽는 방법만 간단히 알려줘.", "cooking_tip"),
    ]:
        r = svc.handle(sid, message=msg)
        seen.append(flat(r["blocks"]))
        assert r["stage"] == want, (msg, r["stage"], seen[-1][:200])
    assert "어느 쪽인지 잘 모르겠어요" not in seen[1]
    for msg in [
        "해물파전 2인분 준비할래",
        "쪽파랑 식용유는 집에 있어.",
        "쪽파는 사실 집에 없어.",
        "확인해 보니 오징어도 냉동실에 200g 있네.",
    ]:
        r = svc.handle(sid, message=msg)
        s = flat(r["blocks"])
        seen.append(s)
        assert "소스 말고" not in s and "쪽파는은" not in s and "(으)로" not in s, (msg, s[:300])
    assert "쪽파는 목록의 **실파**로 적었어요" in seen[-2]
    assert "이미 **2인분**" in seen[3] and "몇 인분으로 바꿀까요" not in seen[3]
    n = len(shop.calls)
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘.")["blocks"])
    assert "없음(구매 미정): 실파" in s and "있음: 오징어 200g" in s and "식용유" in s and "조리 상담" in s, s[:400]
    r = svc.handle(sid, message="부족한 재료만 보여줘.")
    assert "부족한 재료만" not in [q for q, *_ in shop.calls[n:]] and r["stage"] == "shortage", r["stage"]
    s = flat(r["blocks"])
    # 13:27 GPT 검토: 살 재료는 없다고 한 것만, 양을 말한 재료는 필요량과 나란히, 확인 전은 부족으로 보지 않는다
    # 15:49 GPT 검토: 구매 필요 · 충분(같은 단위로 비교) · 확인 전으로 나눈다
    assert "구매 필요**: 실파 100g — 집에 없다고 하셨어요" in s and "충분: 오징어 (있음 200g · 필요 150g)" in s
    assert "부족으로 보지 않았어요" in s and "새우" not in s.split("구매 필요")[1].split("\\n")[0]
    assert "겉은 바삭한데" not in seen[0] and "팬 예열" in seen[0]
    assert "팬 예열" in seen[1] and "팬 예열" in seen[2]


def test_pdf_1352_no_reask_and_plate_after_start(make_service, shopping):
    """13:52 사용자 PDF '접시에 놓으면 눅눅해' — 들은 증상·조건은 다시 묻지 않고, '처음부터' 뒤 '접시에서도'는 둘 다로."""
    shopping.items = _flour()
    svc = make_service()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="처음부터 눅눅하고 가운데가 축축해.")
    svc.handle(sid, message="가루는 바꾸지 않고 해결하고 싶어.")
    r = svc.handle(sid, message="소스 말고 굽는 방법만 간단히 알려줘.")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "처음부터 눅눅한가요" not in s and "앞서 말씀하신 증상" in s
    chips = [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert "처음부터 눅눅해" not in chips and "가루는 지금 있는 걸 쓸 거야" not in chips
    r = svc.handle(sid, message="수증기 빼기는 어떻게 해요?")  # 14:24 화면: 들은 증상 기억 상태(질문 없음)에서
    assert r["stage"] == "cooking_tip" and "철망" in flat(r["blocks"])
    r = svc.handle(sid, message="접시에 놓으면 눅눅해")
    assert r["stage"] == "cooking_tip" and "둘 다라면" in flat(r["blocks"]), flat(r["blocks"])[:300]
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "증상: " in s and "처음부터 눅눅" in s and "접시에서 눅눅" in s


@pytest.mark.parametrize(
    "text",
    ["해물파전을 했는데 처음부터 눅눅하고 가운데가 축축해", "김치전 처음부터 눅눅해요", "감자전이 가운데가 축축해"],
)
def test_dish_in_sentence_is_not_asked_again(make_service, shopping, text):
    """14:16 사용자 화면: 새 대화 첫 말에 요리 이름이 있는데 '어떤 요리를 만들고 계신가요?'로 되물었다."""
    svc = make_service()
    n = len(shopping.calls)
    r = svc.handle(None, message=text)
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "어떤 요리를 만들고 계신가요" not in s and len(shopping.calls) == n, s[:200]
    if "해물파전" in text:
        # 2026-12-14 사용자 검토: 두 증상을 받고, 원인 안내보다 지금 상태(굽는 중·다 구움·다음에)를 먼저 묻는다
        assert "처음부터 눅눅했고 가운데도 축축했군요" in s and "굽는 중인가요" in s


@pytest.mark.parametrize(
    "q,word",
    [
        ("수증기 빼기는 어떻게 해요?", "철망"),
        ("팬 예열은 어떻게 해요?", "조금 떨어뜨려"),
        ("얇게 펴기는 무슨 뜻이야?", "몰리지 않게"),
    ],
)
def test_howto_after_tip(make_service, shopping, q, word):
    """14:24 사용자: 답에 쓴 요령('수증기 빼기')을 물으면 레시피 만들기로 빠지지 않고 풀어서 답한다."""
    shopping.items = _flour()
    svc = make_service()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="해물 파전을 빠삭하게 구울려고 하는데 팁을 줘")  # 질문(pending)이 남은 상태
    n = len(shopping.calls)
    r = svc.handle(sid, message=q)
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and word in s and "AI 제안 레시피" not in s and len(shopping.calls) == n, s[:300]


@pytest.mark.parametrize("q", ["새미네부엌 레시피 연구소가 뭐야?", "세미네부엌 링크 줘", "새미네부엌이 어디예요?"])
def test_source_question_gives_link_not_partner(make_service, shopping, q):
    svc = make_service()
    n = len(shopping.calls)
    r = svc.handle(None, message=q)
    s = flat(r["blocks"])
    assert "제휴한 곳이 아니에요" in s and "https://www.semie.cooking/recipe-lab" in s and len(shopping.calls) == n


def test_source_brand_product_is_still_shopping():
    from app.services.chat import cooking_tip as T

    assert not T.source_question("새미네부엌 진간장 추천해 줘")


# ── 14:35 사용자 질문: 해물파전에만? → 다른 요리(마른오징어무국)에도 같은 흐름 ─────────────────

SOUP = {
    "title": "마른오징어무국",
    "summary": "마른오징어와 무로 시원하게 끓인 국입니다.",
    "servings": "2인분",
    "ingredients": [
        {"name": "마른오징어", "amount": "50g"},
        {"name": "무", "amount": "200g"},
        {"name": "대파", "amount": "30g"},
        {"name": "다진 마늘", "amount": "1작은술"},
        {"name": "국간장", "amount": "1큰술"},
        {"name": "물", "amount": "800mL"},
    ],
    "tools": ["냄비", "도마", "칼", "가위"],
    "steps": [
        "마른오징어는 가위로 먹기 좋게 잘라 물에 10분 불려 주세요.",
        "무는 나박썰고 대파는 송송 썰어 주세요.",
        "냄비에 물과 무, 마른오징어를 넣고 센 불에서 끓여 주세요.",
        "끓어오르면 중불로 15분 끓이고 다진 마늘, 국간장으로 간해 주세요.",
        "대파를 넣고 1분 더 끓여 주세요.",
    ],
    "tips": ["오징어를 불리면 국물이 부드러워요."],
}


def test_same_flow_for_another_dish_soup(sqlite_db):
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

        def __call__(self, q, p, s):
            self.calls.append(q)
            return {"items": [], "summary": "ok"}

    def ident(_t):
        return {"known": True, "what": "국", "core_ingredients": ["마른오징어", "무"], "method": "끓이기"}

    disc = RD.D.Discovery(
        RD.D.NaverSearch("id", "secret", http_get=RD.FakeNaver({"blog": []})), RD.fake_llm, now=lambda: RD.NOW
    )
    ai = AI.AiRecipes(lambda _t: SOUP, db=sqlite_db, statement_factory=str, model="m", identifier=ident)
    shop = Shop()
    chat = RecipeChat(
        statement_factory=str,
        catalog_provider=RD.StaticCatalog(RD.load_json(RD.FIXTURE)),
        discovery=disc,
        ai_recipes=ai,
    )
    svc = ChatService(sqlite_db, shopping=shop, recipe_chat=chat)
    sid = svc.handle(None, message="마른오징어무국 레시피 알려줘")["session_id"]
    r = svc.handle(sid, message="무는 사실 집에 없어")
    assert "무는은" not in flat(r["blocks"])
    svc.handle(sid, message="확인해 보니 마른오징어도 냉동실에 1마리 있네")
    svc.handle(sid, message="대파는 빼 줘")
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "마른오징어무국" in s and "있음: 마른오징어 1마리" in s and "없음(구매 미정): 무" in s and "뺌: 대파" in s
    n = len(shop.calls)
    r = svc.handle(sid, message="부족한 재료만 보여줘")
    s = flat(r["blocks"])
    assert r["stage"] == "shortage" and "구매 필요**: 무 200g" in s and len(shop.calls) == n
    # 15:49 GPT 검토 ⑫: 1마리 ↔ 50g — 단위가 달라 충분한지 판단하지 않는다
    assert "양 확인 필요**: 마른오징어 — 있음 1마리 · 필요 50g. 단위가 달라" in s and "제외: 대파" in s
    r = svc.handle(sid, message="처음부터 눅눅해요")  # 전 굽기 상담은 국에 내밀지 않는다
    assert "굽는 초반" not in flat(r["blocks"])


def test_soup_symptom_without_recipe_is_not_pan_advice(make_service, shopping):
    from app.services.chat import cooking_tip as T

    assert (
        T.pan_dish("해물파전")
        and T.pan_dish("김치전")
        and not T.pan_dish("마른오징어무국")
        and not T.pan_dish("김치찌개")
    )


def test_late_chip_answer_is_read_as_correction(make_service, shopping):
    """14:35 사용자 화면: '바로 지글지글했어' 답한 뒤 앞 버튼 '한동안 조용했어'를 누르자 첫 인사말이 나왔다."""
    shopping.items = _flour()
    svc = make_service()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    svc.handle(sid, message="처음 부터 눅눅해요.")
    r = svc.handle(sid, message="바로 지글지글했어")
    assert r["stage"] == "cooking_tip"
    n = len(shopping.calls)
    r = svc.handle(sid, message="한동안 조용했어")
    s = flat(r["blocks"])
    assert (
        r["stage"] == "cooking_tip"
        and "아까 답을 고치신 건가요" in s        # 2026-12-16: 정정인지 새로 부친 장인지 모르면 덮어쓰지 않고 묻는다
        and svc._load(sid)[0]["cook_tip"]["answers"]["sizzle"] == "sizzled"
        and "안녕하세요" not in s
        and len(shopping.calls) == n
    )
    assert "고쳤어요" in flat(svc.handle(sid, message="아까 답을 고칠게")["blocks"])
    assert "한동안 조용" in flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])


# ── 15:49 GPT 검토 반영 ────────────────────────────────────────


def _pajeon(make_service, shopping):
    shopping.items = _flour()
    svc = make_service()
    sid = svc.handle(None, message="집에서 해물파전 만들려고 해. 부침가루 추천해 줘.")["session_id"]
    return svc, sid


def test_none_vs_exclude_then_reinclude_keeps_none(make_service, shopping):
    """⑪ 없음 → 제외 → 다시 넣기: 다시 넣어도 '있음'이 되지 않고 살 재료로 돌아온다."""
    svc, sid = _pajeon(make_service, shopping)
    svc.handle(sid, message="쪽파는 없어.")
    r = svc.handle(sid, message="아니, 쪽파는 아예 안 넣을래.")
    rows = {x["name"]: x["state"] for b in r["blocks"] if b["type"] == "ingredient_actions" for x in b["data"]["rows"]}
    ctx = D.current(svc._load(sid)[0])
    assert D.said(ctx, "exclude") == ["쪽파"] and not ({"아니", "아예"} & set(rows)), (rows, ctx)
    assert "살 재료에서도 뺐어요" in flat(r["blocks"])
    r = svc.handle(sid, message="다시 넣어 줘.")
    s = flat(r["blocks"])
    assert r["stage"] == "dish_fix" and "앞서 집에 없다고 하셨으니 쪽파는 '없음'으로 둘게요" in s, s[:300]
    s = flat(svc.handle(sid, message="부족한 재료만 보여줘")["blocks"])
    assert "구매 필요**: 쪽파" in s


def test_same_button_twice_changes_nothing(make_service, shopping):
    svc, sid = _pajeon(make_service, shopping)
    svc.handle(sid, message="처음 부터 눅눅해요.")
    svc.handle(sid, message="한동안 조용했어")
    r = svc.handle(sid, message="한동안 조용했어")
    s = flat(r["blocks"])   # 2026-12-14: 같은 답 다시 → 한 번만 반영 (문구는 _cook_ref_turn)
    assert "이미 그렇게 기록해 두었어요" in s or "조건으로 볼게요" in s


def test_switch_dish_keeps_conditions_apart(make_service, shopping):
    """⑩ 파전 → 마른오징어무국: 파전의 '가루 그대로'·조리 상담이 국 정리에 들어가지 않는다."""
    svc, sid = _pajeon(make_service, shopping)
    svc.handle(sid, message="처음 부터 눅눅해요.")
    svc.handle(sid, message="가루는 바꾸지 않고 해결하고 싶어.")
    r = svc.handle(sid, message="파전은 그만하고 마른오징어무국 준비할래.")
    s = flat(r["blocks"])
    assert r["stage"] == "dish_switch" and "마른오징어무국**으로 바꿀게요" in s and "해물파전 쪽에 남겨" in s, s[:300]
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "마른오징어무국" in s and "조리 상담" not in s and "가루 그대로" not in s and "증상" not in s
    r = svc.handle(sid, message="부족한 재료만 보여줘")
    assert r["stage"] == "shortage" and "해물파전" not in flat(r["blocks"])


def test_done_pancake_gets_fix_now_first(make_service, shopping):
    """GPT 검토 2절: 이미 다 구운 전에는 지금 할 조치를 먼저, 예열은 다음 장 요령으로."""
    svc, sid = _pajeon(make_service, shopping)
    r = svc.handle(sid, message="다 구웠는데 가운데가 축축해")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "지금 있는 전은" in s and s.index("지금 있는 전은") < s.index("다음 장")


def test_one_sentence_many_facts(make_service, shopping):
    """'가루는 그대로 쓰고, 가운데가 축축하니까 굽는 방법만 알려줘' — 조건·증상을 함께 남긴다."""
    svc, sid = _pajeon(make_service, shopping)
    r = svc.handle(sid, message="가루는 그대로 쓰고, 가운데가 축축하니까 굽는 방법만 알려줘")
    assert r["stage"] == "cooking_tip"
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "지금 가루 그대로" in s and "가운데 축축" in s, s[:500]


def test_amount_compare_units():
    from app.services.chat import dish_ctx as D

    assert D.compare_amount("200g", "150g") == "enough"
    assert D.compare_amount("100g", "150g") == "short:50g"
    assert D.compare_amount("1마리", "50g") == "unknown"
    assert D.compare_amount("0.5kg", "300g") == "enough"
    assert D.compare_amount("200mL", "1큰술") == "unknown"


# ── 2026-12-12 재료 기록 통합: 레시피 재고 기록(DB)을 준비 재료·요약·부족한 재료가 함께 본다 ─────────────


def test_recipe_card_buttons_show_in_summary_and_shortage(recipe_svc):
    """레시피 카드의 '구매해야 돼요'(→ '실파 부족해요')와 남은 양('오징어 200g 있어요')은 레시피 흐름이 받는다.
    예전에는 준비 재료 기록에 없어서 요약·부족한 재료에 빠졌다 — 이제 같은 기록을 본다."""
    svc, shop = recipe_svc
    sid, r = _open_recipe(svc)
    assert _card(r) is not None
    svc.handle(sid, message="실파 부족해요")
    svc.handle(sid, message="오징어 200g 있어요")
    svc.handle(sid, message="새우는 빼 줘")
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "부족: 실파" in s and "있음: 오징어 200g" in s and "뺌: 새우" in s, s[:600]
    assert "부족" in s  # 준비 재료 카드도 같은 기록
    s = flat(svc.handle(sid, message="부족한 재료만 보여줘")["blocks"])
    assert "구매 필요**: 실파 100g — 부족하다고 하셨어요" in s and "충분: 오징어 (있음 200g · 필요 150g)" in s
    assert "제외: 새우" in s


def test_recipe_record_not_applied_after_switch(recipe_svc):
    svc, shop = recipe_svc
    sid, _r = _open_recipe(svc)
    svc.handle(sid, message="실파 부족해요")
    svc.handle(sid, message="파전은 그만하고 마른오징어무국 준비할래.")
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "부족" not in s and "마른오징어무국" in s and '"rows": []' not in s
