"""2026-12-11 볶음·고기·생선·면 조리 상담 (dish_tip.py) — GPT 검토 15:49 ⑥⑦⑧⑨ 대화를 시험으로."""

from __future__ import annotations

import json

import pytest

from app.services.chat import dish_tip as T


def flat(x):
    return json.dumps(x, ensure_ascii=False)


def test_groups_and_names():
    assert T.group_of("볶음밥") == "stirfry" and T.group_of("스테이크") == "meat" and T.group_of("고등어") == "fish"
    assert T.group_of("파스타") == "noodle" and T.group_of("된장찌개") is None and T.group_of("해물파전") is None
    assert (
        T.dish_in("소고기가 질겨") == "소고기"
        and T.dish_in("볶음밥이 질어") == "볶음밥"
        and T.dish_in("오렌지 샐러드") is None
    )


def test_6_tough_meat_asks_method_then_no_longer_cooking(make_service, shopping):
    """⑥ 소고기가 질겨 → 구웠는지 끓였는지 묻기 → '팬에 구운 스테이크야' → 결 반대로 얇게 → '더 오래 구우면?' → 아니라고."""
    svc = make_service()
    r = svc.handle(None, message="소고기가 질겨")
    sid = r["session_id"]
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "팬에 구운 고기인가요" in s
    s = flat(svc.handle(sid, message="팬에 구운 스테이크야")["blocks"])
    assert "결을 가로질러" in s, s[:300]
    s = flat(svc.handle(sid, message="더 오래 구우면 부드러워져?")["blocks"])
    assert "더 질겨질 수 있어요" in s and len(shopping.calls) == 0


def test_7_fish_no_alcohol_then_grill_only(make_service, shopping):
    """⑦ 고등어 비린내 → '응. 술은 안 쓸 거야' → '굽는 방법만 알려줘' — 술·새 재료를 다시 권하지 않는다."""
    svc = make_service()
    r = svc.handle(None, message="고등어 비린내 줄이고 싶어")
    sid = r["session_id"]
    assert "물기를 잘 닦아" in flat(r["blocks"])
    s = flat(svc.handle(sid, message="응. 술은 안 쓸 거야.")["blocks"])
    assert "술(맛술·청주) 없이 할게요" in s
    r = svc.handle(sid, message="굽는 방법만 알려줘")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "굽는 방법만 말씀드릴게요" in s and "맛술" not in s and "향 재료" not in s


def test_8_fried_rice_soggy_then_burning(make_service, shopping):
    """⑧ 볶음밥이 질어 → '그런데 바닥은 타고 있어' — 센 불로 계속 볶으라는 말을 하지 않는다."""
    svc = make_service()
    r = svc.handle(None, message="볶음밥이 질어")
    sid = r["session_id"]
    assert "나눠서" in flat(r["blocks"])
    s = flat(svc.handle(sid, message="그런데 바닥은 타고 있어")["blocks"])
    assert "불부터 낮추세요" in s and "센 불로 계속 볶는 방법은 쓰지 않을게요" in s


def test_9_pasta_thin_sauce_then_noodles_done(make_service, shopping):
    """⑨ 파스타 소스가 묽어 → '면은 이미 푹 익었어' — 면과 함께 더 조리하라는 말을 반복하지 않는다."""
    svc = make_service()
    r = svc.handle(None, message="파스타 소스가 너무 묽어")
    sid = r["session_id"]
    assert "조금 더 조리해" in flat(r["blocks"])
    s = flat(svc.handle(sid, message="면은 이미 푹 익었어")["blocks"])
    assert "먼저 건져 두고" in s and "조금 더 조리해" not in s
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "파스타 조리 상담" in s and "소스가 묽음" in s and "면은 이미 익음" in s


@pytest.mark.parametrize(
    "q", ["닭가슴살 속이 안 익었어", "삼겹살 겉이 탔어", "갈치가 팬에 달라붙어", "파스타 면이 퍼졌어"]
)
def test_other_symptoms(make_service, shopping, q):
    r = make_service().handle(None, message=q)
    assert r["stage"] == "cooking_tip" and "조리 상담만 했어요" in flat(r["blocks"]) and len(shopping.calls) == 0


def test_product_request_still_shopping(make_service, shopping):
    shopping.items = [
        {
            "product_name": "스테이크용 소고기 300g",
            "price": 15000,
            "product_url": "https://www.coupang.com/vp/products/1",
            "platform_name": "coupang",
        }
    ]
    r = make_service().handle(None, message="질기지 않은 스테이크용 소고기 추천해 줘")
    assert r["stage"].startswith("shopping")
