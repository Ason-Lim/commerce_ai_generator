"""재료 이름만 말했으면 재료가 요리보다 먼저 (2026-12-29 사용자 '매생이'). 상품명은 실제 쿠팡 검색에서 받은 모양."""

from __future__ import annotations

import pytest

from app.services.chat import first_read
from app.services.chat.service import _content_tokens, _query_words, relevant
from app.services.commerce import as_asked
from tests.services.chat.test_as_asked_2026_12_24 import _got, _titles

DISH = [
    ("매생이", "바다향가득 매생이굴국 350g (1인분), 5개, 350g"),
    ("완도 매생이", "매생이 떡국 밀키트 2인분"),
    ("파래", "루이보스 파래무침2KG, 2kg, 1개"),
    ("코다리", "[로켓프레시] 알찬해 바로바로 코다리 조림 (냉동), 1.1kg, 1개"),
    ("재첩", "시원하고 깔끔한맛 재첩국 2입 냉장, 1kg, 1개"),
    ("재첩", "[본사직영]100% 국산 섬진강 자연산 옛날 하동 재첩국"),
    ("메추리알", "메추리알 장조림 100알(국내산 메추리알), 1.7kg, 1개"),
    ("사골", "양반 수라 한우사골곰탕, 460g, 6개"),
    ("굴", "통영 굴국밥 600g"),
    ("감자", "감자전 500g"),
    ("쑥", "해풍 쑥떡 2kg"),
    ("떡", "사골 떡국 500g"),
    ("김치", "비비고 김치찌개 460g"),
    ("콩나물", "콩나물국 500g"),
    ("오리고기", "닭리닭매 오리볶음탕(냉장), 2.5kg, 1개"),
]
RAW = [
    ("메추리알", "식탐사계 국산 깐메추리알 조림 반찬용, 1kg, 2개"),
    ("매생이", "(진공포장)완도 햇 매생이 10재기 400g내외 산지직송"),
    ("매생이", "동결건조 건매생이 소포장 2 x 6봉 간편요리 국거리 죽 반찬용 국내산 소포장 해초 바다향, 6개, 2g"),
    ("매생이", "한 팩이 국 한 냄비 장흥 급냉 매생이 200g 소분, 10개, 200g"),
    ("매생이", "국내산 매생이 5봉 국물요리 해초류 재료"),
    ("톳", "국내산 남해 밥에 넣는 말린 마른 톳 건톳 건조톳 밥톳 500g"),
    ("다시마", "[초특가] 국산 정품 건다시마 국물용 완도 다시마"),
    ("멸치", "[백송식품] 품질좋은 국내산 햇 가이리멸치 1.5kg 저염 조림 볶음멸치"),
    ("코다리", "깔끔이 코다리 반건조 손질 생선 속초 조림 찜 명태"),
    ("코다리", "명태 역거리 대 10마리 20마리 반건조 명태 코다리 조림"),
    ("바지락", "[씨기프트]자숙바지락살 200gX10개 총 2kg 바지락탕 바지락술찜 해물찜 1박스 도매 업소 식자재"),
    ("꼬막", "세척 벌교 새꼬막 3kg 산지직송 살아있는 새꼬막 신선해서 무침으로 예술"),
    ("재첩", "국내산 살아서 도착하는 생물 재첩 활재첩 자연산 재첩국 재첩전, 1개, 1kg"),
    ("재첩", "냉동 자숙 재첩살 제첩 재첩국 조개살"),
    ("다슬기", "부전수산 냉동 신선한 다슬기살 1kg 올갱이 다슬기국 올갱이국 다슬기된장 다슬기해장국 다슬기전 술안주"),
    ("아귀", "도매 식당 손질아귀 대용량 아귀찜 아구탕 아구살 절단아귀, 1개, 5kg"),
    ("아귀", "신선해어 아귀 탕/찜용 토막당 80~100g (냉동)"),
    ("굴", "통영 생굴 최상급 (오후 6시 이전 주문시 당일발송)"),
    ("녹두", "현대농산 수입 통녹두 녹두콩 녹두밥"),
    ("콩", "현대농산 국산 백태 메주콩 두유콩 콩국수용"),
    ("감자", "[당일출고]세모농 26년 햇 감자 포슬포슬 맛있는 감자, 1개, 햇감자 5kg 대(찜용)"),
    ("두부", "청정원 1등급 국산콩 두부 부침찌개 겸용"),
    ("갈비", "찐신선 두툼하고 부드러운 돼지갈비찜용 목심 앞다리 절단육 2kg"),
    ("김치", "선화식품 더아삭김치 국내산 전라도 배추 포기김치, 10kg, 1개"),
    ("만두", "쫄깃감자피만두 귀빈정 26년전통 한돈 감자피 쫄깃한 투명만두 고기1+김치1 (총40개입), 880g, 1세트"),
    ("떡", "개별포장 굳지않는쑥개떡 1.8kg 국내산찹쌀 쑥콩떡 콩떡 60g*30알, 1.8kg, 1박스"),
    ("가래떡", "별가식품 당일생산 말랑이 쌀 가래떡 2kg 업소용 분식재료 떡 떡꼬치 소떡소떡 라볶이 물떡 간식"),
    ("명란", "찬예찬 프리미엄백명란젓 파치 1kg"),
    ("라면", "삼양라면 120g"),
    ("돼지고기", "행복미트 돼지 통목살 부드럽고 맛좋은 왕목살 목전지 수욕 찜 국거리용, 1개, 2kg"),
    ("간식", "간식 떡 개별포장 1kg"),  # 쓰임을 말한 낱말은 재료가 아니다
    ("미역", "완도산 미역 전국 무료배송 1kg"),
    ("매생이국", "바다향가득 매생이굴국 350g"),  # 요리를 찾으면 요리가 맞다
]


@pytest.mark.parametrize("query, title", DISH)
def test_dish_goes_behind(query, title):
    look = as_asked.reader(query, f"{query} 추천해줘")
    assert look and look(title)


@pytest.mark.parametrize("query, title", RAW)
def test_ingredient_stays(query, title):
    look = as_asked.reader(query, f"{query} 추천해줘")
    assert not (look and look(title))


@pytest.mark.parametrize("say", ["매생이 밀키트 추천해줘", "매생이 굴국 추천해줘", "매생이 반찬 추천해줘"])
def test_asked_for_the_dish(say):
    look = as_asked.reader("매생이", say)
    assert not (look and look("바다향가득 매생이굴국 350g"))


def test_first_pick_is_the_ingredient_and_dish_is_kept():
    got = _got(
        "매생이 추천해줘",
        {
            "매생이": [
                ("바다향가득 매생이굴국 350g (1인분), 5개, 350g", 23390),
                ("완도 햇 매생이 10재기 400g내외 산지직송", 39000),
                ("갯푸른 간편 매생이 블럭, 2g, 60개", 42000),
            ]
        },
    )
    picks, others = _titles(got["picked"]["picks"]), _titles(got["picked"]["others"])
    assert picks and not any("굴국" in t for t in picks)
    assert any("굴국" in t for t in others)  # 없애지 않고 뒤에 둔다


def test_only_dishes_says_so():
    got = _got("재첩 추천해줘", {"재첩": [("정담 하동 재첩국, 500g, 3개", 12000), ("옛날 하동 재첩국 1kg", 9000)]})
    assert got["picked"]["picks"] and "재첩" in (got["search_note"] or "")


@pytest.mark.parametrize(
    "title, term, hit",
    [
        ("국내산 생오리 슬라이스 1kg", "오리고기", True),
        ("닭리닭매 오리볶음탕(냉장), 2.5kg", "오리고기", True),
        ("오리온 초코파이 12개", "오리고기", False),
        ("득근파티 닭가슴살 오리지널 1kg", "오리고기", False),
        ("현대농산 국산 서리태 2kg", "검은콩", True),
        ("국산 백태 메주콩 2kg", "검은콩", False),
    ],
)
def test_same_food_other_name(title, term, hit):
    assert relevant(title, [term]) is hit


@pytest.mark.parametrize("food", ["톳", "쑥", "잣", "묵", "냉이", "굴"])
def test_named_ingredient_is_searched_as_said(food):
    """AI 가 '톳'을 무침으로, '쑥'을 쑥떡으로 바꿔 찾지 않게 규칙이 바로 받는다."""
    say = f"{food} 추천해줘"
    assert not first_read.worth(say, {})
    assert _query_words(say) == food and _content_tokens(say) == [food]


@pytest.mark.parametrize("say", ["선물 추천해줘", "매콤한 거 추천해줘", "쑥으로 만든 간식 추천해줘"])
def test_other_requests_are_not_a_bare_name(say):
    assert not first_read.names_only(say)
