#!/usr/bin/env bash
# 데이터 백업 (맥미니 운영 전환 준비, 2026-11-26) — data/·var/ 의 SQLite DB 를 쓰는 중에도 안전하게(.backup) 복사.
#   bash scripts/backup_data.sh                  → ~/commerce_ai_backups/날짜_시각/ (14일 지난 백업은 지움)
#   BACKUP_DIR=/Volumes/외장/backup bash scripts/backup_data.sh
# 함께 복사: 문의·노출 중지 JSON(var/cs), 미니숍 이미지(var/shop_images), 트렌드 글(var/trends/posts), 인스타그램 작업실(var/instagram).
# 2026-12-29: 상품·레시피가 든 PostgreSQL DB(기본 dashboard_db)도 postgres/dashboard_db.dump 로 함께 — 그전에는 빠져 있었다.
#   되살리기: pg_restore --no-owner -d dashboard_db 백업폴더/postgres/dashboard_db.dump (docs/ops/mac_mini_migration.md)
#   이 덤프가 실패해도 나머지는 백업하고, 끝에 ✘ 로 알리며 종료 코드 1.
# .env 와 암호화 키(data/admin/corpmall.key·var/measure/measure.key)는 복사하지 않는다 — 비밀번호 관리자 등 따로 보관
# (키가 없으면 백업의 암호화 칸을 못 읽으니, 키는 꼭 따로 1부 보관). 백업 폴더에는 개인정보가 들어 있으니(암호화 칸 포함) 외부 공유 금지.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="${BACKUP_DIR:-$HOME/commerce_ai_backups}"
DEST="$ROOT/$(date +%Y-%m-%d_%H%M)"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
mkdir -p "$DEST"
n=0
while IFS= read -r db; do
  out="$DEST/$db"; mkdir -p "$(dirname "$out")"
  if command -v sqlite3 >/dev/null 2>&1; then sqlite3 "$db" ".backup '$out'"; else cp "$db" "$out"; fi
  n=$((n + 1))
done < <(find data var -name '*.sqlite3' -type f 2>/dev/null | grep -v '/_to_delete/' || true)
for d in var/cs var/shop_images var/trends/posts var/instagram; do
  [ -d "$d" ] && mkdir -p "$DEST/$(dirname "$d")" && cp -R "$d" "$DEST/$(dirname "$d")/"
done
rm -f "$DEST"/var/instagram/*/connect.json  # 인스타그램 열쇠는 연결을 끊으면 바로 지운다고 약속해서 백업에 두지 않는다(되살린 뒤 다시 연결)
rm -rf "$DEST"/var/instagram/*/videos  # 올린 휴대폰 영상은 커서 뺀다(원본은 휴대폰에, 완성한 릴스는 백업에 있다)
# PostgreSQL — 앱과 같은 주소(.env 의 DATABASE_URL·COMMERCE_DB_URL·FRUIT_DB_URL, 없으면 app/core/config.py 기본값). 주소는 출력하지 않는다.
PG_OK=1
pg_url(){
  local k v
  for k in DATABASE_URL COMMERCE_DB_URL FRUIT_DB_URL; do
    v="${!k:-}"
    [ -n "$v" ] || v="$(sed -nE "s/^$k=//p" .env 2>/dev/null | tail -1 | tr -d "\"'\r" || true)"
    [ -n "$v" ] && { echo "$v" | sed -E 's#^postgresql\+[a-z0-9]+://#postgresql://#'; return; }
  done
  echo "postgresql://mom@localhost:5432/dashboard_db"
}
# launchd 의 PATH 에는 Homebrew postgresql@N 이 없을 수 있어 설치 위치도 찾는다. 서버보다 낮은 pg_dump 는 거절되므로 되는 것이 나올 때까지.
pg_dumps(){
  command -v pg_dump 2>/dev/null || true
  ls -1 /opt/homebrew/opt/postgresql*/bin/pg_dump /usr/local/opt/postgresql*/bin/pg_dump \
        /opt/homebrew/opt/libpq/bin/pg_dump /usr/local/opt/libpq/bin/pg_dump \
        /Applications/Postgres.app/Contents/Versions/*/bin/pg_dump 2>/dev/null | sort -rV || true
}
if [ "${BACKUP_PG:-1}" = "1" ]; then
  PG_OK=0; mkdir -p "$DEST/postgres"; PG_URL="$(pg_url)"
  while IFS= read -r dump; do
    [ -n "$dump" ] || continue
    if "$dump" -w -Fc --no-owner -f "$DEST/postgres/dashboard_db.dump" "$PG_URL" 2>"$DEST/postgres/error.txt"; then PG_OK=1; break; fi
  done < <(pg_dumps)
  if [ "$PG_OK" = 1 ]; then rm -f "$DEST/postgres/error.txt"; else rm -f "$DEST/postgres/dashboard_db.dump"; fi
fi
chmod -R go-rwx "$DEST"
find "$ROOT" -maxdepth 1 -type d -name '20*' -mtime +"$KEEP_DAYS" -exec rm -rf {} + 2>/dev/null || true
echo "백업했어요: DB ${n}개 → $DEST ($(du -sh "$DEST" | cut -f1))"
if [ "$PG_OK" != 1 ]; then
  echo "✘ PostgreSQL(dashboard_db) 백업 실패 — 이유: $DEST/postgres/error.txt (비어 있거나 없으면 pg_dump 를 못 찾음)"
  exit 1
fi
[ "${BACKUP_PG:-1}" = "1" ] && echo "PostgreSQL 도 백업했어요 ($(du -h "$DEST/postgres/dashboard_db.dump" | cut -f1))" || true
