"""2026-12-19 시험 PDF '너 먹잘알이야' — 가벼운 말 (small_talk): 검색·첫 인사 없이 짧게, 보던 후보는 그대로."""

from __future__ import annotations

import pytest

from app.services.chat import small_talk

NEW = {"turns": []}
LIST = {
    "mode": "shopping",
    "seen": [{"query": "떡볶이", "cards": [{"title": "형부떡볶이 기본맛"}]}],
    "turns": [{"stage": "shopping"}],
}


@pytest.mark.parametrize(
    ("text", "state", "kind"),
    [
        ("너 먹잘알이야", NEW, "persona"),
        ("맛잘알이야?", NEW, "persona"),
        ("너 음식 잘 알아?", NEW, "persona"),
        ("너 먹잘알이네", LIST, "praise"),
        ("존맛탱 찾을 수 있어?", NEW, "tasty"),
        ("존맛탭 찾을 수 있어?", NEW, "tasty"),
        ("JMT 추천해 줘", NEW, "tasty"),
        ("배고파", NEW, "hungry"),
        ("출출한데", NEW, "hungry"),
        ("노맛이면 책임져", LIST, "blame"),
        ("다 거기서 거기네", LIST, "samey"),
        ("피곤해", NEW, "tired"),
        ("야근 중", NEW, "tired"),
        ("오늘 날씨 어때?", NEW, "out"),
        ("로또 번호 알려줘", NEW, "out"),
        ("안녕", LIST, "greet"),
    ],
)
def test_detect(text, state, kind):
    assert small_talk.detect(text, state)["kind"] == kind


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("존맛탱 떡볶이 추천해줘", NEW),  # 식품 이름이 있다 — 검색이 받는다
        ("배고파서 라면 끓일래", NEW),
        ("날씨 추울 때 먹을 국 추천해 줘", NEW),
        ("주식으로 먹을 쌀 추천해 줘", NEW),
        ("안녕", NEW),  # 첫 인사는 원래 첫 인사
        ("다 거기서 거기네", NEW),  # 보던 후보가 없으면 받지 않는다
        ("심심해", NEW),  # 음식 맞히기(guess)가 받는다
        ("맛있는 거 추천해줘", NEW),
    ],
)
def test_not_taken(text, state):
    assert small_talk.detect(text, state) is None


def test_answers_keep_list_and_never_overclaim():
    for k in small_talk.KINDS:
        for shown in (None, LIST["seen"][0]):
            for n in (0, 1):
                md, chips = small_talk.answer({"kind": k, "n": n, "shown": shown, "jmt": False}, "떡볶이")
                assert "이렇게 물어보세요" not in md and "존맛" not in md and "후회 없" not in md
                assert "스트레스" not in md and "당 충전" not in md and "평점 4" not in md
                if shown and k in ("persona", "praise", "greet", "tasty"):
                    assert "보던 **떡볶이** 후보는 그대로" in md
                assert chips


def test_repeat_changes_wording():
    a, _ = small_talk.answer({"kind": "persona", "n": 0, "shown": None}, None)
    b, _ = small_talk.answer({"kind": "persona", "n": 1, "shown": None}, None)
    assert a != b
    st = {"turns": [{"stage": "small_talk_persona"}], "small_talk": {"kind": "persona", "n": 0}}
    assert small_talk.detect("너 먹잘알이야?", st)["n"] == 1


def test_jmt_echo_only_when_customer_used_it():
    md, _ = small_talk.answer({"kind": "tasty", "n": 0, "shown": None, "jmt": True}, None)
    assert md.startswith("좋아요, 같이 찾아봐요.")
