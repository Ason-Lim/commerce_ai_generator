"""포장지 표기 정보 미리 받기 (공공데이터포털 15033307 '한국식품안전관리인증원_HACCP 제품이미지 및 포장지표기정보') — 2026-12-30.

    uv run python scripts/fetch_haccp_label.py

제품명·제조원·원재료·알레르기 표시를 → var/nutrition/haccp_label.csv (품목제조보고번호 한 줄). 쿠팡 상품 정보는 담지 않는다.
2026-12-30: 14,576줄, 100줄씩 146번(3분쯤). 한 번에 1000줄은 빈 답이 온다. 가끔 답이 14초까지 늦다.
키: 공공데이터포털 키는 계정에 하나 (haccp.KEY_ENVS). 읽는 코드: app/services/commerce/pack_label.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from fetch_food_nutrition import env_values  # noqa: E402

from app.services.commerce.haccp import KEY_ENVS  # noqa: E402

URL = "https://apis.data.go.kr/B553748/CertImgListServiceV3/getCertImgListServiceV3"
OUT = ROOT / "var/nutrition/haccp_label.csv"
ROWS = 100
FIELDS = {
    "report": "prdlstReportNo",
    "name": "prdlstNm",
    "maker": "manufacture",
    "seller": "seller",
    "kind": "prdkind",
    "allergy": "allergy",
    "raw": "rawmtrl",
    "barcode": "barcode",
}


def rows_of(items: list) -> list[dict]:
    """답의 items → 표에 넣을 줄. 항목이 {'item': {...}}로 싸여 오기도 한다."""
    out = []
    for it in items:
        it = it.get("item") if isinstance(it.get("item"), dict) else it
        row = {k: re.sub(r"\s+", " ", str(it.get(v) or "")).strip() for k, v in FIELDS.items()}
        if row["report"] and row["name"]:
            out.append(row)
    return out


def call(key: str, page: int) -> tuple[int, list[dict]]:
    q = urllib.parse.urlencode({"ServiceKey": key, "returnType": "json", "pageNo": page, "numOfRows": ROWS})
    for wait in (3, 10, None):
        try:
            with urllib.request.urlopen(f"{URL}?{q}", timeout=30) as r:
                body = json.loads(r.read()).get("body") or {}
            rows = rows_of(body.get("items") or [])
            if not rows:
                raise ValueError(f"{page}쪽이 비어 있어요")
            return int(body.get("totalCount") or 0), rows
        except (OSError, ValueError) as e:
            if wait is None:
                raise ValueError(str(e).replace(key, "***")) from None  # 주소에 키가 들어 있다
            time.sleep(wait)
    return 0, []


def main() -> int:
    env = env_values()
    key = urllib.parse.unquote(next((env[k].strip() for k in KEY_ENVS if (env.get(k) or "").strip()), ""))
    if not key:
        print("공공데이터포털 키가 없어요.")
        return 1
    try:
        total, rows = call(key, 1)
        for page in range(2, (total + ROWS - 1) // ROWS + 1):
            time.sleep(0.2)
            rows += call(key, page)[1]
    except ValueError as e:
        print(f"받지 못했어요 ({e}) — 전에 받은 자료는 그대로 두었어요.")
        return 1
    if len(rows) < total * 0.95:
        print(f"{total}개 중 {len(rows)}개만 와서 저장하지 않았어요.")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(FIELDS))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["report"]))
    tmp.replace(OUT)
    print(f"{len(rows)}/{total}개를 {OUT.relative_to(ROOT)} 에 두었어요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
