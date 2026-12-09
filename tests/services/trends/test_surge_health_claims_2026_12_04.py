"""건강기능식품도 추천하되(2026-12-04 사용자) AI 추정 원인 문장에 효능 문구가 있으면 고객에게 보이지 않는다."""

import pytest

from app.services.trends.surge import NOT_PUBLIC_RE


@pytest.mark.parametrize("text", ["숙면에 좋다는 후기가 늘었어요", "잠이 잘 온다는 후기", "면역력 관리 관심이 커졌어요",
                                  "피로 회복 영양제로 주목", "다이어트 식품으로 화제"])
def test_health_claims_hidden(text):
    assert NOT_PUBLIC_RE.search(text)


@pytest.mark.parametrize("text", ["수면 영양제 후기 글이 늘며 관심이 커진 것으로 보여요", "겨울 간식으로 관심이 늘었어요",
                                  "방송에 나온 뒤 검색이 늘었어요"])
def test_plain_causes_shown(text):
    assert not NOT_PUBLIC_RE.search(text)
