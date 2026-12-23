"""Ollama 는 부르는 곳이 정한 모델로 돌아야 한다 (2026-12-23) — 전에는 늘 OLLAMA_MODEL 로 돌았다."""

from __future__ import annotations

import json

import pytest

from app.services.nlu.llm_client import LLMClient
from scripts import eval_local_model as ev


class _Reply:
    def __init__(self, model):
        self.model = model

    def raise_for_status(self):
        pass

    def json(self):
        return {"model": self.model, "message": {"content": '{"ok": true}'}}


def _post(seen, served=None):
    def post(url, json, timeout):
        seen.append(json["model"])
        return _Reply(served or json["model"])

    return post


@pytest.mark.parametrize(
    "model, env, want",
    [
        ("gemma4:26b", {"OLLAMA_MODEL": "qwen2.5:7b"}, "gemma4:26b"),  # 정한 모델이 설정값보다 먼저
        ("gemma4:26b", {}, "gemma4:26b"),
        (None, {"OLLAMA_MODEL": "gemma4:26b"}, "gemma4:26b"),  # 정하지 않으면 설정값
        (None, {}, "qwen2.5:7b"),
        (None, {"OLLAMA_MODEL": " "}, "qwen2.5:7b"),  # 빈 설정은 없는 것과 같다
    ],
)
def test_the_request_uses_the_chosen_model(model, env, want):
    seen = []
    client = LLMClient("s", provider="ollama", env=env, http_post=_post(seen), model=model)
    assert client.chat_json("안녕") == {"ok": True}
    assert seen == [want] and client._model_name() == want and client.served_model == want


def _run(monkeypatch, capsys, post):
    from app.services.ai import dataset

    row = {"messages": [{"content": "s"}, {"content": "u"}, {"content": json.dumps({"ok": True})}]}
    monkeypatch.setattr(dataset.DatasetStore, "export", lambda self, task, labels: {"test": [row, row]})
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setattr("requests.post", post)
    code = ev.main(["--task", "shop_keyword", "--model", "gemma4:26b"])
    return code, capsys.readouterr().out


def test_the_comparison_runs_the_named_model(monkeypatch, capsys):
    seen = []
    code, out = _run(monkeypatch, capsys, _post(seen))
    assert code == 0 and seen == ["gemma4:26b"] * 2 and "정답 2 (100.0%)" in out


def test_the_comparison_stops_when_another_model_answers(monkeypatch, capsys):
    seen = []
    code, out = _run(monkeypatch, capsys, _post(seen, served="qwen2.5:7b"))
    assert code == 1 and len(seen) == 1 and "멈춤" in out and "qwen2.5:7b" in out


def test_the_comparison_says_why_nothing_answered(monkeypatch, capsys):
    def post(url, json, timeout):
        raise OSError("model not found")

    code, out = _run(monkeypatch, capsys, post)
    assert code == 1 and "응답 없음" in out and "model not found" in out


def test_latest_tag_is_the_same_model():
    assert ev.same_model("gemma4", "gemma4:latest") and not ev.same_model("gemma4:26b", "gemma4:12b")
    assert not ev.same_model("gemma4", None)
