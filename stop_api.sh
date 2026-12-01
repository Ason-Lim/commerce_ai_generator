#!/usr/bin/env bash
# 백엔드(:8001)와 화면 개발 서버(:5173)를 끈다 (2026-11-02).
# 'Address already in use' 가 나올 때 — 자동 재시작 모드는 프로그램이 둘이라 Ctrl+C 를 놓치면 남는다.
for port in "${API_PORT:-8001}" 5173; do
  pids=$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
  [ -z "$pids" ] && continue
  echo "포트 $port 종료: $pids"
  kill $pids 2>/dev/null || true
  sleep 1
  left=$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
  [ -n "$left" ] && kill -9 $left 2>/dev/null || true
done
echo "완료"
# 2026-12-01: 자동 실행(launchd KeepAlive)이 등록돼 있으면 곧 다시 켜진다 — 알려 준다
if command -v launchctl >/dev/null 2>&1 && launchctl print "gui/$(id -u)/com.commerce_ai.api" >/dev/null 2>&1; then
  echo "참고: 자동 실행 서버(com.commerce_ai.api)가 등록돼 있어 몇 초 뒤 다시 켜져요."
  echo "      새 코드로 다시 켜기만 하려면 ./run_prod.sh 하나면 돼요. 완전히 끄려면 ./ops/launchd/install_api.sh --remove"
fi
