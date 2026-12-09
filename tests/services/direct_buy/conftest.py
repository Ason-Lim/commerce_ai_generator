"""직구 테스트 공통 (2026-12-04) — 올리브유는 브랜드 검색이 3번 더 나가므로, 테스트마다 서버 전체 분당 호출 기록을 비운다
(실제 호출은 없고 가짜 http 지만, 한도 계산은 그대로 돌아 테스트를 많이 돌리면 '한도'로 실패할 수 있다)."""

import pytest

from app.services.direct_buy import catalog


@pytest.fixture(autouse=True)
def _clear_minute_slots():
    with catalog._minute_lock:
        catalog._minute.clear()
    yield
