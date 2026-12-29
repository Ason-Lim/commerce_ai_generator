"""문의하기 화면 접수 (2026-12-29 사용자 결정 '문의 나누기부터').

* 손님이 문의하기(/#/help)에서 **[문의 보내기]를 눌렀을 때만** 접수한다. AI 를 부르지 않는다.
* 이름·연락처 칸이 없다. 글에 적힌 전화번호·이메일 모양은 저장 전에 가리고, 알레르기 이야기는 남기지 않는다(식품 안전 신고는 처리에 필요해 남김).
* 글이 위급하거나 먹고 탈이 난 이야기면 고른 종류와 상관없이 그 분야로 접수한다 (놓치면 안 되는 것).
* 답은 관리자만 쓴다(tickets.answer). 손님은 내 보관함 → 문의에서 본다.
* 남용 막기: 접속 주소마다 1시간 5건, 전체 1시간 200건. 주소는 해시로 메모리에만 둔다.
"""

from __future__ import annotations

import hashlib
import re
import threading
import time

from app.services.cs import tickets
from app.services.privacy import allergy, pii

# 화면의 종류 → 접수 분야
KINDS = {
    "site": "site",
    "recommend": "recommend",
    "food_safety": "food_safety",
    "privacy": "privacy",
    "order": "dispute",
}
MAX_TEXT = 500
MIN_TEXT = 5
PER_CLIENT_HOUR = 5
ALL_HOUR = 200
OWNER_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

_LOCK = threading.Lock()
_HITS: dict[str, list[float]] = {}


def _limited(client: str) -> bool:
    now = time.monotonic()
    key = hashlib.sha256(client.encode()).hexdigest()
    with _LOCK:
        for k in list(_HITS):
            _HITS[k] = [x for x in _HITS[k] if now - x < 3600]
            if not _HITS[k]:
                del _HITS[k]
        if len(_HITS.get(key, [])) >= PER_CLIENT_HOUR or len(_HITS.get("*", [])) >= ALL_HOUR:
            return True
        for k in (key, "*"):
            _HITS.setdefault(k, []).append(now)
    return False


def reset_limits() -> None:  # 시험용
    with _LOCK:
        _HITS.clear()


def submit(owner: str, kind: str, text: str, client: str) -> dict:
    """접수 결과. 접수되지 않았으면 ok=False 와 이유만 — 접수했다고 말하지 않는다."""
    from app.services.chat import domain

    if kind not in KINDS or not OWNER_RE.fullmatch(owner or ""):
        return {"ok": False, "error": "bad"}
    said, hidden = pii.mask(" ".join((text or "").split())[:MAX_TEXT])
    if len(said) < MIN_TEXT:
        return {"ok": False, "error": "short"}
    safety = domain.safety_by_rules(said)
    if safety is None and _limited(client):  # 위급·식품 안전은 횟수로 막지 않는다
        return {"ok": False, "error": "too_many"}
    where = safety.domain if safety else KINDS[kind]
    if where not in ("emergency", "food_safety"):
        said = allergy.scrub(said, allergy.HIDDEN)
    ticket = tickets.create(where, sid=None, owner=owner, summary=said, by="form")
    if ticket is None:
        return {"ok": False, "error": "server"}
    return {"ok": True, "ticket": tickets.public(ticket), "domain": where, "masked": hidden}


__all__ = ["KINDS", "MAX_TEXT", "submit", "reset_limits"]
