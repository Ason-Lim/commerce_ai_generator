"""떼어 낸 부위만 파는 상품은 뒤로 — '튀김용 새우' 1번에 새우머리 (2027-01-02 사용자). 식품마다 따로 적지 않는다."""

from __future__ import annotations

import pytest

from app.services.commerce import as_asked
from tests.services.chat.test_use_talk_2027_01_02 import lists, md, talk, whys


def why(query: str, title: str, text: str = "") -> str:
    look = as_asked.reader(query, text or query)
    return (look(title) if look else None) or ""


@pytest.mark.parametrize(
    "query, title",
    [
        ("튀김용 새우", "프리미엄 신선한 새우머리 국산 흰다리새우 육수용 튀김용 1kg"),
        ("새우", "새우 머리 1kg"),
        ("연어", "노르웨이 생연어 껍질 1kg"),
        ("연어", "연어 서더리 매운탕용 1kg"),
        ("연어", "연어 머리 2kg"),
        ("전복", "완도 전복내장 500g"),
        ("대구", "냉동 대구머리 1kg"),
        ("오징어", "손질 오징어다리 1kg"),
        ("고구마", "국산 고구마줄기 1kg"),
        ("감자", "감자순 500g"),
        ("표고버섯", "국산 표고버섯 기둥 300g"),
        ("고추", "삶은 고춧잎 400g"),
        ("호박", "호박잎 200g"),
        ("마늘", "국산 마늘쫑 500g"),
        ("돼지고기", "국내산 돼지껍데기 1kg"),
        ("소고기", "한우 소머리 2kg"),
        ("한우", "한우 사골 3kg"),
        ("닭", "손질 닭발 1kg"),
        ("옥수수", "옥수수 수염 100g"),
    ],
)
def test_a_part_alone_goes_behind(query, title):
    assert "일부 부위만" in why(query, title)


@pytest.mark.parametrize(
    "query, title",
    [
        ("새우", "머리 제거 손질새우 300g"),
        ("새우", "새우 머리 제거 1kg"),
        ("새우", "국산 흰다리새우 1kg"),
        ("새우", "새우 머리까지 먹는 생새우 1kg"),
        ("전복", "전복 내장 포함 10미"),
        ("연어", "연어 껍질째 필렛 500g"),
        ("멸치", "멸치 머리 내장 제거 300g"),
        ("포도", "청포도 씨 없는 2kg"),
        ("대추", "대추 씨 제거 500g"),
        ("고구마", "고구마 껍질째 먹는 3kg"),
        ("닭", "닭다리 1kg"),
        ("상추", "상추잎 200g"),
        ("도라지", "국산 도라지 뿌리 300g"),
        ("버섯", "모둠 버섯 종류별 1kg"),
        ("감자", "감자 알이 굵은 5kg"),
        ("감자", "알감자 2kg"),
        ("한우", "한우 간편 국거리 300g"),
        ("치즈", "치즈 종합 세트"),
        ("사과", "사과 순한맛 주스"),
        ("돼지고기", "돼지고기 앞다리살 500g"),
    ],
)
def test_whole_food_stays(query, title):
    assert "일부 부위만" not in why(query, title)


@pytest.mark.parametrize(
    "query, title",
    [
        ("새우머리", "새우머리 1kg"),
        ("새우 머리", "새우 머리 1kg"),
        ("전복 내장", "완도 전복내장 500g"),
        ("고구마줄기", "국산 고구마줄기 1kg"),
        ("닭발", "손질 닭발 1kg"),
        ("돼지껍데기", "돼지껍데기 1kg"),
        ("한우 사골", "한우 사골 3kg"),
        ("미역줄기", "미역줄기 1kg"),
    ],
)
def test_the_part_itself_may_be_asked(query, title):
    assert "일부 부위만" not in why(query, title)


def test_asking_for_no_heads_still_hides_heads():
    assert "일부 부위만" in why("새우", "새우머리 1kg", "머리 없는 새우 추천해 줘")


GOODS = [
    ("프리미엄 신선한 새우머리 국산 흰다리새우 육수용 튀김용 1kg", 6900),
    ("튀김용 노바시새우 300g", 12900),
    ("튀김용 새우 20미 500g", 15900),
    ("흰다리 새우살 1kg", 19900),
]


def test_shrimp_heads_are_not_the_first_pick(sqlite_db):
    r = talk(sqlite_db, {"새우": GOODS})("튀김용 새우 추천해 줘")
    top = [i["title"] for i in lists(r)[0]["items"]]
    assert len(top) == 2 and not any("새우머리" in t for t in top)
    assert "일부 부위만 파는 상품" in whys(r)  # 없애지 않고 까닭과 함께 뒤에


def test_shrimp_heads_come_first_when_asked(sqlite_db):
    r = talk(sqlite_db, {"새우": GOODS})("새우머리 찾아줘")
    assert "새우머리" in lists(r)[0]["items"][0]["title"], md(r)


def test_broth_and_gift_sets_are_not_called_a_part():
    assert "일부 부위만" not in why("소고기", "한우 사골 곰탕 10팩")
    assert "일부 부위만" not in why("한우", "한우 사골 3kg 선물세트", "한우 선물 추천해 줘")
