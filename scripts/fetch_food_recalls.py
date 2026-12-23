"""식약처 회수·판매중지 목록 받기 (식품안전나라 I0490) — 2026-12-23.

    uv run python scripts/fetch_food_recalls.py                    # API 로 전부 (400건 안팎, 조회 1번)
    uv run python scripts/fetch_food_recalls.py --csv I0490.csv.gz   # 누리집에서 내려받은 파일로

→ var/nutrition/recalls.csv. 추천은 이 파일만 읽는다 (app/services/commerce/recalls.py).
매일 한 번 새로 받는다 (ops/launchd/install_food_recalls.sh). 받지 못하면 앞서 받은 파일을 그대로 둔다.
키는 .env 의 FOODSAFETY_API_KEY (화면에 쓰지 않음). 업체 주소·전화번호는 담지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from app.services.commerce.recalls import flat, flat_maker, flat_name  # noqa: E402
from fetch_food_nutrition import env_values  # noqa: E402

OUT = ROOT / "var/nutrition/recalls.csv"
BASE = "http://openapi.foodsafetykorea.go.kr/api"
PAGE = 1000
COLS = ("name", "maker", "reason", "grade", "kind", "barcode", "report", "expiry", "date", "until", "need_maker")
# 여러 회사가 함께 쓰는 음식 이름의 끝말 — 이 말로 끝나면 브랜드로 보지 않는다
_FOOD_END = re.compile(
    r"(?:분말|가루|환|즙|진액|엑기스|추출물|찌개|국|탕|밥|수육|묵은지|튀김|구이|볶음|무침|조림|젓|김|떡|캔디|얼음|고사리|오징어|돼지|맛|한|골드|믹스|\d+(?:mg|g|ml)?)$",
    re.I,
)


def words(name: str) -> list[str]:
    return [w for w in re.split(r"[^0-9A-Za-z가-힣]+", re.sub(r"\([^)]*\)", " ", name or "")) if len(w) >= 2]


def dates(text: str) -> list[date]:
    out = []
    for y, m, d in re.findall(
        r"(?<!\d)(20\d\d|'\d\d)\s*[.\-/년]?\s*(\d{1,2})\s*[.\-/월]?\s*(\d{1,2})(?!\d)", text or ""
    ):
        try:
            out.append(date(int(y.replace("'", "20")), int(m), int(d)))
        except ValueError:
            continue
    return out


def until(expiry: str, registered: date) -> date:
    """이 날까지 뺀다 — 적힌 소비기한 중 가장 늦은 날, '제조일로부터 n개월'이면 등록일 + n개월, 모르면 1년."""
    if got := [d for d in dates(expiry) if d.year < 2045]:
        return max(got)
    if m := re.search(r"(\d+)\s*(개월|년)(?!도)", expiry or ""):
        months = int(m[1]) * (12 if m[2] == "년" else 1)
        if 0 < months <= 120:
            return registered + timedelta(days=31 * months)
    return registered + timedelta(days=365)


def common_words() -> tuple[dict[str, set[str]], str]:
    """(제품명에 쓰인 말 → 그 말을 쓴 회사들, 원재료 이름 모음) — 미리 받아 둔 영양·원재료 자료에서."""
    owners: dict[str, set[str]] = defaultdict(set)
    raw: set[str] = set()
    for f in ("snacks.csv", "ingredients.csv"):
        path = OUT.with_name(f)
        if not path.exists():
            continue
        with path.open(encoding="utf-8", newline="") as fp:
            for r in csv.DictReader(fp):
                for w in words(r["name"]):
                    owners[w].add(flat_maker(r["maker"]))
                raw.update(w for w in re.split(r"[^가-힣A-Za-z]+", r.get("raw") or "") if len(w) >= 2)
    return owners, " ".join(raw)


def need_maker(name: str, maker: str, common: tuple[dict[str, set[str]], str]) -> bool:
    """이름만으로는 어느 회사 제품인지 알 수 없나 ('강황가루') — 그러면 회사 이름까지 맞아야 뺀다."""
    owners, raw = common
    ws = words(name)
    if not owners:  # 견줄 자료가 없으면 조심스럽게
        return True
    if len(ws) == 1:
        return len(flat_name(name)) < 10
    own = flat_maker(maker)
    rare = [w for w in ws if len(owners.get(w, set()) - {own}) <= 1 and w not in raw and not _FOOD_END.search(w)]
    return len(flat_name(name)) < 7 or not rare


def short(expiry: str) -> str:
    """손님에게 보여 줄 기한 — '(소비기한)' 머리말과 '-'는 빼고, 길면 쉼표에서 끊는다."""
    text = re.sub(r"^\(?소비기한\)?\s*", "", expiry).strip(" -")
    if not re.search(r"\d", text):
        return ""
    return text if len(text) <= 60 else text[:60].rpartition(",")[0].rstrip() + " 등"


def row(it: dict, common) -> dict | None:
    g = {k: " ".join(str(v or "").replace("데이터없음", "").split()) for k, v in it.items()}
    name, made = g.get("PRDTNM", ""), g.get("CRET_DTM", "")[:10]
    if not flat(name) or g.get("PRDLST_TYPE") == "기구용기포장":
        return None
    try:
        registered = date.fromisoformat(made if "-" in made else f"{made[:4]}-{made[4:6]}-{made[6:8]}")
    except ValueError:
        return None
    return {
        "name": name,
        "maker": g.get("BSSHNM", ""),
        "reason": g.get("RTRVLPRVNS", "")[:80],
        "grade": g.get("RTRVL_GRDCD_NM", ""),
        "kind": g.get("PRDLST_CD_NM", ""),
        "barcode": g.get("BRCDNO", ""),
        "report": g.get("PRDLST_REPORT_NO", ""),
        "expiry": short(g.get("DISTBTMLMT", "")),
        "date": registered.isoformat(),
        "until": until(g.get("DISTBTMLMT", ""), registered).isoformat(),
        "need_maker": "1" if need_maker(name, g.get("BSSHNM", ""), common) else "0",
    }


def from_api(key: str) -> list[dict]:
    out: list[dict] = []
    while True:
        start = len(out) + 1
        with urllib.request.urlopen(f"{BASE}/{key}/I0490/json/{start}/{start + PAGE - 1}", timeout=60) as r:
            data = json.loads(r.read()).get("I0490") or {}
        code = (data.get("RESULT") or {}).get("CODE")
        if code != "INFO-000":
            raise ValueError(f"{code} {(data.get('RESULT') or {}).get('MSG')}")
        rows = data.get("row") or []
        out += rows
        if not rows or len(out) >= int(data.get("total_count") or 0):
            return out


def from_csv(path: Path) -> list[dict]:
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path)
    a = ap.parse_args(argv)
    try:
        if a.csv:
            items = from_csv(a.csv)
        else:
            key = (env_values().get("FOODSAFETY_API_KEY") or "").strip()
            if not key:
                print(".env 의 FOODSAFETY_API_KEY= 뒤가 비어 있어요.")
                return 1
            items = from_api(key)
    except (OSError, ValueError) as e:
        print(
            f"받지 못했어요 ({type(e).__name__}: {e if isinstance(e, ValueError) else ''}) — 앞서 받은 목록을 그대로 써요."
        )
        return 1
    common = common_words()
    rows = [r for r in (row(it, common) for it in items) if r]
    if not rows:  # 빈 목록으로 덮으면 회수 상품이 다시 나온다
        print("쓸 수 있는 줄이 없어요 — 앞서 받은 목록을 그대로 써요.")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["date"], reverse=True))
    tmp.replace(OUT)
    live = [r for r in rows if r["until"] >= date.today().isoformat()]
    print(
        f"회수·판매중지 {len(rows)}건 (지금 대상 {len(live)}건, 그중 회사 이름까지 봐야 하는 것 "
        f"{sum(r['need_maker'] == '1' for r in live)}건) → {OUT.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
