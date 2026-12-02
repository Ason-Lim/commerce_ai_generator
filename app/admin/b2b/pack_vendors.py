"""부자재·포장 업체 목록 (2026-11-29) — 선물포장·보자기·박스(케이스)·쇼핑백·스티커·포장대행 업체의 연락처·홈페이지.

data/pack_vendors.json 은 공개 웹페이지에서 확인한 값만 담는다 (비어 있는 칸은 화면에 '[확인 필요]').
분야 키는 산출 내역서의 '공급가격에 포함' 줄과 같다: case(케이스·박스) · wrap(선물포장) · bag(쇼핑백) · sticker(로고 스티커) · ship(포장·택배 대행).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).parent / "data" / "pack_vendors.json"
KIND_LABEL = {"wrap": "선물포장·보자기", "case": "케이스·박스", "bag": "쇼핑백", "sticker": "스티커·라벨", "ship": "포장·택배 대행"}
KIND_RE = [("wrap", r"선물\s*포장|포장\s*(?:대행|업체)|보자기|포장(?!지)"), ("case", r"케이스|박스|상자|패키지"),
           ("bag", r"쇼핑\s*백|종이\s*백"), ("sticker", r"스티커|라벨|로고\s*인쇄|인쇄"), ("ship", r"택배|물류|발송\s*대행|풀필먼트")]


FIELDS = ("name", "company", "services", "phone", "fax", "email", "homepage", "address", "hours", "moq", "biz_no", "memo", "source")


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def _extra_path() -> Path:
    """관리자가 화면에서 더한 업체 — 데이터 폴더(git 제외)에 따로 둔다 (기본 목록 파일은 건드리지 않음)."""
    from app.admin.shared.config import data_dir

    return data_dir() / "pack_vendors_extra.json"


def _extra() -> list[dict]:
    p = _extra_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    except (OSError, ValueError):
        return []


def _save_extra(rows: list[dict]) -> None:
    import os
    import tempfile

    p = _extra_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def add(v: dict) -> dict:
    """업체 더하기 — 이름과 분야는 필수, 홈페이지는 http(s) 만. 반환: 저장된 업체."""
    import datetime as dt
    import uuid

    name = " ".join(str(v.get("name") or "").split())[:60]
    kinds = [k for k in (v.get("kinds") or []) if k in KIND_LABEL]
    if not name or not kinds:
        raise ValueError("업체 이름과 분야(하나 이상)를 넣어 주세요")
    row = {k: " ".join(str(v.get(k) or "").split())[:300] for k in FIELDS}
    row["name"] = name
    for k in ("homepage", "source"):
        if row[k] and not re.match(r"https?://", row[k]):
            row[k] = "https://" + row[k] if re.match(r"[\w.-]+\.[a-z]{2,}", row[k]) else ""
    if row["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", row["email"]):
        raise ValueError("이메일 형식을 확인해 주세요")
    row.update(id="x" + uuid.uuid4().hex[:8], kinds=kinds, added=True,
               added_at=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"))
    rows = _extra()
    if any(r["name"] == name for r in rows + _data()["vendors"]):
        raise ValueError(f"'{name}' 은(는) 이미 목록에 있어요")
    rows.append(row)
    _save_extra(rows)
    return row


def remove(vid: str) -> bool:
    """화면에서 더한 업체만 뺄 수 있다 (기본 목록은 파일로 관리)."""
    rows = _extra()
    keep = [r for r in rows if r.get("id") != vid]
    if len(keep) == len(rows):
        return False
    _save_extra(keep)
    return True


def kinds_in(text: str) -> list[str]:
    """'선물포장, 스티커 제작 업체' → ['wrap', 'sticker']."""
    return [k for k, rx in KIND_RE if re.search(rx, text or "")]


def vendors(kinds: list[str] | None = None) -> list[dict]:
    rows = _data()["vendors"] + _extra()
    if kinds:
        rows = [v for v in rows if set(v["kinds"]) & set(kinds)]
    out = []
    for v in rows:
        out.append({**v, "kind_labels": [KIND_LABEL.get(k, k) for k in v["kinds"]]})
    return out


def meta() -> dict:
    d = _data()
    return {"checked": d.get("checked"), "note": d.get("note")}


def to_csv(rows: list[dict]) -> str:
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["업체", "회사", "분야", "서비스", "전화", "팩스", "이메일", "홈페이지", "주소", "운영시간", "최소 수량", "사업자번호", "출처", "메모", "구분"])
    for v in rows:
        w.writerow([v["name"], v.get("company", ""), "·".join(v["kind_labels"]), v.get("services", ""), v.get("phone", ""),
                    v.get("fax", ""), v.get("email", ""), v.get("homepage", ""), v.get("address", ""), v.get("hours", ""),
                    v.get("moq", ""), v.get("biz_no", ""), v.get("source", ""), v.get("memo", ""),
                    "직접 추가" if v.get("added") else f"기본 목록 (확인 {_data().get('checked', '')})"])
    return "﻿" + buf.getvalue()
