#!/usr/bin/env bash
# 새 컴퓨터에서 예약 작업을 한꺼번에 등록 (맥미니 이전, 2026-12-29). 다시 실행해도 된다.
#   ./ops/launchd/install_all.sh
# 옛 컴퓨터에서 ./ops/launchd/pause_here.sh 로 모두 멈춘 뒤에 실행한다 (같은 일을 두 번 하지 않게).
# 여기에 없는 것: 운영 서버(install_api.sh)와 터널(install_tunnel.sh)은 하나씩 확인하며 따로 켠다.
#   학습 데이터셋 정리(install_dataset_daily.sh)는 맥북에서도 꺼져 있어(2026-12-29 확인) 넣지 않았다.
set -uo pipefail
cd "$(dirname "$0")/../.."
BAD=0
for s in ops/launchd/install_backup.sh ops/launchd/install_collect_bids.sh ops/launchd/install_privacy_retention.sh \
         ops/launchd/install_food_recalls.sh ops/launchd/install_trend_surge.sh ops/launchd/install_forecast_ledger.sh \
         ops/launchd/install_warm_food.sh ops/launchd/install_weekly_improve.sh scripts/install_trend_examples_launchd.sh; do
  echo "── $s"
  bash "$s" || { echo "✘ 등록하지 못했어요: $s"; BAD=$((BAD + 1)); }
done
echo
echo "결과: 등록하지 못한 작업 $BAD"
exit "$BAD"
