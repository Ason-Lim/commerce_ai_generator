"""포장지 표기 정보로 '우유 빼고'에 뺄 상품 찾기 (2026-12-30) — 있다고 적힌 것만, 같은 회사 제품끼리만."""

import csv

import pytest

from app.services.commerce import made_with, pack_label
from scripts import fetch_haccp_label as fetch

ROWS = [
    ("홈런볼초코", "해태제과식품(주)", "우유,땅콩,계란,밀,쇠고기,대두 함유", "밀가루, 혼합분유"),
    ("홈런볼 딸기", "해태제과식품(주)", "알수없음", "밀가루, 전지분유"),
    ("쵸코하임", "크라운제과", "밀,대두,우유", ""),
    ("꼬깔콘 고소한맛", "롯데제과", "알수없음", "옥수수, 팜유"),
    ("꼬깔콘 허니버터맛", "롯데제과", "우유,대두 함유", "옥수수, 버터"),
    ("하루견과", "선명농수산", "우유 함유", "아몬드, 요구르트볼"),
    ("해표 압착올리브유", "사조해표", "없음", "올리브유"),
    ("왕교자", "가나식품", "돼지고기, 밀, 우유 함유", ""),
    ("찰떡", "가나식품", "우유를 사용한 제품과 같은 시설에서 제조", "찹쌀"),
    ("초코파이", "오리온", "계란, 밀, 우유 함유", ""),
]


@pytest.fixture
def labels(monkeypatch, tmp_path):
    path = tmp_path / "haccp_label.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(fetch.FIELDS))
        w.writeheader()
        for n, (name, maker, allergy, raw) in enumerate(ROWS):
            w.writerow({"report": str(n), "name": name, "maker": maker, "allergy": allergy, "raw": raw})
    monkeypatch.setattr(pack_label, "PATH", path)
    pack_label._load.cache_clear()
    pack_label._of_brand.cache_clear()
    yield
    pack_label._load.cache_clear()
    pack_label._of_brand.cache_clear()


@pytest.mark.parametrize(
    ("title", "word", "product"),
    [
        ("[가게] 홈런볼 딸기 46g 4번들", "우유", "홈런볼"),
        ("곽과자 12종 세트 빼빼로+쵸코하임+씨리얼", "우유", "초코하임"),
        ("꼬깔콘 고소한맛 72g", "우유", None),  # 맛에 따라 달라 모른다
        ("우고래빗 하루견과 20g 100개", "우유", None),  # 다른 회사의 같은 이름
        ("해표 압착 올리브유 500ml", "우유", None),  # '없음'은 말하지 않는다
        ("가나 왕교자 1kg", "돼지고기", "왕교자"),
        ("다라 왕교자 1kg", "돼지고기", None),
        ("가나 찰떡 300g", "우유", None),  # 같은 시설은 함유가 아니다
        ("수제 초코파이 10개", "우유", None),  # 여러 회사가 쓰는 이름
        ("오리온 초코파이 12개", "계란", "오리온 초코파이 468g(12입)"),  # 저장해 둔 원재료가 먼저
        ("에이스침대 모양 쿠키", "우유", None),
    ],
)
def test_only_what_the_label_says(labels, title, word, product):
    assert (made_with.find(title, word) or {}).get("product") == product


def test_no_file_is_fine():
    assert pack_label.find("홈런볼 46g", "우유") is None


def test_rows_from_the_answer():
    one = {"prdlstReportNo": "201", "prdlstNm": "김  부각", "allergy": "없음", "rnum": "1"}
    want = {"report": "201", "name": "김 부각", "maker": "", "allergy": "없음"}
    for items in ([one], [{"item": one}]):
        assert want.items() <= fetch.rows_of(items)[0].items()
    assert fetch.rows_of([{"prdlstNm": "번호 없음"}]) == []
