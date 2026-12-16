#!/usr/bin/env bash
# 매일 10시부터 "지금 뜨는 식품 리포트 만들기"을 launchd 에 등록 (다시 실행하면 새 설정으로 바꿔 등록).
#   ./ops/launchd/install_trend_surge.sh            → 등록
#   ./ops/launchd/install_trend_surge.sh --remove   → 해제
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
LABEL=com.commerce_ai.trend_surge
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "--remove" ]; then
  rm -f "$DEST"
  echo "해제했어요."
  exit 0
fi
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/var/trends"
sed "s#__REPO__#$REPO#g" "$REPO/ops/launchd/$LABEL.plist" > "$DEST"
plutil -lint "$DEST" >/dev/null
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "등록했어요: 매일 10시부터 두 시간마다 확인 · 맥을 켰을 때도 확인 (오늘 리포트가 있으면 바로 끝나요)"
echo "기록: $REPO/var/trends/launchd.log"
launchctl print "gui/$(id -u)/$LABEL" | grep -E "state|path" | head -3 || true
