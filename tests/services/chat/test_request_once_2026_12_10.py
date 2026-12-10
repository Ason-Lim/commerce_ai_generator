"""같은 요청 한 번만 (2026-12-10 · message_id)."""

from __future__ import annotations

import threading
import time

import pytest

from app.api import request_once as R


@pytest.fixture(autouse=True)
def _clean():
    R.reset()
    yield
    R.reset()


def test_no_id_runs_every_time():
    n = []
    R.run(None, lambda: n.append(1) or {"stage": "x"})
    R.run(None, lambda: n.append(1) or {"stage": "x"})
    assert len(n) == 2


def test_same_id_runs_once_and_returns_same_answer():
    n = []
    a, rep1 = R.run("s:m1", lambda: n.append(1) or {"stage": "shopping", "blocks": [1]})
    b, rep2 = R.run("s:m1", lambda: n.append(1) or {"stage": "shopping", "blocks": [2]})
    assert n == [1] and a == b and (rep1, rep2) == (False, True)


def test_concurrent_retry_waits_for_first():
    n, out = [], []

    def slow():
        n.append(1)
        time.sleep(0.2)
        return {"stage": "cooking_tip", "blocks": ["tip"]}

    th = threading.Thread(target=lambda: out.append(R.run("s:m2", slow)))
    th.start()
    time.sleep(0.05)
    res, rep = R.run("s:m2", slow)
    th.join()
    assert n == [1] and rep is True and res["blocks"] == ["tip"]


def test_failure_lets_retry_run():
    def boom():
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        R.run("s:m3", boom)
    assert R.run("s:m3", lambda: {"stage": "ok"})[0]["stage"] == "ok"


def test_detail_read_not_kept():
    n = []
    R.run("s:m4", lambda: n.append(1) or {"stage": "detail_read", "blocks": ["읽은 값"]})
    R.run("s:m4", lambda: n.append(1) or {"stage": "detail_read", "blocks": ["읽은 값"]})
    assert len(n) == 2 and not any("읽은" in str(v) for v in R._done.values())


def test_route_uses_message_id(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api import chat_routes

    calls = []

    class Svc:
        def handle(self, sid, **kw):
            calls.append(kw["message"])
            return {"session_id": "sess1", "stage": "cooking_tip", "blocks": []}

    app = FastAPI()
    app.include_router(chat_routes.router)
    app.dependency_overrides[chat_routes.get_chat_service] = lambda: Svc()
    c = TestClient(app)
    body = {"message": "파전 바삭하게 굽는 팁", "message_id": "abcdef123456"}
    r1, r2 = c.post("/api/chat", json=body), c.post("/api/chat", json=body)
    assert r1.status_code == r2.status_code == 200 and calls == ["파전 바삭하게 굽는 팁"]
    assert r2.json()["session_id"] == "sess1"
    assert c.post("/api/chat", json={"message": "x", "message_id": "bad id!"}).status_code == 422
