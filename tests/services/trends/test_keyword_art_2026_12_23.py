"""'지금 뜨는 식품' 카드 그림 종류 — 모르는 이름은 None, 예시 카드(art)는 예전처럼 냄비 (2026-12-23)."""

import pytest

from app.services.trends.examples import art, keyword_art


@pytest.mark.parametrize(
    ("keyword", "kind"),
    [("한효주김", "seafood"), ("티본스테이크", "meat"), ("벨기에초콜릿", "snack"), ("오설록해리포터", None), ("", None)],
)
def test_keyword_art(keyword, kind):
    assert keyword_art(keyword) == kind
    assert art({"keyword": keyword, "question": f"{keyword} 추천해 줘"}) == (kind or "cook")


def test_recipe_question_still_draws_a_pot():
    assert art({"keyword": "대게", "question": "대게 레시피 알려줘"}) == "cook"
