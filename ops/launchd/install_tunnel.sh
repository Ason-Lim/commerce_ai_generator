#!/usr/bin/env bash
# Cloudflare 터널을 launchd 로 (로그인하면 켜지고, 꺼지면 15초 뒤 다시 켜짐) — 맥미니 이전 (2026-12-29).
#   ./ops/launchd/install_tunnel.sh            → 등록하고 켬
#   ./ops/launchd/install_tunnel.sh --remove   → 해제(터널 꺼짐)
# 같은 터널을 두 컴퓨터에서 켜면 손님 요청이 나뉘어 들어간다 — 옛 컴퓨터의 터널을 끈 뒤에 켠다.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
LABEL=com.commerce_ai.tunnel
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [ "${1:-}" = "--remove" ]; then
  rm -f "$DEST"; echo "해제했어요(터널 꺼짐)."; exit 0
fi
BIN="$(command -v cloudflared || true)"
[ -n "$BIN" ] || { echo "cloudflared 가 없어요 — brew install cloudflared"; exit 1; }
[ -f "$HOME/.cloudflared/config.yml" ] || { echo "~/.cloudflared/config.yml 이 없어요 — 옛 컴퓨터에서 ~/.cloudflared 폴더를 옮겨 주세요."; exit 1; }
"$BIN" --config "$HOME/.cloudflared/config.yml" tunnel ingress validate
for _ in 1 2 3 4 5; do pgrep -x cloudflared >/dev/null || break; sleep 1; done
if pgrep -x cloudflared >/dev/null; then
  echo "이 컴퓨터에서 cloudflared 가 이미 돌고 있어요 — 켜 둔 터미널 창에서 Ctrl+C 로 끈 뒤 다시 실행해 주세요."; exit 1
fi
mkdir -p "$HOME/Library/LaunchAgents" "$REPO/var/log"
sed -e "s#__REPO__#$REPO#g" -e "s#__HOME__#$HOME#g" -e "s#__CLOUDFLARED__#$BIN#g" "$REPO/ops/launchd/$LABEL.plist" > "$DEST"
plutil -lint "$DEST" >/dev/null
launchctl bootstrap "gui/$(id -u)" "$DEST"
echo "등록했어요: 터널이 지금 켜지고, 로그인할 때마다 켜져요(꺼지면 다시 켬)."
echo "기록: $REPO/var/log/tunnel.launchd.log"
