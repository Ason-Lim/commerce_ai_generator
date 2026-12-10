"""찐빵 밀가루 (2026-12-10 사용자 PDF '찐빵 만드는 밀가루는?' · GPT 검토) — claude/jjinppang_flour_2026-12-10.md.

PDF: 검색어 '찐빵 만드 밀가루' · 쌀가루(상품명 '중력분')가 단가 1위 · 완제품 찐빵이 '다른 선택' · 네이버엔 반죽 성형기 ·
'찐빵 만드는 방법'은 검증 실패 한 줄로 끝.
"""
from __future__ import annotations

import json

import pytest

from app.services.chat import dish_ingredient as di, product_kind as pk
from app.services.chat.service import shopping_terms

# PDF에 나온 상품명 그대로 (쿠팡 4개 · 네이버 4개)
PDF_TITLES = {
    "국산 양평 쌀가루 (중력분) 가루미 제빵 글루텐프리": "rice",
    "곰표 밀가루 중력 다목적용": "plain_flour",
    "밀원본가 소화 잘되는 우리밀 찐빵 1.3kg 국내산 밀 팥": "finished",
    "안흥찐빵 우리밀 우리쌀 국산팥 HACCP": "finished",
    "반죽 찐빵 밀가루 반죽분할기 성형기 분할기 자동 만두": "equipment",
    "해외 닛신 밀가루 웰나 과자 백과 찐빵 믹스 400g × 12개": "mix",
    "찰밀가루밀가루제면전분가루찐빵업소강력분다목적제빵케이크중력분업소용박력분 2.5kg 1포": "flour_kind_unknown",
    "중력밀가루 1kg x 10개": "plain_flour",
}


@pytest.mark.parametrize("title,kind", list(PDF_TITLES.items()))
def test_classify_pdf_titles(title, kind):
    assert pk.classify(title) == kind


def test_query_never_keeps_verb_stub():
    q = shopping_terms("찐빵 만드는 밀가루는?")[0]
    assert "만드" not in q and "밀가루" in q


def test_detect_relation_and_modes():
    assert di.detect("찐빵 만드는 밀가루는?") == {"dish": "찐빵", "ingredient": "밀가루", "flour": "중력분", "mode": "ask"}
    assert di.detect("찐빵 만드는 밀가루 종류만 궁금해")["mode"] == "info_only"
    assert di.detect("만두 빚는 밀가루 추천해 줘")["mode"] == "buy"
    assert di.detect("식빵용 밀가루 찾아줘")["flour"] == "강력분"
    assert di.detect("찐빵 만드는 방법") is None              # 재료가 없으면 레시피 질문
    assert di.detect("피자 만드는 밀가루") is None           # 피자는 pizza_flour 가 맡음
    assert di.query(di.detect("찐빵 만드는 밀가루는?")) == "중력분 밀가루"


def test_flour_request_skips_when_other_powder_asked():
    assert pk.flour_request("중력분 밀가루 추천해 줘")
    assert not pk.flour_request("찐빵 믹스 추천해 줘") and not pk.flour_request("쌀가루 추천")


def test_split_note_counts():
    groups = pk.split([{"title": t} for t in PDF_TITLES])
    assert len(groups["keep"]) == 3 and groups["drop"] == {"finished": 2, "equipment": 1}
    assert groups["other"] == {"rice": 1, "mix": 1}
    assert "밀가루끼리만" in pk.note(groups)


# ── 대화 ────────────────────────────────────────────────────────────────────
def _items():
    return [{"product_name": t + ", 1kg", "price": 5000 + i * 1000, "product_url": f"https://shop.example.com/{i}",
             "platform_name": "coupang", "category": "밀가루"} for i, t in enumerate(PDF_TITLES)]


def test_chat_answers_flour_kind_then_flour_only(make_service, shopping):
    shopping.items = _items()
    svc = make_service()
    res = svc.handle(None, message="찐빵 만드는 밀가루는?")
    body = json.dumps(res.get("blocks"), ensure_ascii=False)
    assert shopping.calls and shopping.calls[0][0].startswith("중력분")     # 구조에서 만든 검색어 (문장 조각 아님)
    assert "중력분" in body and "레시피에 적힌 종류가 기준" in body
    assert "밀가루끼리만 견줬어요" in body
    lists = [b for b in res["blocks"] if b.get("type") == "product_list"]
    titles = json.dumps(lists, ensure_ascii=False)
    assert "쌀가루" not in titles and "우리밀 찐빵" not in titles and "성형기" not in titles and "찐빵 믹스" not in titles


def test_chat_info_only_does_not_search(make_service, shopping):
    svc = make_service()
    res = svc.handle(None, message="찐빵 만드는 밀가루 종류만 궁금해")
    assert shopping.calls == []
    assert "중력분" in json.dumps(res.get("blocks"), ensure_ascii=False)
