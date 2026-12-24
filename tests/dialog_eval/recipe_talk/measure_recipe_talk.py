"""레시피를 보면서 이어 묻는 말을 실제 AI 로 재기 (2026-12-24). 레시피와 상품은 시험용, 이어 묻는 말 읽기만 실제 AI.

실행 (.env 가 다른 곳이면 RECIPE_TALK_ENV=경로): RECIPE_TALK_OUT=/tmp/recipe_talk.md uv run pytest tests/dialog_eval/recipe_talk/measure_recipe_talk.py -q -s
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from tests.services.chat.carbonara_world import service

SAYS = [
    "마늘 넣어도 돼?", "더 자세히 불 조절 알려줘", "크림파스타랑 뭐가 달라?", "치즈는 어떤 걸 골라야 해?", "남은 흰자는 어디에 써?",
    "곁들일 음식 추천해줘", "디저트는 뭐가 좋아?", "좀 더 매콤한 버전도 알려줘", "스파게티 면 말고 펜네로 해도 돼?", "면수는 왜 넣는 거야?",
    "손님 오기 전에 어디까지 해 두면 좋아?", "후추는 꼭 넣어야 해?", "버섯 넣은 버전으로 바꿔줘", "아이가 먹기엔 너무 짤까?", "이거 살찔까?",
    "계란 비린내 나면 어떡해?", "양파를 넣으면 맛이 어떻게 달라져?", "소금은 있어요", "다른 요리 추천해줘", "이 레시피 누가 만든 거야?",
]  # fmt: skip


def test_measure(sqlite_db):
    from dotenv import dotenv_values

    from app.services.chat import recipe_talk
    from app.services.nlu.llm_client import LLMClient

    # OpenAI 로만 잰다 (시험 기본값은 다른 공급자라 .env 값을 먼저 쓴다)
    env = {**os.environ, **dotenv_values(os.environ.get("RECIPE_TALK_ENV") or ".env"), "CUSTOMER_LLM_PROVIDER": "openai"}
    client = LLMClient(recipe_talk.PROMPT, provider="deepseek", env=env, timeout=recipe_talk.TIMEOUT, task=recipe_talk.TASK, thinking=False)
    client.fallback = None
    assert client.provider == "openai", client.provider

    def real(text):
        t0 = time.monotonic()
        try:
            out = client.chat_json(text, temperature=0)
        except Exception as e:  # noqa: BLE001 — 실패도 적는다
            out = {"error": type(e).__name__}
        return out, time.monotonic() - t0

    # 먼저 묻는 문장을 모아 한꺼번에 부르고, 그 답으로 대화를 돌린다
    asked: dict[str, str] = {}
    for say in SAYS:
        s, _ = service(sqlite_db, recipe_reader=lambda t, say=say: asked.__setitem__(say, t))
        sid = s.handle(None, message="까르보나라 레시피 알려줘")["session_id"]
        s.handle(sid, message=say)
    with ThreadPoolExecutor(5) as pool:
        raw = dict(zip(asked, pool.map(real, asked.values()), strict=True))
    lines = [f"공급자 {client.provider}, 부른 문장 {len(raw)}/{len(SAYS)}"]
    for say in SAYS:
        s, shop = service(sqlite_db, recipe_reader=lambda _t, say=say: raw[say][0])
        sid = s.handle(None, message="까르보나라 레시피 알려줘")["session_id"]
        r = s.handle(sid, message=say)
        body = "\n".join(str(b["data"].get("md") or b["data"].get("title") or b["data"].get("items") or "")[:600] for b in r["blocks"])
        out, sec = raw.get(say, (None, 0))
        lines.append(f"\n## {say}\n단계 {r['stage']} · 상품 검색 {shop.calls} · {sec:.1f}초\nAI: {json.dumps(out, ensure_ascii=False)}\n답:\n{body}")
    text = "\n".join(lines)
    if path := os.environ.get("RECIPE_TALK_OUT"):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
