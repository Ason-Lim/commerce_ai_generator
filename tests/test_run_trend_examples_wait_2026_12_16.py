"""2026-12-16: 홈 예시 만들기 — 인터넷을 기다리고, 어제 순위가 아직 없으면 다시 받아 본 뒤 만든다 (실제 셸 실행, 가짜 명령)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(tmp_path, hhmm: str, offline: int, rank_after: int) -> str:
    (tmp_path / "scripts").mkdir()
    text = (ROOT / "scripts/run_trend_examples.sh").read_text(encoding="utf-8")
    assert "PY=/usr/bin/python3\n" in text
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "scripts/run.sh").write_text(text.replace("PY=/usr/bin/python3\n", f"PY={bin_}/py\n"), encoding="utf-8")
    home = tmp_path / "home"
    (home / "food_recommend/trend_pipeline").mkdir(parents=True)
    (home / "food_recommend/daily_food_rank").mkdir()
    (home / "food_recommend/trend_pipeline/backfill_datalab_rank.py").write_text("")
    real_date = shutil.which("date")
    scripts = {
        "py": f'''case "$1" in
  -c) n=$(cat {tmp_path}/on 2>/dev/null || echo 0); echo $((n+1)) > {tmp_path}/on; [ "$n" -ge {offline} ];;
  *backfill*) n=$(cat {tmp_path}/bf 2>/dev/null || echo 0); echo $((n+1)) > {tmp_path}/bf; [ "$n" -ge {rank_after} ];;
  *) echo "RUN $1";;
esac''',
        "uv": 'echo "RUN uv"',
        "date": f'case "$1" in +%H) echo {hhmm[:2]};; +%H%M) echo {hhmm};; *) exec {real_date} "$@";; esac',
    }
    for name, body in scripts.items():
        f = bin_ / name
        f.write_text(f"#!/bin/bash\n{body}\n")
        f.chmod(0o755)
    env = {
        **os.environ,
        "HOME": str(home),
        "PATH": f"{bin_}:{os.environ['PATH']}",
        "ONLINE_RETRY_SEC": "0",
        "RANK_RETRY_SEC": "0",
    }
    env.pop("NAVER_DAILY_RANK_DIR", None)
    subprocess.run(["bash", str(tmp_path / "scripts/run.sh")], env=env, check=True, timeout=30)
    return next((tmp_path / "var/logs").glob("*.log")).read_text(encoding="utf-8")


def test_waits_for_internet_then_for_yesterday_rank(tmp_path):
    log = _run(tmp_path, "1005", offline=2, rank_after=2)
    assert log.count("인터넷 연결을 기다림") == 2 and log.count("20분 뒤 다시") == 2
    assert "있는 자료로 계속" not in log and "RUN scripts/update_trend_examples.py" in log and "RUN uv" in log


def test_rank_still_missing_at_1130_uses_what_we_have(tmp_path):
    log = _run(tmp_path, "1130", offline=0, rank_after=99)
    assert (
        log.count("하루 순위 받기\n") == 1
        and "있는 자료로 계속" in log
        and "RUN scripts/update_trend_examples.py" in log
    )


def test_gives_up_at_night_without_internet(tmp_path):
    log = _run(tmp_path, "2200", offline=99, rank_after=0)
    assert "만들지 못함" in log and "RUN" not in log
