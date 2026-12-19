"""2026-12-19 시험 PDF 8 '예산 변경 및 취소' — '초콜릿 없는 간식'은 초콜릿을 찾지 않고 빼고, 한글 숫자 예산·'방금 건 취소'·
'양은 좀 많아도 괜찮아'·'초콜릿 제외한 건 그대로야'·'한 문장으로 정리'를 같은 조건 하나로 답한다."""

from __future__ import annotations

import pytest

from app.services.chat import brief, buy_help, cond_say
from app.services.chat.budget import parse_budget
from tests.dialog_eval import world as world_mod
from tests.dialog_eval.world import _cp
from tests.services.chat.test_talk_gate_2026_12_18 import snack, talk  # noqa: F401


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("예산은 이만 원까지 올려도 돼", "2만원 이하"),
        ("삼만 원 이하로", "3만원 이하"),
        ("이만원까지", "2만원 이하"),
        ("오만 원대", "5만원대"),
        ("만 원 이하", "1만원 이하"),
    ],
)
def test_korean_number_budget(text, label):
    assert parse_budget(text)["label"] == label


def test_korean_word_is_not_number():
    assert parse_budget("이만 가볼게") is None


def test_excluded_words():
    assert brief.excluded("초콜릿 없는 간식, 만 원 이하, 혼자 조금만 먹을 걸로.") == ["초콜릿"]
    assert brief.excluded("견과 안 든 과자") == ["견과"]
    assert brief.excluded("조리할 필요 없는 간식") == []


def test_reads():
    assert buy_help.read("아니, 방금 건 취소.") == "undo"
    assert buy_help.read("예산은 이만 원까지 올려도 돼") == "budget_change"
    assert buy_help.read("대신 양은 좀 많아도 괜찮아.") == "big_ok"
    assert cond_say.read("최종 조건을 한 문장으로 정리해 줘.") == {"kind": "one_line"}
    assert cond_say.read("초콜릿 제외한 건 그대로야.") == {"kind": "keep", "word": "초콜릿"}
    assert cond_say.read("지금 조건 정리해 줘") is None


def test_pdf8_flow(snack, monkeypatch):  # noqa: F811
    monkeypatch.setitem(world_mod.EXTRA, "초콜릿", [_cp("밀카 오레오 밀크 초콜릿", 5900, 31)])
    got = talk(
        snack,
        "초콜릿 없는 간식, 만 원 이하, 혼자 조금만 먹을 걸로.",
        "예산은 이만 원까지 올려도 돼",
        "아니, 방금 건 취소.",
        "대신 양은 좀 많아도 괜찮아.",
        "초콜릿 제외한 건 그대로야.",
        "최종 조건을 한 문장으로 정리해 줘.",
    )
    assert "초콜릿" not in got[0]["queries"] and "초콜릿 빼고" in got[0]["conds"] and "1만원 이하" in got[0]["conds"]
    assert all("초콜릿" not in i["title"] for i in got[0]["items"])
    assert "2만원 이하" in got[1]["text"] and "2만원 이하" in got[1]["conds"]
    assert (
        "**1만원 이하**로 되돌렸어요" in got[2]["text"]
        and "1만원 이하" in got[2]["conds"]
        and got[2]["queries"] != ["취소"]
    )
    assert (
        "넉넉한 구성도" in got[3]["text"]
        and "양은 조금 넉넉해도 괜찮음" in got[3]["conds"]
        and "1만원 이하" in got[3]["conds"]
    )
    assert got[4]["stage"] == "cond_keep" and "**초콜릿** 빼기는 그대로예요" in got[4]["text"] and not got[4]["queries"]
    one = got[5]["text"]
    assert got[5]["stage"] == "cond_one_line"
    assert one == "초콜릿을 뺀 간식을 **1만원 이하**로 찾고 있고, 혼자 드실 용도이고 양은 조금 넉넉해도 괜찮아요."
    assert "2만원" not in one and "작은 구성" not in one
