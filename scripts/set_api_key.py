"""API 인증키를 .env 에 넣기 (2026-12-18) — 화면·대화·기록에 키를 남기지 않고 터미널에서만 입력한다.

    uv run python scripts/set_api_key.py                  # 무엇을 넣을지 목록에서 고른다
    uv run python scripts/set_api_key.py FOODQR_API_KEY   # 이 이름으로 바로
    uv run python scripts/set_api_key.py 식품안전나라        # 짧은 이름도 된다 (푸드QR · 영양 · 식품안전나라)

맥에서는 입력창(가려진 칸)이 뜬다. 창을 띄울 수 없으면(원격 터미널 등) 터미널에서 받는다. --터미널 을 붙이면 늘 터미널.

입력하는 글자는 화면에 보이지 않는다(getpass). 같은 이름이 있으면 그 줄만 바꾸고, 나머지 줄은 그대로 둔다.
공공데이터포털 키는 계정에 하나라 활용신청한 API 모두에 같은 키를 쓴다 — 새 API 를 신청해도 보통 다시 넣을 필요가 없다.
"""

from __future__ import annotations

import getpass
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env"
SHORT = {
    "식품안전나라": "FOODSAFETY_API_KEY",
    "푸드QR": "FOODQR_API_KEY",
    "푸드qr": "FOODQR_API_KEY",
    "영양": "MFDS_NUTRITION_API_KEY",
    "공공데이터포털": "MFDS_NUTRITION_API_KEY",
    "식품정보24": "FOOD24_API_KEY",
}
KEYS = {
    "FOODQR_API_KEY": "공공데이터포털 — 식약처 푸드QR 정보 서비스 (비우면 MFDS_NUTRITION_API_KEY 를 쓴다)",
    "MFDS_NUTRITION_API_KEY": "공공데이터포털 — 식약처 식품영양성분DB (일반 인증키 Decoding)",
    "FOODSAFETY_API_KEY": "식품안전나라 — 레시피·품목제조보고(원재료) C002·바코드 C005·축산물 원재료 C006·회수 I0490 (서비스마다 활용신청)",
    "FOOD24_API_KEY": "식품정보24(foodpolis.kr) — 건강기능식품·교육·사업공고 (API 마다 활용신청)",
}


def put(text: str, name: str, value: str) -> str:
    """.env 글에서 name 줄만 바꾸거나 끝에 더한다."""
    line = f"{name}={value}"
    if re.search(rf"^{re.escape(name)}=.*$", text, re.M):
        return re.sub(rf"^{re.escape(name)}=.*$", lambda _m: line, text, count=1, flags=re.M)
    return text + ("" if not text or text.endswith("\n") else "\n") + line + "\n"


def ask_window(name: str, about: str) -> str | None:
    """맥 입력창 (글자 가림). 취소하면 '', 창을 못 띄우면 None."""
    import subprocess

    if sys.platform != "darwin":
        return None
    script = (
        "on run argv\n"
        "set r to display dialog (item 1 of argv) default answer \"\" with hidden answer "
        "with title \"API 인증키 넣기\" buttons {\"취소\", \"저장\"} default button \"저장\" cancel button \"취소\"\n"
        "return text returned of r\nend run"
    )
    prompt = f"{name}\n{about}\n\n인증키를 붙여 넣고 [저장]을 눌러 주세요."
    try:
        got = subprocess.run(["osascript", "-e", script, prompt], capture_output=True, text=True, timeout=600)
    except OSError, subprocess.TimeoutExpired:
        return None
    if got.returncode != 0:
        return "" if "-128" in got.stderr else None  # -128: 사용자가 취소
    return got.stdout.strip()


def main(argv: list[str]) -> int:
    term = "--터미널" in argv or "--terminal" in argv
    argv = [a for a in argv if a not in ("--터미널", "--terminal")]
    name = argv[0] if argv else ""
    name = SHORT.get(name, name)
    if not name:
        names = list(KEYS)
        for n, k in enumerate(names, 1):
            print(f"{n}. {k} — {KEYS[k]}")
        got = input("번호 또는 이름: ").strip()
        name = names[int(got) - 1] if got.isdigit() and 0 < int(got) <= len(names) else got
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        print("이름은 영문 대문자·숫자·밑줄만 써 주세요 (예: FOODQR_API_KEY).")
        return 1
    value = None if term else ask_window(name, KEYS.get(name, ""))
    if value == "":
        print("취소했어요. 바꾸지 않았어요.")
        return 1
    if value is None:
        value = getpass.getpass(f"{name} 값을 붙여 넣고 Enter (화면에 보이지 않아요): ")
    value = value.strip()
    if not value or "\n" in value or " " in value:
        print("값이 비었거나 공백이 들어 있어요. 바꾸지 않았어요.")
        return 1
    old = ENV.read_text(encoding="utf-8") if ENV.exists() else ""
    ENV.write_text(put(old, name, value), encoding="utf-8")
    try:
        ENV.chmod(0o600)  # 나만 읽게
    except OSError:
        pass
    print(f"{name} 를 .env 에 저장했어요 (끝 4자리 …{value[-4:]}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
