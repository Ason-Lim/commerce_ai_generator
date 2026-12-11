"""2026-12-11 사용자 '오렌지 셀러드 안주용' PDF + GPT 검토(16:20) — 쓰임별 조합 제안 · 외부 레시피 근거 수준·분류."""

from __future__ import annotations

import json

import pytest

from tests.services.chat import test_recipe_discover as RD
from tests.services.chat.test_recipe_discover import D, FakeNaver, blog, fake_llm


def flat(x):
    return json.dumps(x, ensure_ascii=False)


@pytest.mark.parametrize(
    "q,anchor",
    [
        ("오렌지 셀러드 안주용", "오렌지"),
        ("안주용 오렌지 셀러드", "오렌지"),
        ("셀러드 안주용 오렌지", "오렌지"),
        ("해산물 셀러드 안주용", "해산물"),
        ("안주용 해산물 샐러드", "해산물"),
        ("새우 샐러드 술안주용", "새우"),
    ],
)
def test_occasion_salad_gives_combos_not_search(make_service, shopping, q, anchor):
    """GPT 검토 2절: 첫 말이 구매인지 조리인지 불명확 — 전체 문장을 상품 검색어로 보내지 않고 조합 제안 + 고르기."""
    r = make_service().handle(None, message=q)
    s = flat(r["blocks"])
    assert r["stage"] == "dish_ideas" and len(shopping.calls) == 0
    assert f"{anchor} 샐러드" in s and "곁들이기 좋은 술" in s and "AI 제안" in s and "저장하지 않았어요" in s
    chips = [c for b in r["blocks"] if b["type"] == "chips" for c in b["data"]["items"]]
    assert any(c.endswith("만드는 법") for c in chips) and f"{anchor} 샐러드 완제품 추천해 줘" in chips


def test_seafood_combos_are_cooked_only(make_service, shopping):
    s = flat(make_service().handle(None, message="안주용 해산물 샐러드")["blocks"])
    assert "익힌 해산물" in s and "충분히 익힌 뒤" in s


def test_pick_second_combo_continues(make_service, shopping):
    svc = make_service()
    sid = svc.handle(None, message="오렌지 셀러드 안주용")["session_id"]
    r = svc.handle(sid, message="두 번째가 좋아")
    assert r["stage"] != "shopping" and "부족한 재료만" not in flat(r["blocks"])


def test_external_recipes_keep_dish_type_and_mark_dressing():
    """GPT 검토 1절: 오렌지 마멀레이드(같은 재료·다른 요리)는 오렌지 샐러드의 다른 레시피가 아니다.
    드레싱 글은 '드레싱 참고'로 따로 표시한다."""
    titles = [
        blog("오렌지 샐러드 레시피", "https://blog.naver.com/o/0", "A", "20261101"),
        blog("독일에서 오렌지 루꼴라 샐러드 만들기", "https://blog.naver.com/o/1", "B", "20261031"),
        blog("오렌지를 이용한 샐러드 드레싱 업소용 레시피", "https://blog.naver.com/o/2", "C", "20261020"),
        blog("오렌지 마멀레이드 만드는 법(정석)", "https://blog.naver.com/o/3", "D", "20200630"),
    ]
    disc = D.Discovery(
        D.NaverSearch("id", "secret", http_get=FakeNaver({"blog": titles})), fake_llm, now=lambda: RD.NOW
    )
    r = disc.dish("오렌지 샐러드 만드는 법", "오렌지 샐러드", with_signals=False)
    links = {c["link"]: c for c in r["candidates"]}
    assert "https://blog.naver.com/o/3" not in links
    assert links["https://blog.naver.com/o/2"]["match"] == "dressing"
