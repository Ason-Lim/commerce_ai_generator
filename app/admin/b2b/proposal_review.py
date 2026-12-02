"""내부 검토 단계 — 내부 검토본을 고친 뒤 '검토 완료'로 제출본 초안을 만든다 (2026-11-28 사용자 요청).

순서:  제안서 만들기 → 내부 검토본만 만든다
       → 검토: ① 공급사·상품 고르기(체크) ② 공급사·상품 직접 넣기 ③ [확인 필요] 칸 채우기
       → 검토 완료 → 같은 내용으로 제출본 초안(+ 내부 검토본 갱신)

정직성: 채운 값은 사람이 입력한 값 그대로 넣는다. 직접 넣은 상품은 source="manual" 로 남기고 판정(공고 조건 대조)은 그대로 한다.
매입가(공급가 견적)는 내부 검토본·비용 분석에만 쓰고 제출본에는 넣지 않는다 (기존 규칙과 같음).
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path

from app.admin.b2b.models import BidRequirement, Candidate, Evaluation
from app.admin.b2b.proposal import TODO, Proposal

MARK = re.compile(r"\[확인 필요:\s*([^\]]+)\]")


# ── [확인 필요] 채우기 ────────────────────────────────────────
def _texts(p: Proposal):
    yield p.title
    yield p.company
    yield p.agency or ""
    for s in p.sections:
        yield s.title
        for e in s.elements:
            yield e.text
            yield from e.items
            yield from e.headers
            for r in e.rows:
                yield from r


def todos(p: Proposal) -> list[dict]:
    """채울 수 있는 '[확인 필요: 이름]' 목록 (나온 순서, 같은 이름은 한 번, 나온 횟수). 이름 없는 '[확인 필요]'는 뺀다."""
    seen: dict[str, int] = {}
    for t in _texts(p):
        for m in MARK.finditer(t or ""):
            k = m.group(1).strip()
            seen[k] = seen.get(k, 0) + 1
    return [{"key": k, "count": n} for k, n in seen.items()]


def apply_fills(p: Proposal, fills: dict[str, str]) -> Proposal:
    """'[확인 필요: 이름]'을 사람이 입력한 값으로 바꾼 새 제안서. 빈 값은 그대로 둔다."""
    fills = {k.strip(): v.strip() for k, v in (fills or {}).items() if k and v and v.strip()}
    if not fills:
        return p

    def sub(t: str) -> str:
        if not t or "[확인 필요" not in t:
            return t
        return MARK.sub(lambda m: fills.get(m.group(1).strip(), m.group(0)), t)

    secs = []
    for s in p.sections:
        els = [e.model_copy(update={"text": sub(e.text), "items": [sub(x) for x in e.items],
                                    "headers": [sub(x) for x in e.headers], "rows": [[sub(c) for c in r] for r in e.rows]})
               for e in s.elements]
        secs.append(s.model_copy(update={"title": sub(s.title), "elements": els}))
    q = p.model_copy(update={"title": sub(p.title), "company": sub(p.company),
                             "agency": sub(p.agency) if p.agency else p.agency, "sections": secs})
    pub = q.model_copy(update={"sections": [x for x in q.sections if not x.internal_only]})
    q.todo_count = sum(len(TODO.findall(t or "")) for t in _texts(pub))
    return q


# ── 공급사·상품 직접 넣기 ─────────────────────────────────────
KEYS = {
    "supplier": r"(?:공급사|공급처|업체|거래처)",
    "price": r"(?:판매가|온라인가|소비자가|정가)",
    "quote": r"(?:매입가|공급가|견적가?|납품가)",
    "option": r"(?:옵션|구성|규격|용량)",
    "category": r"(?:품목|카테고리|분류)",
    "name": r"(?:상품명|상품|제품명|제품)",
    "delivery": r"(?:배송|출고)",
    "origin": r"(?:원산지)",
    "maker": r"(?:제조사|제조원|브랜드)",
    "moq": r"(?:최소\s*구매|최소\s*주문|MOQ)",
}
CATEGORIES = ("식품", "가공식품", "농산물", "수산물", "축산물", "농축수산물", "건강기능식품", "생활용품", "주방용품", "가전", "상품권")


def _won(s: str) -> int | None:
    """'55,000' · '5.5만' · '3만8천원' · '38000원' → 원."""
    t = (s or "").replace(",", "").replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)?)만(?:(\d+)천)?|(\d+)천|(\d+)", t)
    if not m:
        return None
    if m.group(1):
        return int(round(float(m.group(1)) * 10000)) + int(m.group(2) or 0) * 1000
    if m.group(3):
        return int(m.group(3)) * 1000
    return int(m.group(4))


def parse_manual(text: str, req: BidRequirement | None = None) -> dict:
    """'상품 추가: 식품 / 한우 선물세트 1호 / 공급사 ○○축산 / 판매가 55,000 / 매입가 38,000 / 배송 3일' → 항목 사전.

    '/' · ',' · 줄바꿈으로 나눈 조각마다 '이름 값'. 이름 없는 조각은 품목(공고 품목·알려진 품목이면) 또는 상품명.
    """
    body = re.sub(r"^\s*(?:상품|제품)\s*(?:추가|넣어|등록)(?:해\s*줘|해줘)?\s*[:：]?\s*", "", text.strip())
    out: dict = {}
    wanted = [c.name for c in (req.categories if req else [])]
    for seg in re.split(r"\s*[/\n,;]\s*(?![\d]{3}\b)", body):
        seg = seg.strip()
        if not seg:
            continue
        for k, rx in KEYS.items():
            m = re.match(rf"{rx}\s*[:：=]?\s*(.+)$", seg)
            if m:
                v = m.group(1).strip()
                if k in ("price", "quote"):
                    out[k] = _won(v)
                elif k in ("delivery", "moq"):
                    n = re.search(r"\d+", v)
                    out[k] = int(n.group()) if n else None
                else:
                    out[k] = v
                break
        else:
            if "category" not in out and (seg in wanted or seg in CATEGORIES):
                out["category"] = seg
            elif "name" not in out:
                out["name"] = seg
    return out


def manual_candidate(d: dict, today: date | None = None) -> Candidate:
    """직접 넣은 상품 → 후보. 판매가는 사람이 확인한 온라인 판매가(관측가)로, 매입가는 공급사 견적 단가로 둔다."""
    today = today or date.today()
    name = (d.get("name") or "").strip()
    supplier = (d.get("supplier") or "").strip()
    if not name or not supplier:
        raise ValueError("상품명과 공급사는 꼭 넣어 주세요. 예) 상품 추가: 식품 / 한우 선물세트 / 공급사 ○○축산 / 판매가 55,000 / 매입가 38,000")
    cid = "manual-" + hashlib.sha1(f"{supplier}|{name}|{d.get('option') or ''}".encode()).hexdigest()[:10]
    price = d.get("price")
    return Candidate(
        candidate_id=cid, supplier=supplier, name=name, option=d.get("option") or None, category=d.get("category") or None,
        observed_price=price, observed_date=today if price else None, price_kind="supplier_quote" if d.get("quote") else "unknown",
        unit_price_quote=d.get("quote"), online_min_price_verified=price,
        delivery_days=d.get("delivery"), origin=d.get("origin") or None, manufacturer=d.get("maker") or None,
        min_order_qty=d.get("moq"), source="manual", notes=["콘솔에서 직접 입력 (공급사 확약 전)"],
    )


# ── 고르기 ────────────────────────────────────────────────────
def picked_evals(evals: list[Evaluation], picked: list[str], manual_ids: set[str]) -> list[Evaluation]:
    """제안서에 쓸 후보. 고른 것이 있으면 그것만(고른 순서), 없으면 직접 넣은 상품을 앞에 둔 전체."""
    by = {e.candidate.candidate_id: e for e in evals}
    if picked:
        return [by[i] for i in picked if i in by]
    return [e for e in evals if e.candidate.candidate_id in manual_ids] + \
           [e for e in evals if e.candidate.candidate_id not in manual_ids]


def picker_rows(evals: list[Evaluation], picked: list[str], manual_ids: set[str], per_category: int = 15) -> list[dict]:
    """검토 화면의 공급사·상품 목록 — 품목별로 제외되지 않은 후보(직접 넣은 상품은 항상) + 고른 것."""
    rows, n = [], {}
    chosen = set(picked)
    for e in evals:
        c = e.candidate
        if c.is_sample:
            continue
        mine = c.candidate_id in manual_ids or c.candidate_id in chosen
        cat = c.category or "미분류"
        if not mine and (e.decision == "EXCLUDED" or n.get(cat, 0) >= per_category):
            continue
        n[cat] = n.get(cat, 0) + 1
        why = [x.label for x in (e.failed or [])][:2] or [x.label for x in e.unknown][:2]
        rows.append({"id": c.candidate_id, "name": c.name, "supplier": c.supplier, "category": cat, "option": c.option,
                     "price": c.observed_price, "quote": c.unit_price_quote, "decision": e.decision,
                     "why": why, "manual": c.candidate_id in manual_ids, "picked": c.candidate_id in chosen,
                     "source": c.source})
    return rows


# ── 작업 저장 (2026-11-28) — 서버를 다시 켜도 검토를 이어서 ─────────────────
# 저장: data/admin/b2b_workspaces/<작업 ID>.json — 공고·조건·고른 상품·직접 넣은 상품 id·채운 값·단계·양식·색·비용 입력·그림 선택·AI 본문.
# 쿠팡 검색 후보(transient)는 저장하지 않는다 (기존 원칙). 후보 판정·비용 분석은 불러올 때 다시 계산한다.
WS_FIELDS = ("bid_id", "picked", "fills", "stage", "template_id", "form_id", "occasion_id", "cover_style", "cost_inputs", "mall_build_total",
             "admin_rate", "target_margin", "art_overrides", "item_icons", "ai_last", "draft_only", "talk", "outline",
             "shortlist", "src_talk", "src_query", "cost_sheet")


def ws_dir() -> Path:
    from app.admin.shared.config import data_dir

    d = data_dir() / "b2b_workspaces"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe(wid: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{4,40}", wid or ""))


def save_ws(w) -> None:
    if not _safe(w.id) or (w.req is None and not w.bid_id):
        return
    d = {k: getattr(w, k, None) for k in WS_FIELDS}
    d.update(id=w.id, req=w.req.model_dump(mode="json") if w.req else None,
             manual=[c.candidate_id for c in w.manual], updated=datetime.now().isoformat(timespec="seconds"),
             title=(w.req.title if w.req else None) or w.bid_id or "")
    (ws_dir() / f"{w.id}.json").write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")


def load_ws(wid: str) -> dict | None:
    if not _safe(wid):
        return None
    f = ws_dir() / f"{wid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_ws(limit: int = 8) -> list[dict]:
    out = []
    for f in sorted(ws_dir().glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:limit]:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"id": d.get("id"), "bid_id": d.get("bid_id"), "title": d.get("title") or d.get("bid_id") or "",
                    "stage": d.get("stage") or "none", "updated": d.get("updated"), "picked": len(d.get("picked") or []),
                    "manual": len(d.get("manual") or []), "fills": len(d.get("fills") or {})})
    return out
