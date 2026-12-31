"""'스파게티 소스 추천해줘'에 상품 대신 '어떤 재료에 어울리는 소스를 찾으세요?'라고 되묻던 것 (2026-12-31 사이트에서 확인)."""

from __future__ import annotations

import pytest

from app.services.chat import pairing
from tests.services.chat.test_dialog_fix3_2026_12_30 import _cp, w  # noqa: F401


@pytest.mark.parametrize("say", [
    "스파게티 소스 추천해줘", "파스타 소스 추천해 주세요", "돈까스 소스 좀 추천해줘", "떡볶이 소스 추천", "스테이크 소스 추천해줘", "불고기 양념 추천해줘",
])  # fmt: skip
def test_named_sauce_is_a_product(say):
    assert pairing.detect(say) is None


@pytest.mark.parametrize("say", [
    "샐러드 소스 추천해줘", "블루베리와 어울리는 소스 추천해줘", "맛있는 소스 추천해줘", "치킨이랑 소스 추천해줘",
])  # fmt: skip
def test_others_stay(say):
    assert pairing.detect(say) is not None


def test_spaghetti_sauce_shows_products(w):  # noqa: F811
    w.shop.table["스파게티 소스"] = w.shop.table["스파게티소스"] = [
        _cp(t, 4000 + 500 * n, f"s{n}")
        for n, t in enumerate(("가나 토마토 스파게티 소스 600g", "다라 로제 스파게티 소스 500g"))
    ]
    r = w.ask("스파게티 소스 추천해줘")
    assert "어떤 재료에" not in r["text"] and len(r["items"]) == 2
