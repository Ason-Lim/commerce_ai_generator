"""식품정보24 점검 스크립트 (2026-12-20) — 가짜 응답으로 원인 구분·키 가림만 확인(실제 서버 호출 없음)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "check_food24_api", Path(__file__).resolve().parents[2] / "scripts" / "check_food24_api.py"
)
f24 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f24)


@pytest.mark.parametrize(
    ("data", "ok", "word"),
    [
        ({"resultCode": "00", "totalCount": 5, "recordset": [{}]}, True, "5건"),
        ({"resultCode": "12", "resultMsg": "NO_OPENAPI_SERVICE_ERROR"}, False, "닫아"),
        ({"resultCode": "30", "resultMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"}, False, "활용신청"),
        ({"resultCode": "00"}, False, "알 수 없는"),  # 목록이 없으면 정상으로 보지 않는다
        ({}, False, "없음"),
    ],
)
def test_judge(data, ok, word):
    got, text = f24.judge(data)
    assert got is ok and word in text


def _run(monkeypatch, env, call, page=lambda *a: (1, [{}])):
    monkeypatch.setattr(f24, "env_values", lambda: env)
    monkeypatch.setattr(f24, "call", call)
    monkeypatch.setattr(f24.fetch_food_ingredients, "page", page)
    return f24.main()


def test_all_ok(monkeypatch):
    good = {"resultCode": "00", "totalCount": 1, "recordset": [{}]}
    assert _run(monkeypatch, {"FOOD24_API_KEY": "k1", "FOODSAFETY_API_KEY": "k2"}, lambda *a: good) == 0


def test_keys_never_printed(monkeypatch, capsys):
    def call(key, op):
        raise OSError(f"https://x/{op}?opapiAtkeyCn={key}")

    def page(key, name, start):
        raise ValueError(f"http://x/{key}/C002")

    env = {"FOOD24_API_KEY": "SECRET24", "FOODSAFETY_API_KEY": "SECRETFS"}
    assert _run(monkeypatch, env, call, page) == 1
    out = capsys.readouterr().out
    assert "SECRET24" not in out and "SECRETFS" not in out and "<KEY>" in out


def test_missing_food24_key_still_checks_c002(monkeypatch, capsys):
    assert _run(monkeypatch, {"FOODSAFETY_API_KEY": "k2"}, lambda *a: pytest.fail("키 없이 호출")) == 1
    out = capsys.readouterr().out
    assert "FOOD24_API_KEY" in out and "C002: 정상" in out
