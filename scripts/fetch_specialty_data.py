"""공공데이터포털 '특산물' 파일데이터 내려받기 (2026-12-10 지역 엔진 2단계).

data.go.kr 에서 로그인 없이 받을 수 있는 시·도·시군의 특산물 CSV 를 검색해 data/reference/specialty_raw/ 에 둔다.
- 다운로드 횟수 제한으로 보안문자(captcha)를 요구하면 그 파일은 건너뛴다 (우회하지 않음).
- 받은 원본은 scripts/build_specialties.py 가 읽어 data/regions_specialties.yaml 로 정리한다.

  uv run python scripts/fetch_specialty_data.py --pages 6
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import httpx

BASE = "https://www.data.go.kr"
OUT = Path(__file__).resolve().parents[1] / "data" / "reference" / "specialty_raw"
TITLE_OK = re.compile(r"특산|농특산|향토|대표\s*(?:농|수|임)산물|주요\s*(?:농|수|임)산물|명품\s*농산물|지역\s*농산물|(?:농|수|임)산물\s*(?:정보|현황|목록|소개)")
TITLE_NO = re.compile(r"실적|판매(?:장|소|처|현황|업체|정보)|인증|업체|음식점|식당|가격|경락|도매|출하량|수매|재해|보조금|지원사업|교육|체험")


def search(client: httpx.Client, keyword: str, pages: int) -> list[dict]:
    found: dict[str, dict] = {}
    for pg in range(1, pages + 1):
        h = client.get(f"{BASE}/tcs/dss/selectDataSetList.do",
                       params={"dType": "FILE", "keyword": keyword, "perPage": 40, "currentPage": pg}).text
        for m in re.finditer(r"fn_fileDataDown\('(\d+)',\s*'([^']+)',\s*'([^']*)',\s*'(\d+)',\s*'(\d+)'\s*\)\"[^>]*?"
                             r'title="([^"]*?)\s*다운로드"', h):
            pk, title = m.group(1), m.group(6).strip()
            if TITLE_OK.search(title) and not TITLE_NO.search(title):
                found[pk] = {"pk": pk, "title": title, "detail": m.group(2), "sn": m.group(4), "hist": m.group(5)}
        time.sleep(0.5)
    return list(found.values())


def by_pk(client: httpx.Client, pk: str) -> dict | None:
    """데이터 번호로 직접 (검색에 안 잡히는 데이터 — 법정동코드·지리적 표시)."""
    h = client.get(f"{BASE}/data/{pk}/fileData.do").text
    m = re.search(r"fn_fileDataDown\('(\d+)',\s*'([^']+)',\s*'([^']*)',\s*'(\d+)',\s*'(\d+)'\s*\)", h)
    t = re.search(r"<title>\s*([^<|]+)", h)
    if not m:
        return None
    return {"pk": m.group(1), "title": (t.group(1).strip() if t else pk), "detail": m.group(2), "sn": m.group(4),
            "hist": m.group(5)}


def download(client: httpx.Client, d: dict) -> Path | None:
    r = client.post(f"{BASE}/tcs/dss/selectFileDataDownload.do",
                    data={"publicDataDetailPk": d["detail"], "publicDataPk": d["pk"], "atchFileId": "",
                          "fileDetailSn": d["sn"], "publicDataTyCode": "PR0051"})
    j = json.loads(r.text)
    if not j.get("status"):
        return None
    atch, sn = j["atchFileId"], j["fileDetailSn"]
    lim = client.post(f"{BASE}/cmm/cmm/check-limit.json", data={"atchFileId": atch, "fileDetailSn": sn})
    if lim.status_code != 200 or lim.json().get("needCaptcha"):
        return None                                   # 보안문자 요구 — 우회하지 않고 건너뜀
    f = client.get(f"{BASE}/cmm/cmm/fileDownload.do", params={"atchFileId": atch, "fileDetailSn": sn, "dataNm": d["title"]})
    if f.status_code != 200 or not f.content:
        return None
    raw = f.content
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949", errors="replace")
    if not text.count(",") or "<html" in text[:200].lower():
        return None
    path = OUT / f"{d['pk']}.csv"
    path.write_text(text, encoding="utf-8")
    (OUT / f"{d['pk']}.meta.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=6)
    ap.add_argument("--keywords", default="특산물,농특산물,특산품")
    ap.add_argument("--pk", default="", help="데이터 번호(쉼표) — 검색 없이 그 데이터만")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=30, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as c:
        if a.pk:
            sets = {d["pk"]: d for pk in a.pk.split(",") if (d := by_pk(c, pk.strip()))}
        else:
            sets = {d["pk"]: d for kw in a.keywords.split(",") for d in search(c, kw, a.pages)}
        print(f"찾은 특산물 데이터 {len(sets)}개")
        ok = 0
        for d in sets.values():
            if (OUT / f"{d['pk']}.csv").exists():
                ok += 1
                continue
            p = download(c, d)
            ok += bool(p)
            print(("받음 " if p else "건너뜀 ") + d["title"])
            time.sleep(0.7)
        print(f"원본 {ok}개 — {OUT}")


if __name__ == "__main__":
    main()
