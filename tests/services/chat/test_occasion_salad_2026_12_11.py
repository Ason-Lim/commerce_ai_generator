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


# ── 외부 레시피 목록 다듬기 (GPT 검토 16:20 4절) ───────────────────────

from tests.services.chat.test_recipe_discover import DISH_BLOG, make_ai  # noqa: E402,F401


def _other_list(make_ai):
    titles = DISH_BLOG + [
        blog("두쫀쿠 레시피 피스타치오 카다이프 마시멜로로 만들기", "https://blog.naver.com/k/1", "K", "20261026"),
        blog("두쫀쿠 레시피 새우 넣은 버전", "https://blog.naver.com/k/2", "K2", "20261025"),
    ]
    svc, _calls = make_ai(blog_titles=titles, known=True)
    res = svc.handle(None, message="두쫀쿠 만드는 법")
    sid = res["session_id"]
    other = svc.handle(sid, message="네")
    assert other["stage"] == "recipe_other"
    return svc, sid


def _options(res):
    return next(b for b in res["blocks"] if b["type"] == "clarify_form")["data"]["questions"][0]["options"]


def test_exclude_on_external_list_keeps_unverified(make_ai):
    svc, sid = _other_list(make_ai)
    r = svc.handle(sid, message="해산물 없는 걸로")
    s = flat(r["blocks"])
    assert r["stage"] == "recipe_other" and "https://blog.naver.com/k/2" not in s
    assert "원문에서 확인" in s and any("본문 미확인" in o["desc"] for o in _options(r))


def test_instagram_only_is_not_silently_replaced(make_ai):
    svc, sid = _other_list(make_ai)
    r = svc.handle(sid, message="인스타그램 것만 보여줘")
    s = flat(r["blocks"])
    assert "인스타그램은 아직 연결되지 않아" in s and "몰래 바꾸지 않았어요" in s and "clarify_form" not in s


def test_source_only_keeps_dish(make_ai):
    svc, sid = _other_list(make_ai)
    r = svc.handle(sid, message="네이버 말고 유튜브로")
    s = flat(r["blocks"])
    assert r["stage"] == "recipe_other" and "유튜브" in s and "다른 출처로 대신하지 않았어요" in s or "유튜브**만" in s


def test_question_is_not_a_change():
    from app.services.recipe_chat.service import external_refine

    assert external_refine("치즈 빼도 괜찮아?") is None
    assert external_refine("치즈는 빼고 찾아줘") == {
        "exclude": ["치즈", "리코타", "모차렐라", "부라타", "페타"],
        "label": "치즈",
    }
