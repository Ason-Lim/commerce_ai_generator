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


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def kinds_in(text: str) -> list[str]:
    """'선물포장, 스티커 제작 업체' → ['wrap', 'sticker']."""
    return [k for k, rx in KIND_RE if re.search(rx, text or "")]


def vendors(kinds: list[str] | None = None) -> list[dict]:
    rows = _data()["vendors"]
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
    w.writerow(["업체", "회사", "분야", "서비스", "전화", "팩스", "이메일", "홈페이지", "주소", "운영시간", "최소 수량", "사업자번호", "출처"])
    for v in rows:
        w.writerow([v["name"], v.get("company", ""), "·".join(v["kind_labels"]), v.get("services", ""), v.get("phone", ""),
                    v.get("fax", ""), v.get("email", ""), v.get("homepage", ""), v.get("address", ""), v.get("hours", ""),
                    v.get("moq", ""), v.get("biz_no", ""), v.get("source", "")])
    return "﻿" + buf.getvalue()
