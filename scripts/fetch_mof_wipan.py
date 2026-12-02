"""해수부 위판장별위탁판매현황 (data.go.kr 15102792) 월 파일 → 품목·상태·일자별 합계 (2026-12-02).

  uv run python scripts/fetch_mof_wipan.py                 # 아직 없는 달만 (기본 2023-01 부터)
  uv run python scripts/fetch_mof_wipan.py --since 2022-01
  uv run python scripts/fetch_mof_wipan.py --list          # 올라온 달 목록만

- 원본 월 파일(약 100MB, cp949 CSV)은 임시 파일로 받아 합계만 남기고 지운다 → data/fish/wipan/<파일날짜>.csv (1MB 안팎)
- 받는 길은 data.go.kr '다운로드' 버튼과 같다 (selectFileDataDownload → check-limit → fileDownload). 인증키 불필요.
  사이트가 사람 확인(자동입력 방지)을 요구하면 **멈춘다** — 우회하지 않는다. 다음 날 다시 돌리면 이어서 받는다.
- 달 목록은 자동변환 API 문서(infuser.odcloud.kr/oas/docs?namespace=15102792/v1)의 파일 이름에서 읽는다.
"""
from __future__ import annotations

import argparse
import csv
import http.cookiejar
import io
import json
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.trends.forecast import fish_price as F  # noqa: E402

PK = "15102792"
SITE = "https://www.data.go.kr"
UA = {"User-Agent": "Mozilla/5.0 (commerce_ai price research)"}
_jar = http.cookiejar.CookieJar()
_op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


class NeedHuman(Exception):
    pass


def _req(url: str, data: dict | None = None, timeout: int = 60):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    return _op.open(urllib.request.Request(url, data=body, headers=UA), timeout=timeout)


def months() -> list[tuple[str, str]]:
    """[(파일날짜 YYYYMMDD, uddi)] 오래된 순."""
    doc = json.loads(_req(f"https://infuser.odcloud.kr/oas/docs?namespace={PK}/v1").read())
    out = []
    for path, v in doc.get("paths", {}).items():
        summ = (v.get("get") or {}).get("summary", "")
        m = re.search(r"_(\d{8})$", summ)
        if m and "uddi:" in path:
            out.append((m.group(1), path.split("/")[-1]))
    return sorted(out)


def download(uddi: str, dest: Path) -> None:
    info = json.loads(_req(f"{SITE}/tcs/dss/selectFileDataDownload.do",
                           {"publicDataDetailPk": uddi, "publicDataPk": PK, "atchFileId": "", "fileDetailSn": "1",
                            "publicDataTyCode": "PR0051"}).read())
    if not info.get("status"):
        raise RuntimeError(f"파일 정보를 못 받았어요: {info.get('error')}")
    fid, sn = info["atchFileId"], info["fileDetailSn"]
    lim = json.loads(_req(f"{SITE}/cmm/cmm/check-limit.json", {"atchFileId": fid, "fileDetailSn": sn}).read())
    if lim.get("needCaptcha"):
        raise NeedHuman()
    q = urllib.parse.urlencode({"atchFileId": fid, "fileDetailSn": sn, "dataNm": "wipan"})
    with _req(f"{SITE}/cmm/cmm/fileDownload.do?{q}", timeout=600) as r, open(dest, "wb") as fh:
        while chunk := r.read(1 << 20):
            fh.write(chunk)


def build(stamp: str, uddi: str) -> int:
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.csv"
        download(uddi, raw)
        head = raw.read_bytes()[:64]
        enc = "utf-8-sig" if head.startswith(b"\xef\xbb\xbf") else "cp949"
        with open(raw, encoding=enc, errors="replace", newline="") as fh:
            agg = F.aggregate_wipan(csv.DictReader(fh))
    if not agg:
        raise RuntimeError("합계가 비었어요 (열 이름이 바뀌었는지 확인)")
    F.WIPAN_DIR.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=F.WIPAN_COLS)
    w.writeheader()
    w.writerows(agg)
    (F.WIPAN_DIR / f"{stamp}.csv").write_text(buf.getvalue(), encoding="utf-8")
    return len(agg)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2023-01", help="YYYY-MM (파일날짜 기준)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--max", type=int, default=0, help="이번에 받을 달 수 제한 (0 = 전부)")
    a = ap.parse_args()
    ms = months()
    if a.list:
        for s, u in ms:
            have = (F.WIPAN_DIR / f"{s}.csv").exists()
            print(s, "있음" if have else "-", u)
        return 0
    since = a.since.replace("-", "")
    todo = [(s, u) for s, u in ms if s[:6] >= since and not (F.WIPAN_DIR / f"{s}.csv").exists()]
    if a.max:
        todo = todo[: a.max]
    print(f"받을 달 {len(todo)}개 (올라온 달 {len(ms)}개)")
    for s, u in todo:
        t0 = time.time()
        try:
            n = build(s, u)
        except NeedHuman:
            print(f"  {s}: data.go.kr 가 사람 확인을 요구해요 — 여기서 멈춰요. 내일 다시 돌리면 이어서 받아요.")
            return 2
        except Exception as e:  # noqa: BLE001 — 한 달 실패로 전체를 멈추지 않는다
            print(f"  {s}: 실패 — {e}")
            continue
        print(f"  {s}: {n}줄 ({time.time() - t0:.0f}초)")
        time.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
