"""푸드QR 표시 정보 미리 받기 (공공데이터포털 '식품의약품안전처_푸드QR 정보 서비스' FoodQrInfoService02) — 2026-12-18.

    uv run python scripts/fetch_foodqr.py

받는 것 (모두 제조사가 포장에 표시하려고 등록한 정보):
    getFoodQrProdMnfInfo02   바코드 → 품목제조보고번호·제품명·제조사   (우리 영양·원재료 자료와 **번호로** 잇는 열쇠)
    getFoodQrAllrgyInfo02    알레르기 유발물질 '함유' 표시
    getFoodQrIndctAttnInfo02 주의사항 — '같은 제조시설' 문구만 골라 둔다 (함유가 아니다)
    getFoodQrProdRawmtrl02   원재료 표시 (HTML 을 글로)
→ var/nutrition/foodqr.csv (바코드 한 줄). 쿠팡 상품 정보는 담지 않는다.
키: .env 의 FOODQR_API_KEY, 없으면 MFDS_NUTRITION_API_KEY (공공데이터포털 키는 계정에 하나). 넣기: scripts/set_api_key.py
"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from fetch_food_nutrition import env_values  # noqa: E402

BASE = "https://apis.data.go.kr/1471000/FoodQrInfoService02"
OUT = ROOT / "var/nutrition/foodqr.csv"
ROWS = 100
COLS = ["barcode", "report", "name", "maker", "allergens", "facility", "raw", "updated"]
_FACILITY = re.compile(r"같은\s*(?:제조\s*)?시설|동일\s*(?:제조\s*)?시설|같은\s*공장|혼입")


def call(key: str, op: str, page: int) -> tuple[int, list[dict]]:
    q = urllib.parse.urlencode({"serviceKey": key, "pageNo": page, "numOfRows": ROWS, "type": "json"})
    for wait in (3, 10, None):
        try:
            with urllib.request.urlopen(f"{BASE}/{op}?{q}", timeout=60) as r:
                data = json.loads(r.read())
            head = data.get("header") or {}
            if head.get("resultCode") not in ("00", None):
                raise ValueError(f"{head.get('resultCode')} {head.get('resultMsg')}")
            body = data.get("body") or {}
            items = body.get("items") or []
            items = items.get("item", []) if isinstance(items, dict) else items
            return int(body.get("totalCount") or 0), [items] if isinstance(items, dict) else items
        except OSError, ValueError:
            if wait is None:
                raise
            time.sleep(wait)
    return 0, []


def every(key: str, op: str) -> list[dict]:
    total, items = call(key, op, 1)
    for page in range(2, (total + ROWS - 1) // ROWS + 1):
        items += call(key, op, page)[1]
    print(f"{op}: {len(items)}/{total}건", flush=True)
    return items


def plain(s: str | None) -> str:
    """원재료 HTML → 글 ('<span>멥쌀(<p>국산</p>)</span>' → '멥쌀(국산)')."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip(" ,")


def facility_names(text: str) -> list[str]:
    """'이제품은메밀,땅콩,…을사용한제품과같은제조시설에서…' → ['메밀', '땅콩', …]"""
    m = re.search(r"(?:제품은|에서는)?\s*(.+?)\s*(?:을|를)?\s*(?:사용한|사용하는|취급하는)", text)
    part = m.group(1) if m else text
    part = re.sub(r"^.*?제품은", "", part)
    out, depth, cur = [], 0, ""
    for ch in part + ",":  # 괄호 안 쉼표는 나누지 않는다 ('조개류(전복,홍합포함)')
        depth += 1 if ch in "([" else -1 if ch in ")]" else 0
        if ch in ",·、/" and depth <= 0:
            out.append(cur.strip(" ."))
            cur = ""
        else:
            cur += ch
    return [w for w in out if 0 < len(w) <= 20]


def main() -> int:
    env = env_values()
    key = urllib.parse.unquote((env.get("FOODQR_API_KEY") or env.get("MFDS_NUTRITION_API_KEY") or "").strip())
    if not key:
        print("키가 없어요. uv run python scripts/set_api_key.py FOODQR_API_KEY 로 넣어 주세요.")
        return 1
    rows: dict[str, dict] = {}

    def at(item: dict) -> dict | None:
        code = (item.get("BRCD_NO") or "").strip().lstrip("0") or None
        if not code:
            return None
        return rows.setdefault(code, {c: "" for c in COLS} | {"barcode": code})

    try:
        for it in every(key, "getFoodQrProdMnfInfo02"):
            if (r := at(it)) is not None:
                r.update(report=(it.get("IMRPT_NO") or "").strip(), name=it.get("PRDCT_NM") or "",
                         maker=it.get("BUES_NM") or "", updated=it.get("LAST_MDFCN_DT") or "")  # fmt: skip
        for it in every(key, "getFoodQrAllrgyInfo02"):
            if (r := at(it)) is not None and (a := (it.get("ALG_CSG_MTR_NM") or "").strip()):
                r["allergens"] = "|".join(dict.fromkeys([x for x in r["allergens"].split("|") if x] + [a]))
                r["name"] = r["name"] or it.get("PRDCT_NM") or ""
        for it in every(key, "getFoodQrIndctAttnInfo02"):
            text = re.sub(r"\s+", "", html.unescape(it.get("ATENT_MTER_CN") or ""))
            if (r := at(it)) is not None and _FACILITY.search(text):
                r["facility"] = "|".join(
                    dict.fromkeys([x for x in r["facility"].split("|") if x] + facility_names(text))
                )
        for it in every(key, "getFoodQrProdRawmtrl02"):
            if (r := at(it)) is not None and (raw := plain(it.get("PRVW_CN"))):
                r["raw"] = raw
    except (OSError, ValueError) as e:
        print(f"받지 못했어요 ({e}) — 활용신청 승인 여부와 키를 확인해 주세요.")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows[c] for c in sorted(rows))
    tmp.replace(OUT)
    linked = sum(1 for r in rows.values() if r["report"])
    print(f"모두 {len(rows)}개 바코드 (품목제조보고번호 있음 {linked}개)를 {OUT.relative_to(ROOT)} 에 두었어요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
