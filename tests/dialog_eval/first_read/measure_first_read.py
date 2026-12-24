"""첫 문장부터 말뜻을 읽는 시험판(app/services/chat/first_read.py)을 잰다 — 답, AI 부른 수, 토큰, 걸린 시간.

상품은 앞 측정기(flows_1223b)의 시험용 상품이다. 실제 AI 로 잴 때:
    CHAT_FIRST_READ=on HELDOUT_REAL_LLM=1 ADHOC_FILE=... ADHOC_OUT=... FIRST_LOG=... uv run pytest 이 파일 -q -s
끄고 재면(CHAT_FIRST_READ=off) 예전 길 그대로라 전과 후를 같은 문장으로 견준다.
모델 바꾸기: FIRST_READ_PROVIDER=ollama FIRST_READ_MODEL=... (다른 짧은 AI 는 그대로 OpenAI).
FIRST_REPLAY=<앞서 남긴 FIRST_LOG> 를 주면 AI 를 부르지 않고 그때의 해석을 다시 쓴다 — 규칙 쪽만 고쳐 볼 때.
FIRST_LOG 에는 시험 문장이 그대로 남으므로 실제 손님 대화로는 돌리지 않는다.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from app.services.chat import first_read
from tests.dialog_eval.regression.flows_1221d import measure_1221d as base
from tests.dialog_eval.regression.flows_1223b import measure_1223b as shelf

ROOT = Path(__file__).resolve().parents[3]


class Reader:
    """해석기 하나를 감싸 한 번마다 토큰과 시간을 적는다."""

    def __init__(self):
        self.rows: list[dict] = []
        self.replay = None
        if path := os.environ.get("FIRST_REPLAY"):
            self.replay = {}
            for r in json.loads(Path(path).read_text(encoding="utf-8")):
                self.replay.setdefault(json.loads(r["ask"])["문장"], r["out"])
            return
        from dotenv import dotenv_values

        env = {**os.environ, **dotenv_values(ROOT / ".env"), "CUSTOMER_LLM_PROVIDER": "openai"}
        env |= {k: v for k in ("FIRST_READ_PROVIDER", "FIRST_READ_MODEL") if (v := os.environ.get(k))}
        self.client = first_read.client(env)
        self.client.fallback = None  # 다른 AI 로 넘어가면 무엇을 쟀는지 알 수 없다
        self.client._record = self._usage
        self.usage = None

    def _usage(self):
        self.usage, self.client._usage = self.client._usage, None

    def __call__(self, text: str) -> dict:
        if self.replay is not None:
            say = json.loads(text)["문장"]
            if say not in self.replay:
                print("해석 없음:", say)
            self.rows.append({"ask": text, "out": self.replay.get(say)})
            return self.replay[say]
        row = {"ask": text, "out": None, "error": None}
        self.usage, at = None, time.monotonic()
        try:
            row["out"] = self.client.chat_json(text, temperature=0)
            return row["out"]
        except Exception as e:
            row["error"] = type(e).__name__
            raise
        finally:
            u = self.usage or (None, None, None, None)
            row |= {"sec": round(time.monotonic() - at, 2), "in": u[0], "out_tokens": u[1]}
            row["model"] = u[3] or self.client.served_model or self.client._model_name()
            self.rows.append(row)


def test_adhoc(sqlite_db, monkeypatch, tmp_path):
    reader = Reader() if first_read.enabled() or os.environ.get("FIRST_REPLAY") else None
    world_cls = base.World

    def world(db):
        w = world_cls(db)
        w.s.first_reader = reader
        return w

    monkeypatch.setattr(base, "World", world)
    shelf.test_adhoc(sqlite_db, monkeypatch, tmp_path)
    if reader and (path := os.environ.get("FIRST_LOG")):
        Path(path).write_text(json.dumps(reader.rows, ensure_ascii=False, indent=1), encoding="utf-8")
