"""빼 달라고 한 식품은 우리가 고른 종류에서도 뺀다 (2026-12-24 운영 서버 확인).

'새우랑 게는 빼줘' 뒤에 '해산물 밀키트 찾아줘'라고 하면 종류로 나눈 '꽃게탕'을 손님이 찾은 식품으로 보고 꽃게 상품 6개를 보여 줬다.
"""

from __future__ import annotations

import json

import pytest

from app.services.chat import out_say

TITLES = ("얼큰한 꽃게탕 밀키트", "모둠 해물탕 밀키트", "해물 알탕 밀키트", "새우 해물탕 밀키트")


@pytest.fixture
def ask(make_service, shopping):
    shopping.items = [
        {"title": x, "product_name": x, "price": 9900, "link": f"https://example.com/{i}"} for i, x in enumerate(TITLES)
    ]
    service, sid = make_service(), [None]

    def _ask(text: str) -> str:
        res = service.handle(sid[0], text)
        sid[0] = res["session_id"]
        return json.dumps(res, ensure_ascii=False)

    return _ask


def test_seafood_kits_without_crab(ask):
    ask("갑각류 알레르기 있어, 새우랑 게는 빼줘")
    got = ask("해산물 밀키트 찾아줘")
    assert "모둠 해물탕 밀키트" in got and "해물 알탕 밀키트" in got
    assert "꽃게" not in got and "새우 해물탕" not in got


def test_seafood_kits_without_an_exclusion_are_as_before(ask):
    assert "얼큰한 꽃게탕 밀키트" in ask("해산물 밀키트 찾아줘")


def test_what_the_customer_asks_for_by_name_is_still_found(ask):
    ask("새우랑 게는 빼줘")
    got = ask("꽃게탕 밀키트 찾아줘")
    assert "얼큰한 꽃게탕 밀키트" in got and "새우 해물탕" not in got
    assert "꽃게" not in ask("해산물 밀키트 찾아줘")  # 다른 것을 찾으면 다시 뺀다


@pytest.mark.parametrize(
    "text, was, want",
    [
        ("꽃게탕 찾아줘", None, ["게"]),
        ("더 보여줘", ["게"], ["게"]),
        ("3만 원 이하로", ["게"], ["게"]),
        ("해산물 밀키트 찾아줘", ["게"], []),
        ("게는 빼고 해산물 밀키트 찾아줘", ["게"], []),
        ("새우 알레르기 있어. 해산물 밀키트 찾아줘", None, []),
    ],
)
def test_only_what_the_customer_named_is_sought(text, was, want):
    assert out_say.seek(text, ["새우", "게"], was) == want
