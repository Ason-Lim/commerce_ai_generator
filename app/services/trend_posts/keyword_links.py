"""급상승 키워드 → 트렌드 글 연결표 (2026-12-04, 설계 claude/trend_post_tags_related_design_2026-12-03.md 1단계 · GPT 2차 검토).

원인 출처 묶음(keyword_events)은 '함께 관심이 늘어난 배경'일 뿐 — 어느 글로 안내할지는 여기서 사람이 정한다.

data/keyword_links.csv 칸
  keyword   급상승 키워드 (글자 그대로)
  post_id   연결할 트렌드 글 id (게시된 글만 실제로 연결됨)
  relation  guide(글로 안내 — 이 글이 그 검색 의도에 답함) · products(연관 상품 — 글 안 상품 묶음으로) · separate(별도 의도 — 연결 안 함, 기록용)
  target    목적지 — post(글 처음) · howto(만드는 법) · products(상품 표) · pair:<묶음 이름>(함께 볼 재료 묶음)
  status    candidate(후보) · approved(승인) · hold(보류) — 승인만 고객 화면에 나간다
  reason    카드에 보일 이유 한 줄 (가격 숫자·과장 금지)
  evidence  연결 근거 메모 (우리만 봄)
  checked   확인일 (상품·본문이 바뀌면 다시 확인)

* 목적지가 사라지면(묶음 상품 0개·만드는 법 없음·글이 내려감) 승인돼 있어도 연결하지 않는다 — 조건에 맞는 상품이 있을 때만.
"""

from __future__ import annotations

import csv
import io
import os
import re
import threading
from datetime import date
from pathlib import Path
from urllib.parse import quote

FILE = Path(__file__).resolve().parents[3] / "data" / "keyword_links.csv"
FIELDS = ("keyword", "post_id", "relation", "target", "status", "reason", "evidence", "checked")
RELATIONS = {"guide": "글로 안내", "products": "연관 상품", "separate": "별도 의도"}
STATUSES = {"candidate": "후보", "approved": "승인", "hold": "보류"}
_LOCK = threading.Lock()


def _raw(path: Path) -> list[dict]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return [{k: (r.get(k) or "").strip() for k in FIELDS} for r in csv.DictReader(f)]
    except OSError:
        return []


def load(path: Path | None = None) -> list[dict]:
    return [r for r in _raw(path or FILE) if r["keyword"] and r["post_id"]]


def rows_for(keyword: str, path: Path | None = None) -> list[dict]:
    kw = (keyword or "").strip()
    return [r for r in load(path) if r["keyword"] == kw]


def pair_id(label: str) -> str:
    """재료 묶음 위치 id — 한글을 주소에 넣지 않게 짧은 해시 (render 와 같은 함수)."""
    import hashlib

    return "pair-" + hashlib.sha1(label.strip().encode()).hexdigest()[:8]


def anchor(target: str) -> str:
    """목적지 → 글 안 위치 id (render 가 같은 id 를 단다)."""
    if target.startswith("pair:"):
        return pair_id(target[5:])
    return {"howto": "howto", "products": "products"}.get(target, "")


def target_ok(post, target: str) -> bool:
    """그 글에 목적지가 실제로 있는지 — 묶음은 상품이 1개 이상일 때만."""
    if target in ("", "post"):
        return True
    if target == "howto":
        return bool(post.howto and post.howto.items)
    if target == "products":
        return any(not p.pairing for p in post.products)
    if target.startswith("pair:"):
        label = target[5:].strip()
        return any(p.pairing == label for p in post.products)
    return False


def active_for(keyword: str, public_post, path: Path | None = None) -> dict | None:
    """고객 화면에 보일 연결 하나 — {title, reason, href, relation} 또는 None.
    public_post(post_id) → 게시된 글 또는 None. 승인 + 목적지 있음 + guide/products 만."""
    for r in rows_for(keyword, path):
        if r["status"] != "approved" or r["relation"] not in ("guide", "products"):
            continue
        post = public_post(r["post_id"])
        if post is None or not target_ok(post, r["target"]):
            continue
        href = f"/trends/{quote(post.id)}?from={quote(keyword)}"
        a = anchor(r["target"])
        return {"title": post.title.removeprefix("[광고]").strip(), "reason": r["reason"], "relation": r["relation"],
                "href": href + (f"#{a}" if a else "")}
    return None


def clean(data: dict) -> dict:
    from app.services.trend_posts import policy

    kw = re.sub(r"\s+", " ", str(data.get("keyword") or "")).strip()
    pid = str(data.get("post_id") or "").strip()
    if not kw or len(kw) > 40:
        raise ValueError("키워드를 적어 주세요 (40자 안).")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[0-9a-z가-힣-]{1,40}", pid):
        raise ValueError("연결할 글을 골라 주세요.")
    rel = str(data.get("relation") or "")
    if rel not in RELATIONS:
        raise ValueError("관계는 글로 안내 · 연관 상품 · 별도 의도 중 하나예요.")
    target = str(data.get("target") or "post").strip()
    if not (target in ("post", "howto", "products") or (target.startswith("pair:") and 0 < len(target) - 5 <= 40)):
        raise ValueError("목적지를 골라 주세요.")
    status = str(data.get("status") or "candidate")
    if status not in STATUSES:
        raise ValueError("상태는 후보 · 승인 · 보류 중 하나예요.")
    reason = re.sub(r"\s+", " ", str(data.get("reason") or "")).strip()
    if status == "approved" and rel != "separate" and not 4 <= len(reason) <= 80:
        raise ValueError("승인하려면 카드에 보일 이유 한 줄(4~80자)이 필요해요.")
    if re.search(r"[<>]", reason) or policy._PRICE_TEXT.search(reason) or policy.CLAIM.search(reason):
        raise ValueError("이유 한 줄에는 가격 숫자·'최저가' 같은 표현·< > 를 넣지 않아요.")
    ev = re.sub(r"[\r\n]+", " ", str(data.get("evidence") or "")).strip()[:300]
    return {"keyword": kw, "post_id": pid, "relation": rel, "target": target, "status": status,
            "reason": reason[:80], "evidence": ev}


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


def save(data: dict, path: Path | None = None, today: date | None = None, get_post=None) -> dict:
    """같은 키워드·같은 글이면 고치고, 아니면 더한다. 승인할 때는 그 글에 목적지가 있는지 확인(get_post)."""
    p = path or FILE
    row = clean(data)
    if row["status"] == "approved" and get_post is not None:
        post = get_post(row["post_id"])
        if post is None:
            raise ValueError("그 글을 찾지 못했어요.")
        if not target_ok(post, row["target"]):
            raise ValueError("그 글에 이 목적지(만드는 법·상품·재료 묶음)가 없어요 — 목적지를 바꾸거나 후보로 두세요.")
    row["checked"] = (today or date.today()).isoformat()
    with _LOCK:
        rows = _raw(p)
        hit = next((r for r in rows if r["keyword"] == row["keyword"] and r["post_id"] == row["post_id"]), None)
        if hit:
            hit.update(row)
        else:
            rows.append(row)
        _write(p, rows)
    return row


def delete(keyword: str, post_id: str, path: Path | None = None) -> bool:
    p = path or FILE
    with _LOCK:
        rows = _raw(p)
        keep = [r for r in rows if not (r["keyword"] == keyword and r["post_id"] == post_id)]
        if len(keep) == len(rows):
            return False
        _write(p, keep)
    return True


def suggest(keyword: str, posts: list, events_path: Path | None = None) -> list[dict]:
    """연결 후보 글 — ① 같은 원인 출처 묶음에 든 주제의 글 ② 주제가 키워드 안에 들어 있는 글 (예: 파라타 ⊂ 파라타생지).
    posts: 게시·초안 글 목록. 자동 연결은 하지 않는다 (사람이 관계·목적지를 정함)."""
    from app.services.trend_posts import keyword_events

    kw = (keyword or "").strip()
    group = {k for r in keyword_events.load(events_path) if kw in r["keywords"] for k in r["keywords"]} - {kw}
    out = []
    for p in posts:
        why = ("같은 원인 출처 묶음" if p.topic in group else
               "주제가 키워드 안에 있음" if p.topic and p.topic != kw and p.topic in kw else None)
        if why:
            out.append({"post_id": p.id, "title": p.title, "topic": p.topic, "status": p.status, "why": why,
                        "pairings": sorted({x.pairing for x in p.products if x.pairing}),
                        "has_howto": bool(p.howto and p.howto.items)})
    return out
