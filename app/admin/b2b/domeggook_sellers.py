"""도매꾹 공급업체(판매자) 목록 (2026-12-04) — '공급 거래처' 화면에서 판매자별 도매꾹 상품을 미리 조사.

* 판매자 한 명 = 도매꾹 판매자 아이디(id) 또는 닉네임(nick) + 우리가 부르는 이름 · 메모 · (있으면) 공급 거래처 연결.
* 저장: data_dir()/b2b_domeggook_sellers.json (공급 거래처 DB 표는 건드리지 않는다 — 계약 전 후보도 넣을 수 있게).
* 넣기 전에 도매꾹에서 확인한다 (check_line, 2026-12-04 오후): 아이디로 상품이 나오면 추가, 닉네임이면 그 닉네임의 판매자
  아이디 후보를 보여 주고 고르게 한다, 아무것도 안 나오면 '판매자를 못 찾음 — 상품 이름이면 도매꾹 전체 검색'으로 안내.
  ('대방어 1kg' 같은 상품명이 판매자 아이디로 들어가 0개가 나오던 문제)
* 여러 곳 한 번에 = 한 줄에 `아이디 또는 닉네임, 표시명, 메모` (쉼표나 탭). `닉:` 을 붙이면 닉네임으로만 찾는다.
* 도매가는 견적이 아니다 — 화면은 링크로 상품을 미리 보는 용도. 발주·견적은 공급 거래처에서.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path

MAX_SELLERS = 200
_LOCK = threading.Lock()
VALUE_RX = re.compile(r"^[0-9A-Za-z가-힣@._\-]{2,40}$")


def _path() -> Path:
    from app.admin.shared.config import data_dir

    return data_dir() / "b2b_domeggook_sellers.json"


def _load() -> list[dict]:
    try:
        d = json.loads(_path().read_text(encoding="utf-8"))
        return [x for x in d if isinstance(x, dict) and x.get("value")] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    p = _path()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def key_of(kind: str, value: str) -> str:
    return f"{kind}:{value}"


def _clean(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def parse_line(line: str) -> dict | None:
    """한 줄 → {kind, value, label, memo}. 빈 줄·주석(#)은 None. 형식이 틀리면 ValueError."""
    s = (line or "").strip()
    if not s or s.startswith("#"):
        return None
    parts = [p.strip() for p in re.split(r"\t|,", s)]
    head = parts[0]
    kind = "id"
    m = re.match(r"^(닉네임|닉|nick|아이디|id)\s*[:：]\s*(.+)$", head, re.I)
    if m:
        kind = "nick" if m.group(1).lower() in ("닉네임", "닉", "nick") else "id"
        head = m.group(2).strip()
    head = re.sub(r"\s+", "", head)
    if not VALUE_RX.fullmatch(head):
        raise ValueError(f"'{_clean(parts[0], 40)}' — 아이디·닉네임은 2~40자 (한글·영문·숫자·@ . _ -)")
    return {"kind": kind, "value": head, "label": _clean(parts[1] if len(parts) > 1 else "", 40),
            "memo": _clean(", ".join(parts[2:]) if len(parts) > 2 else "", 200)}


def list_all() -> list[dict]:
    rows = _load()
    for r in rows:
        r["key"] = key_of(r["kind"], r["value"])
    return rows


def add_text(text: str) -> dict:
    """붙여넣은 여러 줄을 더한다. 이미 있는 판매자는 이름·메모가 비어 있을 때만 채운다."""
    added, updated, problems = [], [], []
    with _LOCK:
        rows = _load()
        have = {key_of(r["kind"], r["value"]): r for r in rows}
        for i, line in enumerate((text or "").splitlines()[:MAX_SELLERS * 2], 1):
            try:
                got = parse_line(line)
            except ValueError as e:
                problems.append(f"{i}번째 줄: {e}")
                continue
            if not got:
                continue
            k = key_of(got["kind"], got["value"])
            if k in have:
                r = have[k]
                if (got["label"] and not r.get("label")) or (got["memo"] and not r.get("memo")):
                    r["label"] = r.get("label") or got["label"]
                    r["memo"] = r.get("memo") or got["memo"]
                    updated.append(k)
                continue
            if len(rows) >= MAX_SELLERS:
                problems.append(f"{i}번째 줄: 판매자는 {MAX_SELLERS}명까지 넣을 수 있어요")
                break
            r = {**got, "supplier_id": None, "added": datetime.now().strftime("%Y-%m-%d")}
            rows.append(r)
            have[k] = r
            added.append(k)
        _save(rows)
    return {"added": added, "updated": updated, "problems": problems, "sellers": list_all()}


def update(key: str, *, label: str | None = None, memo: str | None = None, supplier_id: str | None = "") -> dict:
    with _LOCK:
        rows = _load()
        for r in rows:
            if key_of(r["kind"], r["value"]) == key:
                if label is not None:
                    r["label"] = _clean(label, 40)
                if memo is not None:
                    r["memo"] = _clean(memo, 200)
                if supplier_id != "":
                    r["supplier_id"] = supplier_id or None
                _save(rows)
                return {**r, "key": key}
    raise KeyError(key)


def remove(key: str) -> bool:
    with _LOCK:
        rows = _load()
        keep = [r for r in rows if key_of(r["kind"], r["value"]) != key]
        if len(keep) == len(rows):
            return False
        _save(keep)
        return True


def get(key: str) -> dict | None:
    return next((r for r in list_all() if r["key"] == key), None)


# ── 넣기 전 도매꾹 확인 (2026-12-04 오후) ─────────────────────────────
CHECK_MAX = 20


def _probe(**kw) -> dict:
    from app.admin.b2b import domeggook

    return domeggook.items(size=20, sort="rd", **kw)


def check_line(line: str, *, probe=None) -> dict:
    """한 줄 → {status, kind, value, label, memo, nick, total, sample, candidates, message}.
    status: ok(추가 가능) · dup(이미 있음) · pick(닉네임 → 판매자 고르기) · notfound · invalid · empty."""
    probe = probe or _probe
    try:
        got = parse_line(line)
    except ValueError as e:
        return {"status": "invalid", "line": _clean(line, 60), "message": str(e)}
    if not got:
        return {"status": "empty", "line": ""}
    base = {"line": _clean(line, 60), "label": got["label"], "memo": got["memo"]}
    have = {key_of(r["kind"], r["value"]): r for r in _load()}
    explicit_nick = bool(re.match(r"^\s*(닉네임|닉|nick)\s*[:：]", line or "", re.I))
    tries = [("nick", got["value"])] if explicit_nick else [("id", got["value"]), ("nick", got["value"])]
    if not explicit_nick and re.search(r"[가-힣]", got["value"]):
        tries = [("nick", got["value"]), ("id", got["value"])]          # 도매꾹 아이디에는 한글이 없다 → 닉네임 먼저
    for kind, val in tries:
        try:
            res = probe(seller_id=val) if kind == "id" else probe(nick=val)
        except Exception as e:  # noqa: BLE001 — 키 없음·네트워크
            return {**base, "status": "error", "kind": kind, "value": val, "message": str(e)[:150]}
        its = res.get("items") or []
        if not its:
            continue
        if kind == "id":
            k = key_of("id", val)
            nick = next((i["seller"] for i in its if i.get("seller") and i["seller"] != val), "")
            st = "dup" if k in have else "ok"
            return {**base, "status": st, "kind": "id", "value": val, "nick": nick, "total": res.get("total"),
                    "sample": [i["title"] for i in its[:3]], "label": base["label"] or nick,
                    "message": "이미 목록에 있어요" if st == "dup" else f"판매자 확인 — 상품 {res.get('total') or len(its):,}개"}
        groups: dict[str, dict] = {}
        for i in its:                                                    # 닉네임 → 판매자 아이디 후보
            sid = i.get("seller_id")
            if sid:
                g = groups.setdefault(sid, {"seller_id": sid, "nick": i.get("seller") or sid, "sample": [],
                                            "in_list": key_of("id", sid) in have})
                if len(g["sample"]) < 2:
                    g["sample"].append(i["title"])
        cands = list(groups.values())
        if len(cands) == 1 and not cands[0]["in_list"]:
            c = cands[0]
            return {**base, "status": "ok", "kind": "id", "value": c["seller_id"], "nick": c["nick"],
                    "total": None, "sample": c["sample"], "label": base["label"] or c["nick"],
                    "message": f"닉네임 '{val}' → 판매자 아이디 {c['seller_id']}"}
        return {**base, "status": "pick", "kind": "nick", "value": val, "candidates": cands[:8],
                "message": f"닉네임 '{val}'로 판매자 {len(cands)}곳이 나와요 — 골라 주세요"}
    query = re.sub(r"^(닉네임|닉|nick|아이디|id)\s*[:：]\s*", "", re.split(r"\t|,", line or "")[0].strip(), flags=re.I)
    return {**base, "status": "notfound", "kind": None, "value": got["value"], "query": _clean(query, 40),
            "message": f"도매꾹에서 '{_clean(query, 40)}' 판매자를 찾지 못했어요. 상품 이름이라면 '도매꾹 전체'에서 상품 검색을 써 주세요."}


def check_text(text: str, *, probe=None) -> list[dict]:
    lines = [ln for ln in (text or "").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    out = [check_line(ln, probe=probe) for ln in lines[:CHECK_MAX]]
    if len(lines) > CHECK_MAX:
        out.append({"status": "invalid", "line": "", "message": f"한 번에 {CHECK_MAX}줄까지 확인해요 — 나머지는 다음에 넣어 주세요"})
    return out


def add_items(items: list[dict]) -> dict:
    """확인을 거친 판매자(아이디)만 더한다 — {seller_id, label, memo, nick}."""
    added = []
    with _LOCK:
        rows = _load()
        have = {key_of(r["kind"], r["value"]) for r in rows}
        for it in items[:CHECK_MAX * 2]:
            val = re.sub(r"\s+", "", str(it.get("seller_id") or ""))
            if not VALUE_RX.fullmatch(val) or key_of("id", val) in have or len(rows) >= MAX_SELLERS:
                continue
            rows.append({"kind": "id", "value": val, "label": _clean(it.get("label") or it.get("nick"), 40),
                         "memo": _clean(it.get("memo"), 200), "nick": _clean(it.get("nick"), 40),
                         "supplier_id": None, "checked": datetime.now().strftime("%Y-%m-%d"),
                         "added": datetime.now().strftime("%Y-%m-%d")})
            have.add(key_of("id", val))
            added.append(key_of("id", val))
        _save(rows)
    return {"added": added, "sellers": list_all()}
