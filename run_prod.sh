#!/usr/bin/env bash
# 운영용 (2026-11-02): 화면을 빌드한 뒤 서버 하나(:8001)에서 화면과 API를 함께 보여 준다. 자동 재시작 없음.
#   ./run_prod.sh               → 브라우저에서 http://localhost:8001
#   ./run_prod.sh --skip-build  → 이미 빌드한 화면(frontend/dist)으로 바로 실행
#   클라우드: API_HOST=0.0.0.0 ./run_prod.sh   (앞단에 HTTPS 프록시를 두는 것을 전제로)
set -euo pipefail
cd "$(dirname "$0")"
# 이 저장소의 가상환경이 있으면 그것으로 실행 (source .venv/bin/activate 를 따로 하지 않아도 된다)
if [ -f .venv/bin/activate ]; then set +u; source .venv/bin/activate; set -u; fi

# 2026-12-01: 맥에 자동 실행(ops/launchd/install_api.sh, KeepAlive)이 등록돼 있으면 서버를 직접 띄우지 않는다 —
# 끄자마자 launchd 가 다시 켜서 'address already in use' 가 났다. 화면만 빌드하고 launchd 서버를 새 코드로 다시 켠다.
# (launchd 가 이 스크립트를 부를 때는 터미널이 아니고 XPC_SERVICE_NAME 이 그 이름이라 아래를 건너뛴다 — 스스로 다시 켜는 반복 방지)
LAUNCHD_API=com.commerce_ai.api
if [ -t 1 ] && [ "${XPC_SERVICE_NAME:-}" != "$LAUNCHD_API" ] && command -v launchctl >/dev/null 2>&1 \
   && launchctl print "gui/$(id -u)/$LAUNCHD_API" >/dev/null 2>&1; then
  if [ "${1:-}" != "--skip-build" ]; then
    echo "화면 빌드 중…"
    (
      cd frontend
      if [ ! -d node_modules ] || [ package-lock.json -nt node_modules ]; then npm ci; fi
      npm run build
    )
  fi
  echo "자동 실행 서버($LAUNCHD_API)가 등록돼 있어요 — 그 서버를 새 코드로 다시 켭니다."
  launchctl kickstart -k "gui/$(id -u)/$LAUNCHD_API"
  for _ in $(seq 1 20); do
    sleep 1
    if lsof -nP -iTCP:"${API_PORT:-8001}" -sTCP:LISTEN >/dev/null 2>&1; then
      echo "다시 켜졌어요: http://localhost:${API_PORT:-8001} (기록은 launchd 설정의 로그 파일)"
      exit 0
    fi
  done
  echo "20초 안에 켜지지 않았어요 — launchctl print gui/$(id -u)/$LAUNCHD_API 로 상태를 확인해 주세요."
  exit 1
fi

if lsof -nP -iTCP:"${API_PORT:-8001}" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "포트 ${API_PORT:-8001} 를 이미 쓰는 프로그램이 있어요. 먼저 ./stop_api.sh 로 꺼 주세요."
  lsof -nP -iTCP:"${API_PORT:-8001}" -sTCP:LISTEN
  exit 1
fi

if [ "${1:-}" != "--skip-build" ]; then
  echo "화면 빌드 중…"
  (
    cd frontend
    if [ ! -d node_modules ] || [ package-lock.json -nt node_modules ]; then npm ci; fi
    npm run build
  )
fi

unset API_RELOAD
exec ./run_api.sh
