"""2026-12-07 홈 카드 '지금 오르는' 후보 — 쿠팡 사이트엔 있는데 파트너스 검색·우리 거르기에서 모두 빠짐 (사용자 확인).

* 바꿔 쓸 말 표: 이수근해각포→해각포 · 통밀주머니빵→통밀 포켓빵 · 칸쵸초코호빵→칸쵸 초코호빵 · 복숭아사과→피치애플
* '복숭아사과'의 '과'를 조사로 떼지 않음 (무화과·청오이도)
* 겹치는 조각이 상품명에서 '…맛'·'…향'으로만 쓰이면 관련 상품 아님 ('복숭아사과' ≠ '쿨피스 복숭아맛')
"""

from __future__ import annotations

import pytest

from app.services.chat.service import relevant, shopping_terms
from app.services.commerce import coupang_gaps as cg


@pytest.mark.parametrize(
    "text,word",
    [
        ("복숭아사과", "복숭아사과"),
        ("무화과 추천", "무화과"),
        ("청오이 추천", "청오이"),
        ("사과를 추천해 줘", "사과"),
        ("귤이랑 사과 추천", "사과"),
    ],
)
def test_fruit_tail_is_not_a_particle(text, word):
    assert word in (shopping_terms(text)[1] or [])


@pytest.mark.parametrize(
    "query,alt",
    [
        ("이수근해각포", "해각포"),
        ("통밀주머니빵", "통밀 포켓빵"),
        ("칸쵸초코호빵", "칸쵸 초코호빵"),
        ("복숭아사과", "피치애플"),
    ],
)
def test_table_retries_trend_names(query, alt):
    cg._rows_cache = None
    assert cg.retry_queries(query)[0] == alt
    assert cg.retry_queries(query, purpose="few")[0] == alt
    assert cg.similar_pair(query, alt) is None  # '비슷한 말로 고쳐 찾음' 안내가 아님 (표의 다른 이름)


@pytest.mark.parametrize(
    "title,terms,ok",
    [
        ("동원 마시는유산균 쿨피스 복숭아맛", ["복숭아사과"], False),
        ("사과맛 젤리 50g", ["사과"], False),
        ("국내산 피치애플 2kg", ["복숭아사과", "피치애플"], True),
        ("매일 딸기맛 우유 200ml", ["딸기우유"], True),  # '우유'가 따로 겹침
        ("복숭아맛 아이스티 1.5L", ["복숭아아이스티"], True),
        ("구룡포 해각포 홍게 다리", ["이수근해각포", "해각포"], True),
        ("브로드카세 저당 통밀 포켓 브레드 90g", ["통밀주머니빵", "통밀 포켓빵"], True),
        ("롯데웰푸드 칸쵸 초코호빵 4입", ["칸쵸초코호빵"], True),
        ("칸쵸 단팥호빵 4입", ["칸쵸초코호빵"], False),
    ],
)
def test_relevance(title, terms, ok):
    assert relevant(title, terms) is ok
