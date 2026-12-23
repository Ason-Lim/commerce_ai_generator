#!/usr/bin/env bash
# launchd 가 매일 새벽 4시 40분에 부른다 (ops/launchd/com.commerce_ai.food_recalls.plist, 2026-12-23).
# 식품안전나라에서 회수·판매중지 목록(전부)과 최근 7일에 바뀐 축산물 원재료를 받는다. 실패하면 앞서 받은 파일을 그대로 쓴다.
# 기록: var/log/food_recalls.log
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p var/log
LOG=var/log/food_recalls.log
PY=.venv/bin/python
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 시작"
  if [ ! -x "$PY" ]; then
    echo ".venv 가 없어요 — 저장소에서 uv sync 를 먼저 실행해 주세요."
    exit 1
  fi
  CODE=0
  PYTHONUNBUFFERED=1 "$PY" scripts/fetch_food_recalls.py || CODE=$?
  PYTHONUNBUFFERED=1 "$PY" scripts/fetch_livestock_ingredients.py || CODE=$?
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 끝 (종료 코드 $CODE)"
  echo "$(date '+%Y-%m-%d %H:%M:%S') $CODE" > var/log/food_recalls.status
  if [ "$CODE" -ne 0 ] && command -v osascript >/dev/null 2>&1; then
    osascript -e 'display notification "var/log/food_recalls.log 를 확인해 주세요" with title "trendguide 회수 목록 받기 실패"' || true
  fi
} >>"$LOG" 2>&1
