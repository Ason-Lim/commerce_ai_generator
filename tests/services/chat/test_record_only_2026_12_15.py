"""2026-12-15 사용자 화면 영상 — 레시피 카드 재료 행 버튼(있어요·없어요·부족해요·양)은 기록만 한다.
누를 때마다 상품을 찾거나 장보기 칸으로 넘기지 않고, 모든 재료를 정한 뒤 화면이 한 번 '부족한 재료 상품 보여줘'를 보낸다."""

from tests.services.chat.test_kitchen_gate_2026_12_11 import flat
from tests.services.chat.test_octopus_shop_2026_12_14 import muneo_svc  # noqa: F401


def test_record_only_button_records_without_products(muneo_svc):  # noqa: F811
    svc, shop = muneo_svc
    sid = svc.handle(None, message="문어무국 2인분 레시피 알려줘")["session_id"]
    before = len(shop.calls)

    r = svc.handle(sid, message="삶은 문어 없어요", record_only=True)
    assert r["stage"] == "recipe_judgement" and not r.get("panel")
    assert len(shop.calls) == before  # 상품을 찾지 않음
    assert "장보기 칸에 상품을 담았어요" not in flat(r["blocks"])
    st = svc._load(sid)[0]
    assert "삶은 문어" in st["dish_ctx"]["none"]  # 기록은 그대로

    r = svc.handle(sid, message="무 있어요", record_only=True)
    assert len(shop.calls) == before

    # 다 정한 뒤 화면이 보내는 한 번의 부탁 — 이때만 상품을 찾는다
    r = svc.handle(sid, message="부족한 재료 상품 보여줘")
    assert r["stage"] == "recipe_products" and shop.calls[-1][0] == "삶은 문어"


def test_record_only_does_not_leak_to_next_turn(muneo_svc):  # noqa: F811
    svc, shop = muneo_svc
    sid = svc.handle(None, message="문어무국 레시피랑 살 재료 알려줘")["session_id"]
    svc.handle(sid, message="2인분")
    svc.handle(sid, message="무 없어요", record_only=True)
    r = svc.handle(sid, message="삶은 문어 없어요")  # 손님이 직접 쓴 말은 예전처럼 바로 상품
    assert r["stage"] == "recipe_shortage_shop" and shop.calls[-1][0] == "삶은 문어"


def test_absent_is_state_not_search_request(muneo_svc):  # noqa: F811
    """2026-12-15 GPT 검토: '없어요'는 보유 상태 — 구매 탐색을 말했을 때만 상품까지, '아직 찾지 마'면 기록만."""
    svc, shop = muneo_svc
    sid = svc.handle(None, message="문어무국 2인분 레시피 알려줘")["session_id"]
    r = svc.handle(sid, message="삶은 문어 없어요")
    assert r["stage"] == "recipe_judgement" and not shop.calls            # 장보기를 말한 적 없음 → 기록만
    assert "삶은 문어" in svc._load(sid)[0]["dish_ctx"]["none"]

    sid = svc.handle(None, message="문어무국 레시피랑 살 재료 알려줘")["session_id"]
    svc.handle(sid, message="2인분")
    r = svc.handle(sid, message="삶은 문어는 없지만 아직 상품은 찾지 마")
    assert not [c for c in shop.calls if c[0] == "삶은 문어"]               # 이번 말이 검색을 끔
    assert svc._load(sid)[0]["shop_intent"] is False
