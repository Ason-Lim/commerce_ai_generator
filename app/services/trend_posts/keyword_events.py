"""급상승 키워드의 '확인된 원인' 출처 모음 (2026-12-03 사용자: '키워드가 상승했는데 원인을 모르는 것은 같이 찾아 보아요').

급상승 리포트에는 원인 출처를 모으는 수집기가 없다. 그래서 운영자와 Claude 가 함께 찾아 확인한 보도·행사만
data/keyword_events.csv 에 한 줄씩 적어 두고, 트렌드 글을 만들거나 다시 계산할 때 그 키워드의 item['events'] 로 넣는다.
출처가 있는 줄이 들어가면 글 유형 중 '원인 탐색형(cause)'이 먼저 고려된다 (report.qualifying_types).

적는 곳 (2026-12-03 사용자: '엑셀을 열지 않고 관리자 화면에서 바로'):
  * 관리자 › 트렌드 › 키워드 상세 › '확인된 원인 출처' 칸 — 찾아보기 링크로 검색해 바로 적고 고치고 지운다 (save/delete).
  * Claude 와 대화하며 이 CSV 를 직접 고쳐도 된다 — 화면은 열 때마다 파일을 다시 읽는다.

CSV 칸: id · keywords(| 로 여러 개) · date(보도·행사 날짜) · label(우리 말로 쓴 한 줄 — 가격 숫자·과장 표현 금지) · url ·
        kind(press 보도 / sns SNS 흐름 / event 행사 / broadcast 방송) · note(우리 메모, 글에 안 나감) · added(적은 날)

* 키워드는 글자 그대로 같을 때만 맞춘다 ('파라타' 줄은 '파라타빵'에 붙지 않음 — 필요하면 keywords 에 둘 다 적는다).
* url 이 http(s) 가 아니거나 label 이 비면 건너뛴다 (출처 없는 원인은 글에 넣지 않는 규칙 그대로).
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import threading
from datetime import date
from pathlib import Path

FILE = Path(__file__).resolve().parents[3] / "data" / "keyword_events.csv"
FIELDS = ("id", "keywords", "date", "label", "url", "kind", "note", "added")
KINDS = {"press": "보도", "sns": "SNS 흐름", "event": "행사", "broadcast": "방송"}
_ID = re.compile(r"^[a-z0-9]{6,16}$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LOCK = threading.Lock()


def _rid(r: dict) -> str:
    """id 칸이 비었으면(Claude·사람이 손으로 적은 줄) 내용으로 고정 id 를 만든다."""
    rid = (r.get("id") or "").strip().lower()
    if _ID.match(rid):
        return rid
    return hashlib.sha1(f"{r.get('keywords')}|{r.get('url')}|{r.get('label')}".encode()).hexdigest()[:10]


def _raw(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def load(path: Path | None = None) -> list[dict]:
    out = []
    for r in _raw(path or FILE):
        label, url = (r.get("label") or "").strip(), (r.get("url") or "").strip()
        kws = [k.strip() for k in (r.get("keywords") or "").split("|") if k.strip()]
        if not (kws and label and url.startswith(("http://", "https://"))):
            continue
        out.append({"id": _rid(r), "keywords": kws, "date": (r.get("date") or "").strip()[:10] or None, "label": label,
                    "url": url, "kind": (r.get("kind") or "").strip() or "press", "note": (r.get("note") or "").strip(),
                    "added": (r.get("added") or "").strip() or None})
    return out


def for_keyword(keyword: str, path: Path | None = None) -> list[dict]:
    """그 키워드의 출처 줄 — item['events'] 모양 [{label, url, date, kind}] (날짜 순)."""
    kw = (keyword or "").strip()
    rows = [r for r in load(path) if kw and kw in r["keywords"]]
    rows.sort(key=lambda r: r["date"] or "")
    return [{"label": r["label"], "url": r["url"], "date": r["date"], "kind": r["kind"]} for r in rows]


def rows_for(keyword: str, path: Path | None = None) -> list[dict]:
    """관리자 화면용 — id·메모·함께 붙는 키워드까지 (날짜 순)."""
    kw = (keyword or "").strip()
    rows = [r for r in load(path) if kw and kw in r["keywords"]]
    rows.sort(key=lambda r: r["date"] or "")
    return rows


def with_events(item: dict, path: Path | None = None) -> dict:
    """item 에 확인된 출처를 더한 사본 (이미 있는 url 은 다시 넣지 않음)."""
    found = for_keyword(item.get("keyword") or "", path)
    if not found:
        return item
    have = list(item.get("events") or [])
    urls = {(e.get("url") or "").strip() for e in have}
    return {**item, "events": have + [e for e in found if e["url"] not in urls]}


def explained(keyword: str, path: Path | None = None) -> bool:
    return bool(for_keyword(keyword, path))


# ── 관리자 화면에서 적기 ──────────────────────────────────────────────────────────────
def clean(data: dict) -> dict:
    """화면에서 받은 한 줄을 검사해 CSV 줄로. 틀리면 ValueError(한글 안내)."""
    from app.services.trend_posts import policy

    kws: list[str] = []
    for k in re.split(r"[|,\n]", str(data.get("keywords") or "")):
        k = k.strip()
        if k and k not in kws:
            kws.append(k)
    if not kws or any(len(k) > 40 for k in kws) or len(kws) > 8:
        raise ValueError("키워드를 1~8개(각 40자 안)로 적어 주세요.")
    label = re.sub(r"\s+", " ", str(data.get("label") or "")).strip()
    if not 4 <= len(label) <= 160:
        raise ValueError("한 줄 설명을 4~160자로 적어 주세요 (글에 그대로 나가요).")
    if re.search(r"[<>]", label):
        raise ValueError("한 줄 설명에 < > 는 쓸 수 없어요.")
    if policy._PRICE_TEXT.search(label) or policy.CLAIM.search(label):
        raise ValueError("한 줄 설명에 가격 숫자·평점이나 '최저가' 같은 표현은 넣지 않아요 (글 정책).")
    url = str(data.get("url") or "").strip()
    if not re.match(r"^https?://[^\s<>\"']+$", url) or len(url) > 500:
        raise ValueError("출처 주소는 http(s):// 로 시작하는 기사·영상 주소여야 해요.")
    day = str(data.get("date") or "").strip()[:10]
    if day and not _DAY.match(day):
        raise ValueError("날짜는 2026-12-01 처럼 적어 주세요.")
    kind = str(data.get("kind") or "press").strip()
    if kind not in KINDS:
        raise ValueError("종류는 보도·SNS 흐름·행사·방송 중 하나예요.")
    note = re.sub(r"[\r\n]+", " ", str(data.get("note") or "")).strip()[:500]
    return {"keywords": "|".join(kws), "date": day, "label": label, "url": url, "kind": kind, "note": note}


def _write(path: Path, rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k) or "" for k in FIELDS})
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    tmp.write_text(buf.getvalue(), encoding="utf-8")
    os.replace(tmp, path)


def save(data: dict, rid: str | None = None, path: Path | None = None, today: date | None = None) -> dict:
    """새 줄 추가(rid 없음) 또는 고치기. 같은 키워드에 같은 주소가 이미 있으면 거절. 돌려주기: 저장된 줄."""
    p = path or FILE
    row = clean(data)
    with _LOCK:
        raw = _raw(p)
        for r in raw:
            r["id"] = _rid(r)
        if rid:
            hit = next((r for r in raw if r["id"] == rid), None)
            if hit is None:
                raise LookupError("고칠 줄을 찾지 못했어요 (그새 지워졌을 수 있어요).")
        new_kws = set(row["keywords"].split("|"))
        for r in raw:
            if r["id"] != rid and (r.get("url") or "").strip() == row["url"] and \
                    new_kws & {k.strip() for k in (r.get("keywords") or "").split("|")}:
                raise ValueError("이 키워드에 같은 출처 주소가 이미 있어요.")
        if rid:
            hit.update(row)
            out = hit
        else:
            out = {**row, "id": hashlib.sha1(f"{row['keywords']}|{row['url']}|{row['label']}".encode()).hexdigest()[:10],
                   "added": (today or date.today()).isoformat()}
            raw.append(out)
        _write(p, raw)
    return next(r for r in load(p) if r["id"] == out["id"])


def delete(rid: str, path: Path | None = None) -> bool:
    p = path or FILE
    with _LOCK:
        raw = _raw(p)
        keep = [r for r in raw if _rid(r) != rid]
        if len(keep) == len(raw):
            return False
        for r in keep:
            r["id"] = _rid(r)
        _write(p, keep)
    return True
