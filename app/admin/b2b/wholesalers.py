"""중도매인·청과 점포 목록 + 과일 견적 요청서 (2026-11-30).

목록
* 기본: 서울특별시농수산식품공사 '가락몰 시설정보'(공공데이터포털 15156388, 2025-08-29판)에서 취급부류가 과일류·청과부류인 점포
  (식당·포장재 등 이름으로 거른 것) — data/garak_fruit_shops.json.  공공데이터의 취급부류일 뿐 중도매인 허가 여부는 확인해야 한다.
* 직접 더한 점포: data_dir()/wholesalers_extra.json (중도매인 번호·담당자·이메일 등).

견적 요청서
* 고른 점포마다 한 통 — 요청 품목(품목·중량·포장), 참고 규모, 받아야 할 조건(단가 기준·면세, 선물 포장, 개별 택배, 계약 기간 가격 변동·제철 대체,
  등급·원산지, 하자 교환, 결제, 견적 유효기간)과 회신 기한.  발송하지 않는다 (복사·내려받기만).
* 우리 쪽 예상 매입가(경락가 × (1+중도매 마진))는 내부 판단용 — 요청서에는 넣지 않는 것이 기본 (show_target=True 일 때만 '희망 단가').
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data" / "garak_fruit_shops.json"


def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def _extra_path() -> Path:
    from app.admin.shared.config import data_dir

    return data_dir() / "wholesalers_extra.json"


def _extra() -> list[dict]:
    p = _extra_path()
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    except ValueError:
        return []


def _save_extra(rows: list[dict]) -> None:
    p = _extra_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


def shops(q: str = "", kind: str = "") -> list[dict]:
    """직접 더한 점포 먼저, 그다음 과일류 → 청과부류, 연락처 있는 곳 먼저."""
    base = [dict(r, origin="public") for r in _data()["rows"]]
    rows = [dict(r, origin="manual") for r in _extra()] + sorted(
        base, key=lambda r: (r["kind"] != "과일류", not r.get("phone"), r["name"]))
    if kind:
        rows = [r for r in rows if r.get("kind") == kind]
    if q:
        t = re.sub(r"\s+", "", q)
        rows = [r for r in rows if t in re.sub(r"\s+", "", " ".join(str(r.get(k) or "") for k in ("name", "items", "memo", "kind")))]
    return rows


def get(sid: str) -> dict | None:
    return next((r for r in shops() if r["id"] == sid), None)


def add(v: dict) -> dict:
    name = (v.get("name") or "").strip()
    if not name:
        raise ValueError("상호를 적어 주세요")
    row = {"id": "mine-" + uuid.uuid4().hex[:8], "name": name[:60], "kind": (v.get("kind") or "과일류")[:20],
           "phone": (v.get("phone") or "").strip()[:30] or None, "email": (v.get("email") or "").strip()[:80] or None,
           "contact": (v.get("contact") or "").strip()[:30] or None, "license_no": (v.get("license_no") or "").strip()[:30] or None,
           "places": [p.strip() for p in re.split(r"[,\n]", v.get("place") or "") if p.strip()][:3],
           "items": (v.get("items") or "").strip()[:80] or None, "memo": (v.get("memo") or "").strip()[:160] or None,
           "added": date.today().isoformat()}
    rows = _extra()
    rows.insert(0, row)
    _save_extra(rows)
    return row


def remove(sid: str) -> bool:
    rows = _extra()
    keep = [r for r in rows if r["id"] != sid]
    if len(keep) == len(rows):
        return False
    _save_extra(keep)
    return True


def meta() -> dict:
    d = _data()
    return {"source": d["source"], "url": d["url"], "checked": d.get("checked"), "note": d.get("note"), "count": len(d["rows"])}


# ── 견적 요청서 ──────────────────────────────────────────────
def _won(n) -> str:
    return f"{int(n):,}원" if n else "[확인 필요]"


def quote_request(shop: dict, items: list[dict], *, bid: dict | None = None, company: dict | None = None,
                  headcount: int | None = None, occasions: list[str] | None = None, deadline: str | None = None,
                  show_target: bool = False, today: date | None = None) -> dict:
    """items: [{item, kg, note, target}] — target 은 show_target 일 때만 '희망 단가'로 적는다."""
    today = today or date.today()
    bid = bid or {}
    company = company or {}
    reply_by = None
    if deadline:
        try:
            reply_by = (date.fromisoformat(str(deadline)[:10]) - timedelta(days=3))
            if reply_by <= today:
                reply_by = today + timedelta(days=2)
        except ValueError:
            reply_by = None
    reply_by = reply_by or today + timedelta(days=5)
    me = company.get("name") or "[확인 필요: 우리 회사명]"
    who = company.get("contact_name") or "[확인 필요: 담당자]"
    tel = company.get("phone") or "[확인 필요: 연락처]"
    mail = company.get("email") or "[확인 필요: 이메일]"
    title = bid.get("title") or "임직원 기념품"
    occ = ", ".join(occasions or []) or "[확인 필요: 지급 시기]"
    scale = (f"발주처 예정 인원은 기념일마다 약 {headcount:,}명이며, 과일 선물은 여러 상품군 가운데 직원이 고르는 방식이라 "
             f"과일 주문 수량은 아직 정해지지 않았습니다 (확정 주문이 아님)." if headcount else
             "과일 주문 수량은 아직 정해지지 않았습니다 (확정 주문이 아님).")
    lines = []
    for i, it in enumerate(items, 1):
        kg = it.get("kg")
        spec = f"{kg:g}kg 선물세트" if isinstance(kg, (int, float)) and kg else "[규격 제안 요청]"
        tgt = f" · 희망 단가 {_won(it.get('target'))}" if show_target and it.get("target") else ""
        lines.append({"n": i, "item": it.get("item") or "", "spec": spec, "note": (it.get("note") or "")[:80], "target": tgt})
    conds = [
        "선물세트 1개 단가와 포함 항목 (원물·선별·선물 박스·보냉재·라벨) — 부가세 면세 여부와 세금계산서·계산서 발행 방식",
        "등급·과수(개수)·당도 기준, 원산지 표시, 선물 포장 사진 또는 견본",
        "개별 주소 택배 발송 가능 여부와 1건당 택배비, 출고 마감 시각, 도서산간 추가비",
        "1회 최소 주문 수량, 하루 출고 가능 수량, 명절 성수기 확보 가능 물량",
        "계약 기간(2027.1~2028.12) 중 시세 변동 시 가격 조정 기준과 제철이 지난 품목의 대체(동등 이상 품질·같은 단가) 방법",
        "하자(상함·멍·중량 부족) 접수 후 교환·재발송 기간과 비용 부담",
        "결제 조건(월 정산 가능 여부), 견적 유효기간",
        "중도매인(또는 사업자) 등록 정보 — 사업자등록증, 중도매업 허가 번호(해당 시)",
    ]
    places = ", ".join(shop.get("places") or []) or "[확인 필요: 점포 위치]"
    text = "\n".join([
        "견 적 요 청 서",
        "",
        f"수신: {shop['name']} 대표님 / 담당자님" + (f" ({shop['contact']})" if shop.get("contact") else ""),
        f"      {places} · 전화 {shop.get('phone') or '[확인 필요]'}" + (f" · {shop['email']}" if shop.get("email") else ""),
        f"발신: {me} · {who} · {tel} · {mail}",
        f"일자: {today.isoformat()}",
        f"건명: {title} — 과일 선물세트 견적 요청",
        "",
        "1. 요청 개요",
        "   - 당사는 위 사업(임직원 기념품 통합구매) 제안을 준비하고 있으며, 신선식품(과일) 선물세트 공급 견적을 요청드립니다.",
        f"   - 지급 시기: {occ}",
        f"   - 규모: {scale}",
        "",
        "2. 요청 품목",
        *[f"   {x['n']}) {x['item']} — {x['spec']}{(' · ' + x['note']) if x['note'] else ''}{x['target']}" for x in lines],
        "   ※ 규격(중량·과수)은 귀사가 권하는 선물용 규격으로 바꿔 제안해 주셔도 됩니다.",
        "",
        "3. 견적에 꼭 적어 주실 내용",
        *[f"   {i}) {c}" for i, c in enumerate(conds, 1)],
        "",
        f"4. 회신 기한: {reply_by.isoformat()} 까지 (이메일 또는 전화)",
        "",
        "본 요청서는 견적 확인용이며 발주가 아닙니다. 수량·단가는 낙찰 및 계약 후 별도로 확정합니다.",
        "감사합니다.",
    ])
    return {"shop": {k: shop.get(k) for k in ("id", "name", "phone", "email", "places", "kind", "origin")},
            "title": f"{shop['name']} — 과일 선물세트 견적 요청서", "text": text, "reply_by": reply_by.isoformat(),
            "items": lines, "status": "초안 — 발송 전 검토 (자동 발송 없음)",
            "todo": [t for t in (me, who, tel, mail) if t.startswith("[확인 필요")]}
