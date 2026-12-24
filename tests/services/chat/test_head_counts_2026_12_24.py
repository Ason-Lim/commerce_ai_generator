"""2026-12-24 사이트 확인 — '한과 3만 원 이하' 첫 줄은 '중량이 확인된 1개', 자세한 설명은 ①·② 두 개라고 했다.

중량을 모르는 대용량 상품까지 중량 확인 수에서 빼서 생겼다. 첫 줄과 자세한 설명은 같은 상품을 센다.
"""
import re

from app.services.chat import explain
from app.services.chat.service import _head_split


def _card(title, price):
    return explain.enrich({"title": title, "price": price, "mall": "쿠팡", "shipping_fee": None, "total": None}, {})


HANGWA = [("승진식품 찹쌀유과 찹쌀유과벌크 1.5kg 한과 승진유과 맛보장, 1.5kg, 1개", 21900),
          ("수담한과 고급지함1호 예담 2단구성 한과 선물 세트, 1세트, 1kg", 21900),
          ("[한옥마을한과]국산찹쌀 혼합 유과선물세트", 12210),
          ("한옥마을한과 알뜰한과세트 전병", 15670)]
BULK = ("한옥마을한과대용량 혼합 유과선물세트", 21280)


def _picked(rows):
    return explain.choose([_card(*r) for r in rows], ask="한과")


def _counts(rows):
    got = _picked(rows)
    short, more = _head_split("한과", len(rows), len(got["picks"]), got)
    said = re.search(r"중량이 확인된 (\d+)개", short)
    listed = re.search(r"\*\*([①-⑳·]+) 상품은\*\* 상품명에 중량이 적혀", more or "")
    pricier = re.search(r"\*\*([①-⑳·]+)은\*\* 중량은 확인됐지만", more or "")
    numbers = sum(len(m.group(1).split("·")) for m in (listed, pricier) if m)
    return got, short, more, int(said.group(1)) if said else None, numbers


def test_bulk_without_weight_is_not_subtracted():
    got, short, _more, said, numbers = _counts(HANGWA + [BULK])
    assert got["bulk_held"] == 1
    assert said == numbers == 2, short


def test_bulk_with_weight_is_left_out_of_both():
    got, short, more, said, numbers = _counts(HANGWA + [("한옥마을 한과 유과 대용량 10kg", 60000)])
    assert got["bulk_held"] == 1
    assert said == numbers == 2, short
    assert "⑤" not in more                       # 대용량은 '대용량 보기' 칸에서 따로 말한다


def test_no_bulk_is_unchanged():
    _got, short, _more, said, numbers = _counts(HANGWA)
    assert said == numbers == 2, short
