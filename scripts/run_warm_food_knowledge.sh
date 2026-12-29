#!/usr/bin/env bash
# launchd 가 매주 일요일 새벽 3시에 부른다 (ops/launchd/com.commerce_ai.warm_food_knowledge.plist, 2026-11-11).
# 자주 묻는 식품 답을 DeepSeek 한가한 시간에 미리 만들어 저장. 기록: var/log/warm_food_knowledge.log
set -uo pipefail
cd "$(dirname "$0")/.."
mkdir -p var/log
LOG=var/log/warm_food_knowledge.log
PY=.venv/bin/python
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 시작"
  if [ ! -x "$PY" ]; then
    echo ".venv 가 없어요 — 저장소에서 uv sync 를 먼저 실행해 주세요."
    exit 1
  fi
  # 도는 동안만 잠자기를 막는다 (caffeinate -i). 끝나면 맥의 '잠자기' 설정대로 다시 잠든다.
  KEEP=""; command -v caffeinate >/dev/null 2>&1 && KEEP="caffeinate -i"
  PYTHONUNBUFFERED=1 $KEEP "$PY" scripts/warm_food_knowledge.py
  RC=$?
  PYTHONUNBUFFERED=1 $KEEP "$PY" -m scripts.warm_menu_ideas   # 2026-12-29 메뉴 추천도 미리
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') 끝 (종료 코드 $RC)"
} >>"$LOG" 2>&1
