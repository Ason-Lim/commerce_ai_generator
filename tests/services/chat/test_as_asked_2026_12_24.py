"""찾은 식품 그대로인 상품이 1번 (2026-12-24 사용자 '자주 틀리는 추천'). 상품명은 실제 쿠팡 검색에서 받은 모양."""

from __future__ import annotations

import pytest

from app.domain.commerce.requests import SearchRequest
from app.services.commerce import as_asked, asked_for, coupang_gaps
from app.services.commerce.search import collect
from tests.services.chat.test_evoo_retry_2026_11_22 import ByQuery, _cp


def _got(say, table):
    cards = {q: [_cp(t, p, i * 100 + n) for n, (t, p) in enumerate(rows, 1)] for i, (q, rows) in enumerate(table.items(), 1)}
    return collect(SearchRequest(text=say, limit=10), shopping=ByQuery(cards), annotate_prices=False)


def _titles(cards):
    return [c["title"] for c in cards]


@pytest.mark.parametrize("query, title, off", [
    ("마늘", "국산 다진마늘, 1kg, 1개", True),
    ("마늘", "국내산 깐마늘", False),
    ("고구마", "아침대용 실온보관 고구마, 30개, 120g", True),
    ("고구마", "해남 달망 호박고구마, 1박스, 3kg 특상", False),
    ("고구마", "꿀맛 고구마 5kg", False),
    ("감자", "아침대용 실온보관 간편식 바로 먹는 감자, 120g, 30개", True),
    ("감자", "햇감자 5kg 대(찜용)", False),
    ("토마토", "국내산 완숙토마토 쥬스용", False),
    ("토마토", "토마토 주스 1L", True),
    ("버섯", "시오콘부맛 목이버섯, 1개, 50g", True),
    ("버섯", "국내산 선별 표고버섯, 1개, 1kg (A급 가정용)", False),
    ("배추", "국산 배추 속이 꽉 찬 김장배추 10kg 통배추", False),
    ("배추", "해남 절임배추 20kg", True),
    ("무", "제주 월동무 김장무 동치미무, 1개, 월동무 8kg", False),
    ("무", "국내산 무말랭이 1kg", True),
    ("오징어", "꽃보다오징어 숏바디", True),
    ("오징어", "부드럽고 고소한 철판구이 맥반석오징어", True),
    ("오징어", "곰곰 손질 통오징어", False),
    ("오징어", "더먹다 오징어는 땅콩을 좋아해 300g", True),      # 2026-12-28 사이트: 첫 답 셋이 모두 간식이었다
    ("오징어", "바베큐 오징어 200g", True),
    ("오징어", "꽃보다 오징어 소프트", True),
    ("새우", "캠핑 바베큐 왕새우 1kg", False),
    ("쫄면", "순창 아주존 쫄면장 소스, 2kg, 1개", True),
    ("쫄면", "보영만두 쫄면 2인분 소스 포함", False),
    ("쫄면", "면사랑 오뚜기 생쫄면 4인", False),
    ("생쫄면", "아주존 쫄면 소스 2kg", True),
    ("냉면", "청수 냉면육수 330g 10개", True),
    ("냉면", "칡냉면 육수 5봉 면 5봉", False),
    ("오징어", "구룡포 손질 오징어 1kg", False),
    ("갈치", "목포 먹갈치 손질 1kg", False),
    ("갈치", "쥐치포 갈치포 200g", True),
    ("냉면 육수", "청수 냉면육수 330g 10개", False),
    ("고등어", "삼선 구운 고등어 (냉동), 120g, 12팩", True),
    ("고등어", "렌지에 돌려먹는 노르웨이 순살고등어구이, 1개, 500g (5-6쪽)", True),
    ("고등어", "안동 순살 손질 간 고등어 생선 구이 특대", False),
    ("연어", "생 연어회 필렛 노르웨이 슈페리얼 스테이크용", False),
    ("굴", "지하암반해수로 씻어 깨끗한 생굴 가열조리용 (냉장)", False),
    ("닭다리살", "득근파티 오븐구이 닭다리살 오리지널, 20개, 130g", True),
    ("닭다리살", "하림 닭다리살 정육 (냉장)", False),
    ("삼겹살", "행복미트 통오겹살 수입산 바베큐 수육용, 2kg, 1개", True),
    ("삼겹살", "국내산 한돈 냉장 삼겹살500g+오겹살500 (총1kg) 구이용", False),
    ("냉장 삼겹살", "냉동 양쪽 벌집삼겹살500gX10팩 총 5kg", True),
    ("냉장 삼겹살", "보리먹인돼지 캐나다산 암퇘지 삼겹살 구이용", False),
    ("한우 안심", "[로켓프레시] 무항생제 인증 한우 등심 1+등급 구이용 (냉장)", True),
    ("한우 안심", "[로켓프레시] 농협안심한우 숙성등심 1등급 구이용 (냉장)", True),
    ("한우 안심", "[로켓프레시] 농협안심한우 1등급 안심 구이용 (냉장)", False),
    ("한우 등심", "투뿔 한우선물세트 1++ 구이용 1.2kg, 1개", True),
    ("한우 등심", "냉장 한우 1등급 꽃등심 국내산", False),
    ("한우 등심", "미국산 초이스 등심 1kg", True),
    ("목살", "돼지 통목살 왕목살 목전지 수육 찜 국거리용", False),
])  # fmt: skip
def test_title(query, title, off):
    assert bool(as_asked.mark([{"title": title}], query, f"{query} 추천해줘")[0].get("off_ask")) is off


# 2026-12-29: 모든 재료에 '이름 + 요리' 검사가 붙어 검사가 있는지가 아니라 찾은 그 상품을 뒤로 보내지 않는지를 본다
@pytest.mark.parametrize("query, text, title", [
    ("다진마늘", "다진마늘 추천해줘", "국산 다진마늘 1kg"), ("마늘", "마늘 다진 거 추천해줘", "국산 다진마늘 1kg"),
    ("오징어", "맥주 안주로 오징어 추천해줘", "맥반석 구운 오징어 10마리"), ("감자탕", "감자탕 추천해줘", "뼈없는 감자탕 밀키트 2인분"),
    ("절임배추", "절임배추 추천해줘", "해남 절임배추 20kg"), ("돼지갈비 양념", "돼지갈비 양념 추천해줘", "청정원 돼지갈비 양념 소스 500g"),
    ("닭가슴살", "닭가슴살 추천해줘", "득근파티 오븐구이 닭가슴살 100g 30개"), ("초코 쿠키", "초코 쿠키 추천해줘", "수제 초코 쿠키 500g"),
    ("열무", "열무 추천해줘", "국내산 열무 4kg 김치용"), ("등심 돈까스", "등심 돈까스 추천해줘", "수제 등심 돈까스 1kg"),
])  # fmt: skip
def test_made_or_other_use_is_left_alone(query, text, title):
    look = as_asked.reader(query, text)
    assert not (look and look(title))


def test_peach_jar_is_not_a_peach():
    got = _got("복숭아 추천해줘", {"복숭아": [
        ("클래식농원 복숭아 병조림 백도, 490g, 1개", 11400), ("돌 후룻컵 복숭아컵", 13740), ("고당도 설아 복숭아 1.5kg", 41300),
        ("겨울복숭아 고당도 특품 600g 2-3과", 36100)]})  # fmt: skip
    assert got["picked"]["picks"][0]["title"] == "고당도 설아 복숭아 1.5kg"
    assert not any("병조림" in t or "컵" in t for t in _titles(got["picked"]["picks"] + got["picked"]["others"]))
    assert asked_for.fruit("복숭아 병조림", "복숭아 병조림 추천해줘") is None


def test_cheaper_other_cut_goes_behind_with_reason():
    got = _got("한우 안심 추천해줘", {"한우 안심": [
        ("투뿔 한우선물세트 1++ 구이용 1.2kg, 1개", 60000), ("한우 등심 1+등급 구이용 200g", 12000), ("한우 1++등급 안심 구이용 200g", 30000),
        ("한우 안심 1등급 구이용 200g", 26000)]})  # fmt: skip
    p = got["picked"]
    assert _titles(p["picks"]) == ["한우 안심 1등급 구이용 200g", "한우 1++등급 안심 구이용 200g"]
    assert "다른 부위" in " ".join(w["text"] for c in p["others"] for w in c["why"])


def test_when_nothing_matches_it_says_so():
    got = _got("마늘 추천해줘", {"마늘": [("국산 다진마늘 1kg", 10000), ("다진 마늘 500g", 6000)]})
    assert "확인되는 상품이 없었어요" in got["search_note"]
    assert "다진" in got["picked"]["picks"][0]["why"][0]["text"]


def test_over_budget_is_apart():
    got = _got("한과 3만 원 이하", {"한과": [
        ("찹쌀유과 한과 1.5kg", 21900), ("한과 선물 세트 1kg", 21900), ("찹쌀유과 한과 벌크 3.5kg", 36900), ("한과 전병 세트", 15670)]})  # fmt: skip
    last = got["picked"]["others"][-1]
    assert last["price"] == 36900 and last["over_budget"]
    assert not any(c.get("over_budget") for c in got["picked"]["others"][:-1])


def test_over_budget_box_and_loosened_budget(sqlite_db):
    from tests.services.chat.test_shop_ask_2026_12_16 import svc

    table = {"한과": [_cp("찹쌀유과 한과 1.5kg", 21900, 1), _cp("한과 선물 세트 1kg", 24900, 2), _cp("한과 벌크 2kg", 36900, 3)]}
    s, _shop = svc(sqlite_db, table)
    r = s.handle(None, message="한과 3만 원 이하 추천해줘")
    lists = {b["data"].get("title"): _titles(b["data"]["items"]) for b in r["blocks"] if b["type"] == "product_list"}
    assert lists["예산 밖 상품 1개 — 참고용"] == ["한과 벌크 2kg"]
    assert "한과 벌크 2kg" not in lists[None]
    r = s.handle(r["session_id"], message="예산 4만 원 이하로")
    assert not any("예산 밖" in str(b["data"].get("title")) for b in r["blocks"] if b["type"] == "product_list")


def test_one_letter_head_is_not_split():
    ranks = {"케이크만들기키트": 3, "오겹살": 5, "숙성오겹살": 9, "캠핑밀키트": 7}
    assert coupang_gaps.sibling_queries("밀키트", ranks) == []
    assert coupang_gaps.sibling_queries("삼겹살", ranks) == []
    assert coupang_gaps.sibling_queries("감바스밀키트", ranks) == ["캠핑밀키트"]


def test_more_candidates_keep_the_same_rule(monkeypatch):
    from app.services.commerce import search

    monkeypatch.setattr(coupang_gaps, "ranked_keywords", lambda: {"하스카프베리": 1})
    monkeypatch.setenv("COUPANG_MORE_ON_FEW", "on")
    assert search.coupang_gaps_siblings("블루베리") == []
    more = [("복숭아향 500g 스테비아 방울토마토", 9900), ("겨울 복숭아 백도", 30000)]
    table = {"복숭아": [("고당도 복숭아 500g", 20000), ("백도 복숭아 1kg", 30000)], "복숭아 500g": more, "복숭아 1kg": more}
    assert _titles(_got("복숭아 추천해줘", table)["more_list"]) == ["겨울 복숭아 백도"]
