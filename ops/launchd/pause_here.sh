#!/usr/bin/env bash
# 이 컴퓨터의 운영 서버·예약 작업을 한꺼번에 멈춘다 — 서버를 다른 컴퓨터로 옮길 때 옛 컴퓨터에서 (맥미니 이전, 2026-12-29).
#   ./ops/launchd/pause_here.sh            → 모두 멈추고, 설정 파일을 보관 폴더로 옮김(다시 로그인해도 켜지지 않게)
#   ./ops/launchd/pause_here.sh --resume   → 보관한 설정을 되돌리고 다시 켬 (되돌리기)
# 대상: com.commerce_ai.* · 홈 카드 예시 · 쿠팡 실적 · 예보 장부(옛 이름). 터미널 창에서 직접 켠 cloudflared 는 멈추지 않고 알려만 준다.
set -euo pipefail
AGENTS="$HOME/Library/LaunchAgents"
KEEP="${PAUSED_DIR:-$HOME/commerce_ai_paused_launchd}"
ME="gui/$(id -u)"
shopt -s nullglob
jobs_in(){ echo "$1"/com.commerce_ai.*.plist "$1"/kr.commerceai.trendexamples.plist "$1"/kr.trendguide.coupang-report.plist "$1"/kr.trendguide.forecast-ledger.plist; }

if [ "${1:-}" = "--resume" ]; then
  n=0
  for f in "$KEEP"/*.plist; do
    L="$(basename "$f" .plist)"
    mv "$f" "$AGENTS/"
    if launchctl bootstrap "$ME" "$AGENTS/$L.plist"; then echo "다시 켬: $L"; n=$((n + 1)); else echo "✘ 켜지 못함: $L"; fi
  done
  echo "다시 켠 작업 ${n}개"; exit 0
fi

mkdir -p "$KEEP"; n=0
for f in $(jobs_in "$AGENTS"); do
  [ -f "$f" ] || continue
  L="$(basename "$f" .plist)"
  launchctl bootout "$ME/$L" 2>/dev/null || true
  mv "$f" "$KEEP/"
  echo "멈춤: $L"; n=$((n + 1))
done
echo "멈춘 작업 ${n}개 — 설정은 $KEEP 에 보관했어요. 되돌리기: ./ops/launchd/pause_here.sh --resume"
sleep 2
if lsof -nP -iTCP:"${API_PORT:-8001}" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "! 포트 ${API_PORT:-8001} 에 서버가 아직 있어요 — ./stop_api.sh 로 꺼 주세요."
fi
if pgrep -x cloudflared >/dev/null 2>&1; then
  echo "! cloudflared(터널)가 아직 켜져 있어요 — 켜 둔 터미널 창에서 Ctrl+C 로 꺼 주세요."
fi
