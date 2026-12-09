"""2026-12-07 사용자: '확인된 원인 출처'를 적었는데 급상승 목록의 계기 칸이 AI 추정 그대로였다.

읽을 때(surge.load) data/keyword_events.csv 출처를 계기로 덧씌우고, 리포트 파일(save)에는 AI 추정만 남긴다.
"""
from __future__ import annotations

import json

from app.services.trends import surge

AI = {"cause": "제목에서 계기를 찾지 못했어요", "kind": "불명", "confidence": "low",
      "label": "AI 추정 · 블로그 제목 기준", "public": True}
EV = {"label": "입질의 추억 유튜브: 황새치 뱃살을 소개", "url": "https://youtu.be/x", "date": "2026-12-04", "kind": "youtube"}


def _report(until="2026-12-06"):
    return {"generated_at": "2026-12-07T13:00:00+09:00", "data_until": until,
            "items": [{"keyword": "황새치뱃살", "cause": dict(AI)}, {"keyword": "통밀주머니빵", "cause": dict(AI)}]}


def _events(kw):
    return [dict(EV)] if kw == "황새치뱃살" else []


def test_confirmed_source_replaces_ai_guess_only_for_that_keyword():
    rep = surge.with_confirmed_causes(_report(), _events)
    a, b = rep["items"]
    assert a["cause"]["cause"] == EV["label"] and a["cause"]["label"] == surge.CONFIRMED_LABEL
    assert a["cause"]["kind"] != "불명" and a["cause"]["public"] and a["cause"]["url"] == EV["url"]
    assert a["cause_ai"] == AI
    assert b["cause"] == AI and "cause_ai" not in b


def test_source_after_report_date_is_not_attached():
    rep = surge.with_confirmed_causes(_report(until="2026-12-02"), _events)
    assert rep["items"][0]["cause"] == AI


def test_applying_twice_keeps_the_ai_guess():
    rep = surge.with_confirmed_causes(surge.with_confirmed_causes(_report(), _events), _events)
    assert rep["items"][0]["cause_ai"] == AI


def test_save_writes_only_the_ai_guess(tmp_path):
    rep = surge.with_confirmed_causes(_report(), _events)
    path = surge.save(rep, {"TREND_SURGE_DIR": str(tmp_path)})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["items"][0]["cause"] == AI and "cause_ai" not in saved["items"][0]
    assert rep["items"][0]["cause"]["label"] == surge.CONFIRMED_LABEL      # 들고 있던 리포트는 그대로
