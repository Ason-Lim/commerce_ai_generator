"""수협 수산경제리포트 → 노량진수산시장 경매가격 표 (2026-12-02).

  uv run python scripts/fetch_suhyup_noryangjin.py          # 새 리포트만 받아 data/fish/noryangjin.csv 다시 만들기
  uv run python scripts/fetch_suhyup_noryangjin.py --pages 20   # 목록을 더 뒤로 (주간 리포트 2024년까지)

목록  https://fei.suhyup.co.kr/bbs/fei/100/artclList.do?page=N  (제목에 '수산경제리포트'인 글만)
원본  data/fish/suhyup/raw/<글번호>.pdf  (한 번 받은 것은 다시 받지 않는다)
표 읽기는 app.services.trends.forecast.fish_price.parse_noryangjin_text — 글 등록일로 기간의 연도를 정한다.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.services.trends.forecast import fish_price as F  # noqa: E402

BASE = "https://fei.suhyup.co.kr"
RAW = F.FISH_DIR / "suhyup" / "raw"
UA = {"User-Agent": "Mozilla/5.0 (commerce_ai price research)"}


def get(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def list_reports(pages: int) -> list[dict]:
    out, seen = [], set()
    for page in range(1, pages + 1):
        t = get(f"{BASE}/bbs/fei/100/artclList.do?page={page}").decode("utf-8", "ignore")
        found = 0
        for m in re.finditer(r'href="/bbs/fei/100/(\d+)/artclView\.do[^"]*"[^>]*>(.*?)</a>', t, re.S):
            aid, text = m.group(1), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2))))
            if aid in seen or "수산경제리포트" not in text:
                continue
            reg = re.search(r"등록일\s*(\d{4})\.(\d{2})\.(\d{2})", text)
            if not reg:
                continue
            seen.add(aid)
            found += 1
            out.append({"id": aid, "title": text.split("No.")[0].strip(), "reg": dt.date(*map(int, reg.groups()))})
        if not found:
            break
        time.sleep(0.5)
    return out


def pdf_path(rep: dict) -> Path | None:
    p = RAW / f"{rep['id']}.pdf"
    if p.exists() and p.stat().st_size > 1000:
        return p
    v = get(f"{BASE}/bbs/fei/100/{rep['id']}/artclView.do").decode("utf-8", "ignore")
    m = re.search(r"/bbs/fei/100/(\d+)/download\.do", v)
    if not m:
        return None
    data = get(f"{BASE}/bbs/fei/100/{m.group(1)}/download.do", timeout=120)
    if not data.startswith(b"%PDF"):
        return None
    RAW.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    time.sleep(0.5)
    return p


def pdf_text(p: Path) -> str:
    try:
        return subprocess.run(["pdftotext", "-layout", "-l", "15", str(p), "-"], capture_output=True, check=True,
                              timeout=60).stdout.decode("utf-8", "ignore")
    except (OSError, subprocess.SubprocessError):
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages[:15])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=6)
    a = ap.parse_args()
    reps = list_reports(a.pages)
    print(f"리포트 {len(reps)}편")
    rows = []
    for rep in reps:
        try:
            p = pdf_path(rep)
        except OSError as e:
            print(f"  {rep['id']} 받기 실패: {e}")
            continue
        got = F.parse_noryangjin_text(pdf_text(p), rep["reg"], rep["id"]) if p else []
        print(f"  {rep['id']} {rep['title'][:40]} → {len(got)}줄")
        rows += got
    if not rows:
        print("표를 하나도 못 읽었어요 — 파일은 바꾸지 않아요.")
        return 1
    F.NORYANG.parent.mkdir(parents=True, exist_ok=True)
    tmp = F.NORYANG.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=F.NY_COLS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["item"], r["spec"], r["start"], r["reg"])))
    tmp.replace(F.NORYANG)
    print(f"{F.NORYANG.relative_to(ROOT)} — {len(rows)}줄")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
