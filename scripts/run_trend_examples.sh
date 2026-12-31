#!/bin/bash
# 매일 10:00 launchd 실행: 홈 화면 예시 질문 JSON 생성 (표준 라이브러리만 쓰므로 파이썬 버전 변경과 무관)
# 2026-11-04 integrated_system 에서 옮김 → frontend/src/data 에 저장, 화면은 /api/trend-examples 로 그날 파일을 읽는다
cd "$(dirname "$0")/.." || exit 1
mkdir -p var/logs
LOG="var/logs/trend_examples_$(date +%Y%m%d).log"
PY=/usr/bin/python3
[ -x "$PY" ] || PY="$(command -v python3)"
# 2026-11-22: 어제 하루 순위가 아직 없으면 먼저 받는다 (순위 수집기 실행 시각과 상관없이 그날 순위로 예시를 만들게)
RANK_DIR="${NAVER_DAILY_RANK_DIR:-$HOME/food_recommend/daily_food_rank}"
BACKFILL="$HOME/food_recommend/trend_pipeline/backfill_datalab_rank.py"
YESTERDAY="$(date -v-1d +%F 2>/dev/null || date -d yesterday +%F)"
{
  echo "== $(date '+%F %T') 시작 ($PY)"
  # 2026-12-16: 맥을 켠 직후 등 인터넷이 아직 안 되면 5분마다 확인하며 기다린다 (그날 22시까지)
  online() { "$PY" -c 'import socket; socket.create_connection(("openapi.naver.com", 443), 10).close()' 2>/dev/null; }
  while ! online; do
    if [ "$(date +%H)" -ge 22 ]; then echo "-- 오늘은 인터넷이 안 돼 만들지 못함"; exit 0; fi
    echo "-- $(date '+%T') 인터넷 연결을 기다림"; sleep "${ONLINE_RETRY_SEC:-300}"
  done
  # 2026-12-16: 네이버에 어제 순위가 10시까지 안 올라온 날(12-12·13 '0건')은 11시 30분까지 20분마다 다시 받아 본다
  while [ -f "$BACKFILL" ] && [ ! -f "$RANK_DIR/food_$YESTERDAY.csv" ]; do
    echo "-- $(date '+%T') 어제($YESTERDAY) 하루 순위 받기"
    "$PY" "$BACKFILL" --daily && break
    if [ "$(date +%H%M)" -ge 1130 ]; then echo "-- 하루 순위 받기 실패 (있는 자료로 계속)"; break; fi
    echo "-- 20분 뒤 다시 받아 봄"; sleep "${RANK_RETRY_SEC:-1200}"
  done
  # 2026-11-22 (3-C): ③칸 '오늘의 생활' — 오늘 날씨를 한 번 받아 var/weather/ 에 (실패해도 계속, ③은 레시피 카드로)
  "$PY" scripts/fetch_weather.py || echo "-- 날씨 받기 실패 (③칸은 레시피 카드)"
  "$PY" scripts/update_trend_examples.py
  # 2026-11-22: 올리기 전에 예시를 실제로 검색해 보고 엉뚱한 결과·메인에 맞지 않는 예시는 다음 후보로 (uv 필요)
  UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
  if [ -x "$UV" ]; then
    "$UV" run python scripts/verify_trend_examples.py || echo "-- 검증 실패 또는 통과 3개 미만 (원래 예시 유지)"
    # 2026-12-31: 저녁 6시~새벽 2시에 보일 야식 카드. 실패해도 낮 카드는 이미 저장됐고, 저녁에도 낮 카드가 나온다
    if "$UV" run python scripts/update_night_examples.py; then
      "$UV" run python scripts/verify_trend_examples.py --night || echo "-- 야식 카드 검증 실패 (저녁에도 낮 카드)"
    else
      echo "-- 야식 카드 후보를 만들지 못함 (저녁에도 낮 카드)"
    fi
  else
    echo "-- uv 없음: 예시 검증 건너뜀"
  fi
  echo "== 종료 exit=$?"
} >> "$LOG" 2>&1
