"""2026-12-20 사용자 결정: 고객이 서비스를 물으면 대표 문구와 소개문으로 답한다 (about_us)."""

from __future__ import annotations

import pytest

from app.services.chat import about_us
from tests.dialog_eval.world import World


@pytest.mark.parametrize(
    "text",
    [
        "트렌드가이드가 뭐야?",
        "여기 뭐하는 곳이야?",
        "슬로건이 뭐야?",
        "트렌드가이드 소개해 줘",
        "브랜드 스토리 알려줘",
        "너 누구야?",
    ],
)
def test_service_questions_answer_with_slogan(sqlite_db, text):
    got = World(sqlite_db).ask(text)
    assert not got["queries"] and not got["items"]
    assert about_us.SLOGAN in got["text"] and "나에게 맞는 선택을 찾아가는 서비스" in got["text"]


def test_slogan_wording():
    assert about_us.SLOGAN == "지금 뜨는 것에서, 나에게 맞는 것으로."
    md = about_us.answer("what")[0]
    assert md.startswith(f"**{about_us.SLOGAN}**") and "후회 없" not in md and "먹잘알" not in md
