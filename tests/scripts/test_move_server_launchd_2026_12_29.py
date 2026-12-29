"""옛 컴퓨터에서 모두 멈추기·되돌리기, 새 컴퓨터에서 모두 등록 (2026-12-29, 맥미니 이전) — 가짜 launchctl 로 확인."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OURS = ["com.commerce_ai.api", "com.commerce_ai.backup", "kr.commerceai.trendexamples",
        "kr.trendguide.coupang-report", "kr.trendguide.forecast-ledger"]
OTHERS = ["kr.trendguide.daily", "com.shopmonitor.daily"]


@pytest.fixture
def mac(tmp_path):
    agents = tmp_path / "Library/LaunchAgents"
    agents.mkdir(parents=True)
    for name in OURS + OTHERS:
        (agents / f"{name}.plist").write_text(name, encoding="utf-8")
    fake = tmp_path / "bin"
    fake.mkdir()
    for name, body in {"launchctl": f'echo "$@" >> "{tmp_path}/calls"', "lsof": "exit 1", "pgrep": "exit 1", "sleep": "exit 0"}.items():
        (fake / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (fake / name).chmod(0o755)
    env = os.environ | {"HOME": str(tmp_path), "PATH": f"{fake}:{os.environ['PATH']}"}

    def run(*args):
        return subprocess.run(["bash", str(ROOT / "ops/launchd/pause_here.sh"), *args], env=env, capture_output=True, text=True)

    return run, agents, tmp_path


def names(folder):
    return sorted(p.stem for p in folder.glob("*.plist"))


def test_pause_moves_only_our_jobs_and_resume_puts_them_back(mac):
    run, agents, home = mac
    r = run()
    assert r.returncode == 0, r.stderr
    assert names(agents) == sorted(OTHERS)                       # 로그인해도 다시 켜지지 않는다
    assert names(home / "commerce_ai_paused_launchd") == sorted(OURS)
    assert "멈춘 작업 5개" in r.stdout

    r = run("--resume")
    assert r.returncode == 0, r.stderr
    assert names(agents) == sorted(OURS + OTHERS)
    assert (home / "calls").read_text().count("bootstrap") == len(OURS)


def test_pause_twice_is_harmless(mac):
    run, _, home = mac
    run()
    r = run()
    assert r.returncode == 0 and "멈춘 작업 0개" in r.stdout
    assert names(home / "commerce_ai_paused_launchd") == sorted(OURS)


def test_install_all_lists_real_installers_but_not_server_or_tunnel():
    text = (ROOT / "ops/launchd/install_all.sh").read_text(encoding="utf-8")
    loop = text[text.index("for s in"):text.index("; do")]
    listed = re.findall(r"\S+\.sh", loop)
    assert listed and all((ROOT / s).is_file() for s in listed)
    left_out = {"install_all.sh", "install_api.sh", "install_tunnel.sh", "install_dataset_daily.sh"}
    assert {p.name for p in (ROOT / "ops/launchd").glob("install_*.sh")} - left_out == {Path(s).name for s in listed} - {"install_trend_examples_launchd.sh"}
