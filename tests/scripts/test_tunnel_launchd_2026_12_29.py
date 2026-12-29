"""Cloudflare 터널 자동 실행 (2026-12-29, 맥미니 이전) — 로그인하면 켜지고, 열쇠는 저장소에 없다."""
import plistlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_plist_keeps_the_tunnel_running_from_the_home_config():
    d = plistlib.loads((ROOT / "ops/launchd/com.commerce_ai.tunnel.plist").read_bytes())
    assert d["Label"] == "com.commerce_ai.tunnel"
    assert d["RunAtLoad"] is True and d["KeepAlive"] is True
    assert d["ProgramArguments"][-2:] == ["tunnel", "run"]
    assert "__HOME__/.cloudflared/config.yml" in d["ProgramArguments"]
    assert "--token" not in d["ProgramArguments"]


def test_installer_refuses_a_second_tunnel_on_the_same_mac():
    p = ROOT / "ops/launchd/install_tunnel.sh"
    text = p.read_text(encoding="utf-8")
    assert p.stat().st_mode & 0o111
    assert "--remove" in text and "ingress validate" in text
    assert text.index("pgrep -x cloudflared") < text.index("launchctl bootstrap")
