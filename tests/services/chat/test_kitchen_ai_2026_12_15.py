"""2026-12-15 4단계 — AI 읽기(규칙이 못 읽은 말만, 칸·값·근거 검증) · AI 다듬기(말투만, 숫자·굵게·새 사실 대조)."""

import pytest

from app.services.kitchen import ai_polish, ai_read
from tests.services.chat.test_kitchen_gate_2026_12_11 import flat, recipe_svc  # noqa: F401


class Fake:
    def __init__(self, out):
        self.out, self.calls = out, []

    def chat_json(self, text):
        self.calls.append(text)
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


# ── ① AI 읽기: 검증 ──
def test_validate_keeps_only_allowed_values_with_evidence():
    t = "전 다 부쳤는데 소스 말고 굽는 방법만 듣고 싶어"
    raw = {
        "stage": "done",
        "cond": {"method_only": True, "made_up": True},
        "requests": ["search"],
        "tried": [{"action": "fly", "result": "better"}],
        "evidence": {"stage": "다 부쳤는데", "cond": "굽는 방법만", "requests": "듣고 싶어"},
    }
    got = ai_read.validate(raw, t)
    assert got == {"stage": "done", "cond": {"method_only": True}}  # 상품 찾기는 부탁 말이 근거에 없어 버림


def test_validate_drops_value_without_real_evidence():
    raw = {"stage": "done", "evidence": {"stage": "이미 다 구웠어"}}  # 손님이 하지 않은 말
    assert ai_read.validate(raw, "전이 좀 그렇네") == {}


def test_should_ask_only_when_rules_read_nothing():
    st = {"kitchen": {"active": "해물파전"}}
    assert ai_read.should_ask({"text": "전 다 부쳤는데 영 아니야", "dish": "해물파전"}, st)
    assert not ai_read.should_ask({"text": "해물파전 다 구웠어", "dish": "해물파전", "stage": "done"}, st)
    assert not ai_read.should_ask({"text": "응", "dish": "해물파전"}, st)
    assert not ai_read.should_ask({"text": "전 다 부쳤는데 영 아니야", "dish": "해물파전"}, {})  # 조리 대화 밖


def test_ai_failure_reads_nothing():
    assert ai_read.read("아무 말", Fake(TimeoutError())) == {}


def test_ai_read_in_conversation(recipe_svc, monkeypatch):
    svc, shop = recipe_svc
    fake = Fake({"stage": "done", "evidence": {"stage": "지지고 다 꺼냈"}})
    monkeypatch.setenv("KITCHEN_AI_READ", "on")
    monkeypatch.setattr(ai_read, "CLIENT_FACTORY", lambda: fake)
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    n = len(fake.calls)  # 규칙이 읽은 말에는 부르지 않는다
    svc.handle(sid, message="아까 지지고 다 꺼냈지 뭐")
    kl = svc._load(sid)[0]["kitchen_last"]
    assert len(fake.calls) == n + 1 and kl["reading"].get("read_by") == "ai" and kl["reading"]["stage"] == "done"
    assert not shop.calls


def test_ai_read_off_by_default(recipe_svc, monkeypatch):
    svc, _ = recipe_svc
    fake = Fake({})
    monkeypatch.delenv("KITCHEN_AI_READ", raising=False)
    monkeypatch.setattr(ai_read, "CLIENT_FACTORY", lambda: fake)
    sid = svc.handle(None, message="해물파전을 했는데 처음부터 눅눅해.")["session_id"]
    svc.handle(sid, message="아까 지지고 다 꺼냈지 뭐")
    assert fake.calls == []


# ── ② AI 다듬기: 대조 ──
ORIG = (
    "앞서 해 보셨는데 안 된 방법(팬에 다시 굽기)은 빼고 말씀드릴게요.\n\n"
    "- 한입 크기로 잘라 **단면이 위로 오게** 철망이나 키친타월 위에 잠시 두세요.\n"
    "- 조리 후 2시간 안에 냉장(5℃ 이하)해 주세요."
)


@pytest.mark.parametrize(
    "new,reason",
    [
        (ORIG.replace("2시간", "3시간"), "숫자·단위가 달라짐"),
        (ORIG.replace("**단면이 위로 오게**", "단면이 위로 오게"), "굵게 표시한 말이 빠짐"),
        (ORIG.replace("잠시 두세요", "잠시 두면 반드시 바삭해져요"), "단정·효능 말이 새로 생김"),
        (ORIG.replace("- 조리 후", "조리 후"), "목록 줄 수가 달라짐"),
        (ORIG + " 참기름과 들기름에 버터와 마요네즈를 발라 오븐에서 구우면 고소함이 살아나요.", None),
    ],
)
def test_polish_rejects(new, reason):
    bad = ai_polish.check(ORIG, new)
    assert bad and (reason is None or reason in bad), bad


def test_polish_accepts_tone_only():
    new = ORIG.replace("말씀드릴게요", "알려 드릴게요").replace("잠시 두세요", "잠깐 두세요")
    md, why = ai_polish.polish(ORIG, Fake({"md": new}))
    assert why == [] and md == new


def test_polish_falls_back_to_original():
    md, why = ai_polish.polish(ORIG, Fake({"md": ORIG.replace("5℃", "10℃")}))
    assert md == ORIG and why
    md, why = ai_polish.polish(ORIG, Fake(TimeoutError()))
    assert md == ORIG and why == ["AI 호출 실패"]


def test_polish_in_conversation(recipe_svc, monkeypatch):
    svc, _ = recipe_svc
    monkeypatch.setenv("KITCHEN_AI_POLISH", "on")
    monkeypatch.setattr(ai_polish, "CLIENT_FACTORY", lambda: Fake({"md": "숫자를 바꿔 30분 구우세요"}))
    r = svc.handle(None, message="해물파전 다 구웠는데 처음부터 눅눅해")
    assert "30분" not in flat(r["blocks"])  # 검사 탈락 → 원문
