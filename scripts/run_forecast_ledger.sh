#!/usr/bin/env bash
# launchd 가 매주 화요일 11:10 에 부른다 (ops/launchd/com.commerce_ai.forecast_ledger.plist, 2026-12-01).
# 어제(월요일) 기준 예보 저장 — 7일 간격이 안 되면 건너뜀 — + 지난 예보 채점 + 지식 묶음. 기록: var/log/forecast_ledger.log
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p var/log
LOG=var/log/forecast_ledger.log
PY=.venv/bin/python
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 시작"
  if [ ! -x "$PY" ]; then
    echo ".venv 가 없어요 — 저장소에서 uv sync 를 먼저 실행해 주세요."
    exit 1
  fi
  PYTHONUNBUFFERED=1 "$PY" scripts/forecast_ledger.py
  CODE=$?
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 끝 (종료 코드 $CODE)"
  echo "$(date '+%Y-%m-%d %H:%M:%S') $CODE" > var/log/forecast_ledger.status
  if [ "$CODE" -ne 0 ] && command -v osascript >/dev/null 2>&1; then
    osascript -e 'display notification "var/log/forecast_ledger.log 를 확인해 주세요" with title "trendguide 예보 장부 저장 실패"' || true
  fi
} >>"$LOG" 2>&1
