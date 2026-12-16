"""2026-12-14 사용자 PDF('주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘' → '어떤 요리의 재료를 볼까요?') · GPT 검토.
기억에 요리가 없다고 묻기 전에 이번 문장에서 읽은 것(요리·시점·여유·목적)을 먼저 쓴다. 문구보다 상태·경로·검색 수를 본다."""

from app.services.kitchen import extract
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401

PDF = "주말에 여유 있게 문어무국 해 먹으려는데 레시피랑 살 재료 알려줘"


def test_reading():
    r = extract.read(PDF)
    assert r["dish"] == "문어무국" and r["stage"] == "plan" and r["when"] == "주말" and r["pace"] == "여유 있게"
    assert set(r["requests"]) == {"recipe", "buy_list"} and "symptoms" not in r and extract.plan_request(r)
    assert not extract.plan_request(extract.read("해물파전 레시피 알려줘"))  # 계획 말 없음 → 레시피 경로 그대로
    assert not extract.plan_request(extract.read("된장찌개 짜지 않은 된장 추천해 줘"))  # 상품 부탁
    assert "search" not in (extract.read("부족한 재료만 보여줘").get("requests") or [])
    assert extract.servings("2인분이야") == 2 and extract.servings("둘이 먹을 거야") == 2


def test_pdf_flow(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message=PDF)
    sid, s = r["session_id"], flat(r["blocks"])
    assert r["stage"] == "dish_plan" and "어떤 요리" not in s and "문어무국" in s and "주말" in s and "인분" in s
    st = svc._load(sid)[0]
    assert st["dish_ctx"]["dish"] == "문어무국" and not st["dish_ctx"]["have"]  # 보유를 지어내지 않음
    assert st["dish_ctx"]["plan"] == {"when": "주말", "pace": "여유 있게", "goals": ["recipe", "buy_list"]}
    assert not st["dish_ctx"].get("servings") and st["pending"]["type"] == "plan_servings"
    r = svc.handle(sid, message="2인분")
    assert r["stage"] == "recipe_guide" and any(b["type"] == "recipe_card" for b in r["blocks"])
    assert "2인분" in flat(r["blocks"]) and svc._load(sid)[0]["dish_ctx"]["servings"] == 2
    md = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "문어무국" in md and "주말 · 여유 있게 · 목적: 레시피 확인 + 구매 준비" in md
    assert not shop.calls


def test_servings_in_first_sentence(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="내일 저녁 김치찌개 3인분 끓이려고 하는데 레시피랑 장 볼 거 알려줘")
    assert r["stage"] == "recipe_guide" and "내일 저녁" in flat(r["blocks"]) and "3인분" in flat(r["blocks"])
    assert not shop.calls


def test_new_topic_closes_servings_question(recipe_svc):
    svc, _ = recipe_svc
    sid = svc.handle(None, message=PDF)["session_id"]
    svc.handle(sid, message="지금 조건 정리해 줘")
    assert not (svc._load(sid)[0].get("pending") or {}).get("type")


def test_unlisted_dish_prep_start(recipe_svc):
    svc, shop = recipe_svc
    r = svc.handle(None, message="문어무국 2인분 준비할래")
    assert r["stage"] == "dish_start" and not shop.calls
