"""부르는 곳이 정한 시간 제한이 OpenAI 길에도 전달된다 (2026-12-17 — 전에는 기본값 10분·다시 2번)."""

from __future__ import annotations

import pytest

from app.services.nlu.llm_client import WRITE_TIMEOUT, LLMClient


def sent(task, timeout, **env):
    seen = []

    class Fake:
        def __init__(self, **kw):
            seen.append(kw)
            raise TimeoutError

    client = LLMClient(
        "s", provider="deepseek", timeout=timeout, env={"OPENAI_API_KEY": "k", **env}, openai_factory=Fake, task=task
    )
    client.fallback = client.fallback and None
    with pytest.raises(TimeoutError):
        client.chat_json("두부 추천")
    return seen[0]


def test_short_tasks_use_their_own_limit():
    got = sent("chat_intent", 15.0)
    assert got["timeout"] == 15.0 and got["max_retries"] <= 1


def test_long_answers_are_not_cut_short():
    assert sent("food_knowledge", 40.0)["timeout"] == WRITE_TIMEOUT
    assert sent("recipe_consult", 120.0)["timeout"] == 120.0


def test_follow_reading_never_asks_twice():
    got = sent("follow_read", 6.0)
    assert got == {"api_key": "k", "timeout": 6.0, "max_retries": 0}
