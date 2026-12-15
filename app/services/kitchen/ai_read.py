"""4단계 ① AI 읽기 — 규칙(extract.read)이 아무것도 못 읽은 조리 대화 말만 AI 가 **정해진 칸**으로 읽는다 (2026-12-15).

- 언제: 조리·준비 대화 중(기억에 지금 요리가 있음)인데 규칙이 요리 이름 말고는 읽은 게 없을 때만. 켜기: KITCHEN_AI_READ=on.
- 어디로: 고객 문장이 들어가므로 customer_route(OpenAI → 실패하면 Claude) — DeepSeek 로 보내지 않는다 (11-21 결정).
  개인정보로 보이는 문장은 LLMClient 가 보내기 전에 막는다.
- 서버 검증: ① 허용된 칸·값만 ② 칸마다 손님 문장에서 그대로 따온 근거(evidence)가 문장 안에 실제로 있어야 함
  ③ 상품 찾기 부탁은 근거에 '추천·찾아·사·주문' 같은 부탁 말이 있어야 함 — 하나라도 어긋나면 그 칸은 버린다.
- 실패·시간 초과·꺼짐이면 아무것도 더하지 않는다(규칙 읽기 그대로).
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable

TASK = "kitchen_read"
_STAGES = {"cooking", "done", "next", "plan"}
_REQUESTS = {"summary", "shortage", "buy_list", "search", "recipe"}
_CONDS = {"keep_flour", "no_add", "no_oil", "method_only", "less_oil", "keep_thick", "no_more_salt"}
_RESULTS = {"worse", "no_change", "hard_outside", "burnt", "better", "thin", "salty_now", "tough_now"}
_ACTIONS = {
    "recook",
    "heat_up",
    "heat_down",
    "lid",
    "oil_more",
    "microwave",
    "air_fryer",
    "cook_more",
    "water_more",
    "salt_more",
    "boil_more",
}
_SEARCH_CUE = re.compile(r"추천|찾아|사\s*(?:고|려|야)|살\s*(?:래|게|까)|주문|구매|상품|어디서")

SYSTEM = """너는 요리 상담 대화의 한 문장을 정해진 칸으로만 읽는 도구야. 답을 쓰지 말고 JSON 만 돌려줘.
칸(모르면 빼):
- stage: cooking(지금 조리 중) | done(다 만들었음) | next(다음에 잘 만들고 싶음) | plan(앞으로 만들 계획)
- symptoms: 손님이 말한 문제를 짧은 한국어 낱말로 (예: "눅눅함", "짬") — 지어내지 마
- cond: keep_flour(가루 그대로) | no_add(재료 추가 안 함) | no_oil(기름 안 씀) | method_only(방법만) | less_oil | keep_thick | no_more_salt 중 손님이 원한 것 → true
- tried: [{"action": recook|heat_up|heat_down|lid|oil_more|microwave|air_fryer|cook_more|water_more|salt_more|boil_more,
           "result": worse|no_change|hard_outside|burnt|better|thin|salty_now|tough_now}]
- requests: summary(조건 정리) | shortage(부족한 재료) | buy_list(살 재료) | search(상품 찾기) | recipe(레시피)
- correction: 앞서 한 말을 고치는 말이면 true
각 칸마다 evidence 에 손님 문장에서 **그대로 복사한** 근거 조각을 적어: {"evidence": {"stage": "다 부쳤는데", ...}}
형식: {"stage": ..., "cond": {...}, "tried": [...], "requests": [...], "correction": bool, "evidence": {...}}"""

# 시험에서 바꿔 끼우는 자리 — (system, task) → chat_json(text) 를 가진 객체
CLIENT_FACTORY: Callable[[], Any] | None = None


def enabled(env: dict | None = None) -> bool:
    return ((env or os.environ).get("KITCHEN_AI_READ") or "").strip().lower() in ("1", "on", "true", "yes")


_READ_KEYS = (
    "stage",
    "symptoms",
    "answers",
    "cond",
    "tried",
    "history",
    "inventory",
    "requests",
    "questions",
    "correction",
    "unknown",
    "declined",
    "servings",
    "when",
    "pace",
    "avoid_always",
    "targets",
    "prohibits",
)


def should_ask(reading: dict, state: dict) -> bool:
    """규칙이 요리 이름 말고 아무것도 못 읽었고, 지금 조리·준비 대화 중이고, 문장이 질문·부탁·사실을 담을 만큼 길 때."""
    t = reading.get("text") or ""
    if not (4 <= len(t) <= 120) or not (state.get("kitchen") or {}).get("active"):
        return False
    if any(reading.get(k) for k in _READ_KEYS):
        return False
    return not re.fullmatch(r"(?:응|네|넵|예|아니|고마워|감사|ㅇㅋ|ok|오케이)[\s.!~?]*", t, re.I)


def _client():
    if CLIENT_FACTORY is not None:
        return CLIENT_FACTORY()
    from app.services.nlu.llm_client import LLMClient

    return LLMClient(SYSTEM, provider="deepseek", task=TASK, timeout=8.0)  # customer_route 가 OpenAI·Claude 로 바꾼다


def validate(raw: dict, text: str) -> dict[str, Any]:
    """AI 가 돌려준 칸 중 허용된 값이고 근거가 문장에 실제로 있는 것만."""
    t = " ".join(text.split())
    ev = raw.get("evidence") if isinstance(raw.get("evidence"), dict) else {}

    def has(key: str) -> bool:
        e = ev.get(key)
        return isinstance(e, str) and 1 < len(e.strip()) and " ".join(e.split()) in t

    out: dict[str, Any] = {}
    if raw.get("stage") in _STAGES and has("stage"):
        out["stage"] = raw["stage"]
    cond = raw.get("cond") if isinstance(raw.get("cond"), dict) else {}
    keep = {k: True for k, v in cond.items() if k in _CONDS and v is True}
    if keep and has("cond"):
        out["cond"] = keep
    tried = []
    for it in raw.get("tried") or []:
        if isinstance(it, dict) and it.get("action") in _ACTIONS and it.get("result") in _RESULTS:
            tried.append({"action": it["action"], "result": it["result"]})
    if tried and has("tried"):
        out["tried"] = tried[:2]
    req = [r for r in raw.get("requests") or [] if r in _REQUESTS]
    if "search" in req and not (has("requests") and _SEARCH_CUE.search(ev.get("requests") or "")):
        req.remove("search")  # 상품 찾기는 손님 문장에 부탁 말이 있을 때만
    if req and has("requests"):
        out["requests"] = list(dict.fromkeys(req))
    if raw.get("correction") is True and has("correction"):
        out["correction"] = True
    return out


def read(text: str, client=None) -> dict[str, Any]:
    """AI 읽기 — 검증을 통과한 칸만, 실패하면 빈 dict."""
    try:
        raw = (client or _client()).chat_json(text)
    except Exception:  # noqa: BLE001 — 꺼짐·시간 초과·개인정보 차단 모두 규칙 읽기 그대로
        return {}
    if not isinstance(raw, dict):
        return {}
    got = validate(raw, text)
    if got:
        got["by"] = "ai"
    return got
