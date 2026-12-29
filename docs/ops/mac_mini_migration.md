# 맥미니 운영 전환 안내 (2026-11-26 작성 · 2026-12-29 지금 시스템과 대조해 고침)

지금 운영 서버는 인텔 맥북(:8001 → Cloudflare 터널 → app.trendguide.kr)입니다. 애플 칩 맥미니로 옮길 때 이 순서대로 합니다.
같은 데이터를 두 컴퓨터가 동시에 내보내지 않게, **맥북을 끈 뒤 맥미니를 켜는 것**이 핵심입니다.
처음 하는 사람이 따라 할 자세한 매뉴얼은 프로젝트 문서 '맥미니 설치와 이전 매뉴얼'에 따로 있습니다. 이 파일은 명령만 모은 요약입니다.

## 12-29 에 예전 안내와 달라진 것
- **PostgreSQL `dashboard_db`(상품·레시피)를 옮기는 순서가 빠져 있었다.** 매일 백업에도 없어서 `scripts/backup_data.sh` 가 함께 뜨도록 고쳤다.
- 터널은 토큰 방식이 아니라 **설정 파일 방식**(`~/.cloudflared/config.yml` + 자격증명 json)이다 → 폴더를 옮기고 `install_tunnel.sh` 로 자동 실행.
- 홈 카드(`frontend/src/data`)는 git 에 없는 폴더라 따로 옮긴다.
- 맥북은 인텔, 맥미니는 애플 칩 → `.venv`·`node_modules` 는 옮기지 않고 새로 만든다. Homebrew 위치는 `/usr/local` → `/opt/homebrew`.
- 맥미니 계정 이름을 맥북과 같게 하면 `.env`·터널 설정·DB 주소의 경로를 고치지 않아도 된다.
- 한꺼번에 멈추기 `pause_here.sh`, 한꺼번에 등록 `install_all.sh` 를 넣었다.

## 0. 미리 준비 (맥미니, 전날까지)
| 할 일 | 왜 |
|---|---|
| 계정 이름을 맥북과 같게 · 마이그레이션 지원은 쓰지 않음 | 경로와 DB 사용자 이름이 그대로 맞음 · 인텔용 프로그램이 섞이지 않음 |
| macOS 업데이트, 시간대 서울, FileVault 끄고 자동 로그인 (문이 잠기는 곳에 둘 때) | launchd 작업은 로그인한 사용자로 돈다. FileVault 가 켜져 있으면 자동 로그인을 못 쓴다 |
| `sudo pmset -a sleep 0 disksleep 0 autorestart 1 womp 1` | 잠자기 없음 · 정전 뒤 자동 켜짐 · 네트워크로 깨우기 |
| 원격 로그인·화면 공유 켜기, 로컬 이름 `macmini` | 맥북에서 자료 보내기 |
| `brew install git uv node sqlite cloudflared tesseract tesseract-lang postgresql@16 pango` | 맥북의 PostgreSQL 이 16 이라 같은 판으로 |
| `~/.zprofile` 에 `brew shellenv` 와 `/opt/homebrew/opt/postgresql@16/bin` | `zsh -lc` 로 도는 예약 작업도 `uv` 를 찾게 |
| `brew services start postgresql@16` | DB 자동 실행 |
| `git clone` → `uv sync` → `uv run playwright install chromium` → `(cd frontend && npm ci && npm run build)` | 코드·패키지·화면. 서버는 아직 켜지 않는다 |
| 네이버 커머스API센터 → 애플리케이션 → **API 호출 IP 에 맥미니 공인 IP 추가** (맥북 IP 는 2주 뒤 지움) | 등록한 IP 에서만 응답. 고정 IP 가 아니면 바뀔 때마다 다시 등록 |

## 1. 맥북에서 멈추고 보내기 (오후, 아침 작업이 끝난 뒤)
```bash
cd ~/commerce_ai_generator && git pull --ff-only     # 맥미니도 같은 커밋으로
./ops/launchd/pause_here.sh                          # 서버·예약 작업 멈춤 (설정은 ~/commerce_ai_paused_launchd 에 보관)
# cloudflared 를 켜 둔 터미널 창에서 Ctrl+C
bash scripts/backup_data.sh                          # 'PostgreSQL 도 백업했어요' 확인
M=mom@macmini.local
rsync -a .env data var $M:commerce_ai_generator/
rsync -a frontend/src/data $M:commerce_ai_generator/frontend/src/
rsync -a "$(ls -1dt ~/commerce_ai_backups/20* | head -1)/postgres/dashboard_db.dump" ~/.cloudflared $M:
rsync -a ~/commerce_ai_paused_launchd/kr.trendguide.coupang-report.plist $M:Library/LaunchAgents/
rsync -a --exclude .venv --exclude node_modules ~/food_recommend ~/food-trend-automation $M:
```
- 비밀 파일(`.env`, `data/admin/corpmall.key`, `var/measure/measure.key`, `~/.cloudflared`)이 들어 있다. 메신저·메일로 보내지 않는다.
- `corpmall.key` 가 없으면 셀러 연락처·입점 서류·폐쇄몰 명단을 못 읽는다.
- 맥미니에서 서버를 한 번 켠 뒤에는 `data`·`var` 를 덮어 보내지 않는다(SQLite 임시 파일이 섞임). 다시 보내야 하면 맥미니를 `pause_here.sh` 로 멈추고 두 폴더를 다른 이름으로 옮긴 뒤 보낸다.

## 2. 맥미니에서 켜기
```bash
createdb -T template0 -E UTF8 --locale=en_US.UTF-8 dashboard_db
pg_restore --no-owner -j 4 -d dashboard_db ~/dashboard_db.dump && psql dashboard_db -qc analyze
cd ~/commerce_ai_generator && uv sync && (cd frontend && npm ci && npm run build)
./ops/launchd/install_api.sh        # 운영 서버 → http://localhost:8001 에서 먼저 확인
./ops/launchd/install_tunnel.sh     # app.trendguide.kr 연결
./ops/launchd/install_all.sh        # 예약 작업 9개
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/kr.trendguide.coupang-report.plist
bash scripts/backup_data.sh
```

## 3. 확인
```bash
bash scripts/check_server_ready.sh      # ✘ 가 0 이어야 함 (고정 IP 면 앞에 EXPECTED_PUBLIC_IP=...)
bash scripts/run_load_test.sh           # 부하 시험 (시험 서버 :8011, 쿠팡 끔)
bash var/stage1_close_check.sh main     # 순위·화면 스냅샷 비교
```
브라우저로: app.trendguide.kr 홈 · 대화 한 번 · /admin 로그인 · /seller 테스트 셀러센터 · 스마트스토어 미리보기(커머스API IP 확인).
맥미니를 재시동하고 손대지 않은 채 사이트가 다시 열리는지도 본다.

## 4. 다음 날 옮길 것 (사이트를 여는 데는 필요 없음, 그때까지 맥북에서 돌게 둠)
| 작업 | 폴더 | 고칠 것 |
|---|---|---|
| kr.trendguide.daily · weekly | ~/food-trend-automation | `/usr/local/bin/uv` → `/opt/homebrew/bin/uv` · `uv sync` · 맥북의 새 결과 다시 rsync |
| com.foodrecommend.datalab.collector | ~/food_recommend | `/usr/local/opt/python@3.14` 고정 경로, 필요한 패키지 설치 |
| com.shopmonitor.daily | ~/food_recommend/shop_monitor · ~/food_recommend_dashboard | 네이버(브랜드커넥트) 다시 로그인, GitHub 올리기 권한 |
| 블로그 임시저장 | ~/naver_blog_mcp · ~/.naver_blog_mcp | `uv sync` · 브라우저 설치 · 다시 로그인 |
| integrated_system 작업 3개 | ~/integrated_system | 사이트가 읽는 곳을 찾지 못함 — 계속 쓸지 먼저 정하기 |

`kr.trendguide.forecast-ledger` 는 `com.commerce_ai.forecast_ledger` 와 같은 스크립트를 돌리는 옛 등록이라 옮기지 않는다.

## 5. 되돌리기 (문제가 있으면)
맥미니: `./ops/launchd/pause_here.sh` → 맥북: `./ops/launchd/pause_here.sh --resume` 뒤 `cloudflared tunnel run commerce-ai`(창을 닫지 않음).
맥미니에서 새로 쌓인 자료는 맥북에 없다 — 오래 걸렸다면 맥미니 백업을 맥북으로 되돌려 옮긴다.

## 기준 (오픈 판단 초안)
- 부하 시험 동시 20 에서 p95 < 1,000ms · 오류 0 (2026-11-26 리눅스 2코어 기준: 동시 20 p95 최대 102ms · 동시 100 p95 최대 436ms · 오류 0)
- 점검 스크립트 ✘ 0, 매일 백업 26시간 안(PostgreSQL 포함)
