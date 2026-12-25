"""2026-12-24 사용자 결정: OpenAI 가 멈춰도 손님 문장을 Claude 로 넘기지 않는다 — 그때도 대화는 규칙 답으로 이어진다."""

from __future__ import annotations

import json

import pytest

SAYS = [
    "사과 추천해줘",
    "딸기 언제부터 맛있어? 품종별 차이 알려줘",
    "두부 어떻게 보관해?",
    "닭고기는 익혀야 먹어도 돼?",
    "김치찌개 만드는 법 알려줘",
    "참치 샐러드 식감을 살리는 재료 알려줘",
    "생새우로 4인분 저녁 메뉴 짜줘",
    "굴국밥 1인분에 굴 몇 g 필요해?",
    "동생 공연 끝나고 대기실에 먹을 거 좀 놓으려고요",
    "우리 강아지 산책줄 어디서 사?",
]


@pytest.fixture
def down(monkeypatch, sqlite_db, shopping):
    """실제 조립(build_default_service) 그대로, 바깥만 막는다: OpenAI 는 실패하고 Claude 로 나가는 것은 모두 적는다."""
    from app.api import chat_routes
    from app.services.nlu import llm_client

    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.setenv(key, "x")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")
    monkeypatch.setenv("CUSTOMER_LLM_PROVIDER", "openai")
    monkeypatch.setenv("CHAT_FIRST_READ", "on")
    for key in ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "YOUTUBE_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(llm_client, "RETRY_WAIT", 0)
    sent = {"openai": [], "other": []}

    def openai_down(self, user_text, temperature):
        sent["openai"].append(self.task)
        raise ConnectionError("openai down")

    def other(self, user_text, *_a):
        sent["other"].append((self.task, user_text))
        raise ConnectionError("not in tests")

    def post(url, **kw):
        sent["other"].append((url, json.dumps(kw.get("json"), ensure_ascii=False)))
        raise ConnectionError("not in tests")

    monkeypatch.setattr(llm_client.LLMClient, "_openai", openai_down)
    monkeypatch.setattr(llm_client.LLMClient, "_anthropic", other)
    monkeypatch.setattr(llm_client.LLMClient, "_deepseek", other)
    monkeypatch.setattr("httpx.post", post)
    monkeypatch.setattr(chat_routes, "engine_db", lambda: sqlite_db)
    service = chat_routes.build_default_service()
    service.shopping = shopping
    return service, sent


def test_chat_goes_on_without_sending_the_sentence_elsewhere(down):
    service, sent = down
    for say in SAYS:
        res = service.handle(None, message=say)
        assert any(b["type"] in ("text", "product_list", "notice") for b in res["blocks"]), say
        assert not [x for x in sent["other"] if say in x[1]], say
    assert sent["openai"]  # 실제로 OpenAI 를 부르려다 실패한 길을 지났다
