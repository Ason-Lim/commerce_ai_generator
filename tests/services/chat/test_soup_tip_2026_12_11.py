"""2026-12-11 국·찌개 조리 상담 (soup_tip.py) — GPT 검토 15:49 ③④⑤ 대화 예시를 시험으로."""

from __future__ import annotations

import json

import pytest

from app.services.chat import soup_tip as S


def flat(x):
    return json.dumps(x, ensure_ascii=False)


def test_soup_dish_names():
    assert S.soup_dish("마른오징어무국") and S.soup_dish("된장찌개") and S.soup_dish("감자탕")
    assert not S.soup_dish("해물파전") and not S.soup_dish("오렌지 샐러드")
    assert S.dish_in("된장찌개가 너무 짜") == "된장찌개" and S.dish_in("오렌지 샐러드") is None


def test_bland_then_salt_already_then_water(make_service, shopping):
    """④ 싱거워 → '소금은 이미 넣었어. 짠맛은 나는데 맛이 없어' → 소금 반복 없이 국물 맛 쪽 + 물 질문 → 답."""
    svc = make_service()
    r = svc.handle(None, message="된장찌개 국물이 싱거워")
    sid = r["session_id"]
    assert r["stage"] == "cooking_tip" and "국간장" in flat(r["blocks"])
    r = svc.handle(sid, message="소금은 이미 넣었어. 짠맛은 나는데 맛이 없어")
    s = flat(r["blocks"])
    assert "간(소금·간장)은 이미 넣으셨군요" in s and "소금은 더 넣지 말고" in s and "물은 레시피 분량대로" in s
    assert "국간장(또는 소금)을 아주 조금" not in s
    r = svc.handle(sid, message="물을 더 넣었어")
    s = flat(r["blocks"])
    assert r["stage"] == "cooking_tip" and "졸여" in s and len(shopping.calls) == 0
    s = flat(svc.handle(sid, message="지금 조건 정리해 줘")["blocks"])
    assert "된장찌개 조리 상담" in s and "간을 이미 함" in s


def test_salty_then_keep_thickness(make_service, shopping):
    """⑤ 너무 짜 → '물 넣으면 너무 묽어질 것 같아' → 물 추가를 반복하지 않는다."""
    svc = make_service()
    r = svc.handle(None, message="된장찌개가 너무 짜")
    sid = r["session_id"]
    assert "간하지 않은 육수" in flat(r["blocks"])
    r = svc.handle(sid, message="물 넣으면 너무 묽어질 것 같아")
    s = flat(r["blocks"])
    assert (
        r["stage"] == "cooking_tip"
        and "일부를 덜어" in s
        and "간하지 않은 재료" in s
        and "간하지 않은 육수**를 조금씩" not in s
    )


def test_vague_soggy_asks_which_then_radish(make_service, shopping):
    """③ '마른오징어무국이 눅눅해' — 전 굽기 안내가 아니라 무엇이 그런지 묻고, '무가 너무 물러졌어'에 답한다."""
    svc = make_service()
    r = svc.handle(None, message="마른오징어무국이 눅눅해")
    sid = r["session_id"]
    s = flat(r["blocks"])
    assert "오징어가 물컹하다" in s and "굽는" not in s and "예열" not in s
    r = svc.handle(sid, message="무가 너무 물러졌어")
    s = flat(r["blocks"])
    assert "되돌리기는 어려워요" in s and "더 오래 끓이지 않는" in s


@pytest.mark.parametrize("q", ["김치찌개 비린내가 나요", "미역국이 탁해요", "마른오징어무국 오징어가 질겨"])
def test_other_soup_symptoms(make_service, shopping, q):
    r = make_service().handle(None, message=q)
    assert r["stage"] == "cooking_tip" and "조리 상담만 했어요" in flat(r["blocks"]) and len(shopping.calls) == 0


def test_soup_product_request_is_still_shopping(make_service, shopping):
    shopping.items = [
        {
            "product_name": "된장 1kg",
            "price": 5000,
            "product_url": "https://www.coupang.com/vp/products/1",
            "platform_name": "coupang",
        }
    ]
    r = make_service().handle(None, message="된장찌개 짜지 않은 된장 추천해 줘")
    assert r["stage"].startswith("shopping")
