"""매일 백업에 PostgreSQL(dashboard_db)도 들어가는지 (2026-12-29, 맥미니 이전 준비) — 가짜 pg_dump 로 확인."""
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "backup_data.sh"

GOOD = '#!/bin/bash\nwhile [ $# -gt 1 ]; do [ "$1" = -f ] && out="$2"; shift; done\necho "$1" > "$out"\n'
BAD = '#!/bin/bash\necho "server version mismatch" >&2\nexit 1\n'


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True)
    (root / "data").mkdir()
    shutil.copy(SCRIPT, root / "scripts")
    sqlite3.connect(root / "data" / "a.sqlite3").close()
    (tmp_path / "bin").mkdir()
    return root


def run(root, dump, env_file=""):
    (root / ".env").write_text(env_file, encoding="utf-8")
    fake = root.parent / "bin" / "pg_dump"
    fake.write_text(dump, encoding="utf-8")
    fake.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.endswith("_URL")}
    env |= {"PATH": f"{fake.parent}:{env['PATH']}", "BACKUP_DIR": str(root.parent / "out"), "BACKUP_PG": "1"}
    r = subprocess.run(["bash", "scripts/backup_data.sh"], cwd=root, env=env, capture_output=True, text=True)
    return r, next((root.parent / "out").glob("20*"))


def test_postgres_is_in_the_backup_with_the_app_default_address(repo):
    r, out = run(repo, GOOD)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (out / "postgres/dashboard_db.dump").read_text().strip() == "postgresql://mom@localhost:5432/dashboard_db"
    assert (out / "data/a.sqlite3").exists()


def test_address_in_env_file_is_used_but_never_printed(repo):
    r, out = run(repo, GOOD, 'COMMERCE_DB_URL="postgresql+psycopg2://u:secret@db:5432/shop"\n')
    assert (out / "postgres/dashboard_db.dump").read_text().strip() == "postgresql://u:secret@db:5432/shop"
    assert "secret" not in r.stdout + r.stderr


def test_failed_dump_is_reported_but_the_rest_is_kept(repo):
    # 이 컴퓨터에 진짜 pg_dump 가 다른 곳에 설치돼 있으면 그것으로 다시 시도하므로, 닿지 않는 주소를 쓴다
    r, out = run(repo, BAD, "DATABASE_URL=postgresql://nobody@127.0.0.1:1/none\n")
    assert r.returncode == 1
    assert "PostgreSQL(dashboard_db) 백업 실패" in r.stdout
    assert not (out / "postgres/dashboard_db.dump").exists()
    assert (out / "data/a.sqlite3").exists()
