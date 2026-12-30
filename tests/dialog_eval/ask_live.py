"""켜진 서버에 대화 묶음을 시험 모드로 묻고 답을 그대로 적는다 (2026-12-30 대화 수준 점검).

    uv run python tests/dialog_eval/ask_live.py http://127.0.0.1:8001 묶음.yaml 나올파일.json [N01 N02 ...]

cai_test=1 쿠키를 붙여 손님 통계에 섞이지 않는다. 답에 쿠팡 상품명이 들어 있으므로 채점한 뒤 지운다(24시간 안).
묶음 파일은 저장소에 넣지 않는다(고치는 쪽이 미리 보지 않게). 채점은 하지 않는다. 한 차례가 끝날 때마다 파일에 적으므로 멈춰도 앞의 것은 남는다.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

DROP = {"trace", "image", "image_url", "img", "thumb", "url", "link", "links", "href", "go", "key", "photo", "photos"}
WAIT = 5.0


def slim(v):
    if isinstance(v, dict):
        return {k: slim(x) for k, x in v.items() if k not in DROP and x not in (None, "", [], {})}
    if isinstance(v, list):
        return [slim(x) for x in v[:12]]
    return v[:3000] if isinstance(v, str) else v


def ask(base: str, sid: str | None, say: str) -> dict:
    body = json.dumps({"session_id": sid, "message": say}).encode()
    head = {"Content-Type": "application/json", "Cookie": "cai_test=1"}
    with urllib.request.urlopen(urllib.request.Request(f"{base}/api/chat", body, head), timeout=120) as r:
        return json.loads(r.read())


def main() -> None:
    base, src, out, only = sys.argv[1].rstrip("/"), Path(sys.argv[2]), Path(sys.argv[3]), set(sys.argv[4:])
    cases = yaml.safe_load(src.read_text(encoding="utf-8"))["scenarios"]
    rows = []
    for c in cases:
        if only and c["id"] not in only:
            continue
        sid = None
        for i, t in enumerate(c["turns"], 1):
            row = {"id": f"{c['id']}-{i}", "say": t["say"]}
            at = time.monotonic()
            try:
                r = ask(base, sid, t["say"])
                sid = r["session_id"]
                row |= {"stage": r.get("stage"), "blocks": slim(r.get("blocks") or [])}
            except (OSError, ValueError, KeyError) as e:
                row["error"] = f"{type(e).__name__}: {e}"
            row["sec"] = round(time.monotonic() - at, 2)
            rows.append(row)
            out.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            print(row["id"], row["sec"], row.get("stage"), row.get("error", ""), flush=True)
            time.sleep(WAIT)


if __name__ == "__main__":
    main()
