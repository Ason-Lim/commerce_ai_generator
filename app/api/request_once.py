"""같은 요청 한 번만 (2026-12-10 · 설계 4단계 '접수표' · 사용자 PDF '같은 질문 두 번 보냈어').

화면은 보낼 때마다 `message_id` 를 만들고, [다시 시도]는 같은 `message_id` 로 보낸다. 서버는
- 같은 id 가 처리 중이면 새로 실행하지 않고 그 결과를 기다려 같은 답을 돌려준다 (시간 초과로 끊긴 뒤 다시 시도해도 두 번 실행 안 함).
- 끝난 지 2분 안에 같은 id 가 오면 그 답을 다시 돌려준다 — 선택·보관함·대화 기록이 두 번 바뀌지 않는다.
- 상세 이미지 읽기(detail_read) 답은 붙잡아 두지 않는다 (읽은 값 저장 안 함 — 다시 오면 다시 읽음, 바꾸는 것이 없는 요청).
기억은 이 서버 프로세스 메모리에만, 최대 500건·2분. id 가 없으면(옛 화면) 예전처럼 매번 실행.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Callable

TTL = 120.0
MAX = 500
WAIT = 150.0
NO_KEEP = ("detail_read",)

_lock = threading.Lock()
_done: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_running: dict[str, threading.Event] = {}


def _sweep(now: float) -> None:
    while _done and (len(_done) > MAX or next(iter(_done.values()))[0] < now - TTL):
        _done.popitem(last=False)


def run(message_id: str | None, fn: Callable[[], dict]) -> tuple[dict, bool]:
    """(답, 다시 쓴 답인가)."""
    if not message_id:
        return fn(), False
    while True:
        with _lock:
            now = time.monotonic()
            _sweep(now)
            if message_id in _done:
                return _done[message_id][1], True
            ev = _running.get(message_id)
            if ev is None:
                ev = _running[message_id] = threading.Event()
                mine = True
            else:
                mine = False
        if not mine:
            ev.wait(WAIT)
            with _lock:
                if message_id in _done:
                    return _done[message_id][1], True
                if message_id in _running:  # 아직도 처리 중 — 기다리기를 그만두고 알린다
                    return {
                        "stage": "duplicate_pending",
                        "blocks": [
                            {
                                "type": "notice",
                                "data": {
                                    "md": "같은 질문을 아직 처리하고 있어요. 잠시 뒤 다시 확인해 주세요.",
                                    "tone": "info",
                                },
                            }
                        ],
                    }, True
            continue  # 앞 요청이 실패해 기록이 없으면 이번 요청이 실행
        try:
            res = fn()
        except BaseException:
            with _lock:
                _running.pop(message_id, None)
            ev.set()
            raise
        with _lock:
            if (res or {}).get("stage") not in NO_KEEP:
                _done[message_id] = (time.monotonic(), res)
            _running.pop(message_id, None)
        ev.set()
        return res, False


def reset() -> None:
    with _lock:
        _done.clear()
        _running.clear()
