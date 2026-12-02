"""산출 내역서 — 공고마다 단가 산출과 '우리가 얼마 남는지' (2026-11-29 사용자: '각 공고문마다 상품 단가, 예정가액, 관리비, 이윤,
배송비용을 포함한 산출 내역서를 콘솔에서 확인 — 입찰에 참여할 때 우리가 얼마가 남는지도 계산').

단가 산출 (모두 VAT 별도, 1개 기준):
  직접비 = 상품 매입가 + 공고가 '공급가격에 포함'이라 한 비용(케이스·선물포장·쇼핑백·로고 스티커 제작·부착·운송·납품 제비용) + 기타
  일반관리비 = 직접비 × 관리비율
  이윤 = (직접비 + 일반관리비) × 이윤율
  산출 단가(공급가) = 직접비 + 일반관리비 + 이윤  →  부가세 10% → VAT 포함 단가
예정가격 비교: 공고의 추정 단가(예정가격 상한) 안인지, 여유가 얼마인지.
남는 돈: 투찰 단가 − 직접비 − 실제 쓰는 관리비(입력하면) = 1개당 남는 돈 → × 수량 (전량·절반 발주 시나리오).
원칙: 비어 있는 금액은 0원이 아니다 → '산출 불가'. 근거(견적·가정·입력)를 줄마다 남긴다. 관리비·이윤율 기본값은 '가정'.
"""
from __future__ import annotations

import re

INCLUSION_KEYS = [
    (r"케이스", "case", "자체 케이스"),
    (r"선물\s*포장|외부\s*포장|포장지", "wrap", "외부 선물포장"),
    (r"쇼핑\s*백", "bag", "쇼핑백"),
    (r"스티커|CI|로고", "sticker", "로고 스티커 제작·부착"),
    (r"운송|배송|납품|택배", "ship", "운송·납품 (배송비)"),
    (r"폐쇄몰|쇼핑몰\s*구축|몰\s*구축", "mall", "폐쇄몰 구축·운영 (1개당 배분)"),
    (r"유지\s*보수|라이선스", "maint", "시스템 유지보수·라이선스 (1개당 배분)"),      # 2026-11-30 통합구매 사업예산 포함 비용
    (r"알림톡|문자|SMS", "msg", "알림톡·문자 발송"),
    (r"CS|상담|고객\s*센터", "cs", "CS 대응 (상담원 외 비용)"),
]
# 부자재 업체 검색어 (2026-11-29 사용자: '외부 선물포장 업체, 스티커 제작 업체도 검색')
SEARCH = {"case": ["선물세트 케이스", "선물 상자 제작"], "wrap": ["선물포장 박스", "선물 포장지"], "bag": ["쇼핑백 인쇄 제작", "종이 쇼핑백"],
          "sticker": ["로고 스티커 인쇄 제작", "원형 스티커 인쇄"], "ship": ["택배 박스"]}
BASES = ("견적", "계약", "가정", "입력", "미확인", "발주처 산출내역", "회사 기준")
# 2026-11-29 회사 기준 (사용자 결정): 일반관리비 = 구매비용(직접비) × 10%, 이윤 = (구매비용 + 관리비) × 5%.
# 구매비용 + 관리비 + 이윤 이 예정(입찰) 단가 안에 들어와야 적합 — VAT 포함 공고면 VAT 를 붙여 견준다.
# 이 비율은 콘솔 내부 분석용이며 제안서(제출본·내부 검토본)에는 넣지 않는다.
DEFAULT_ADMIN, DEFAULT_PROFIT = 0.10, 0.05
# 2026-11-29 회사 기준 (사용자): 상담원 1인 1일 인건비 100,000원 · 사무실 한 곳 배송 물류비 1회 100,000원 · 사람마다 택배 1건 3,500원
# (모두 VAT 별도). 산출 내역서는 1개 기준이라 전체 금액을 수량으로 나눠 1개당으로 넣는다.
STAFF_DAILY, OFFICE_FEE, PARCEL_FEE = 100_000, 100_000, 3_500
INDIVIDUAL_RE = re.compile(r"개별\s*(?:배송|발송|주소|택배)|개인별|각\s*(?:주소|가정)|자택|가정\s*배송|1인\s*1\s*배송")


SPLIT_RE = re.compile(r"분할\s*(?:발주|납품|배송)|발주서로\s*분할|수요\s*발생\s*시|수시\s*(?:발주|납품)")


def delivery_guess(facts: dict | None) -> dict:
    """공고에 개별 배송 말이 있으면 '사람마다 택배', 아니면 '사무실 한 곳'.
    2026-11-30 (사용자): 분할 발주(한전 천일염처럼 수요 발생 시 발주서로 나눠 발주)는 배송 횟수를 가정하지 않는다 —
    물류비는 '미확인'으로 두고 입찰 리스크로 표시 (1회 ~ 최소 발주 단위로 나눈 횟수의 범위만 보여 준다)."""
    f = facts or {}
    text = " ".join(str((f.get(k) or {}).get("value") or "") for k in ("inclusions", "delivery_place", "order_way", "price_table",
                                                                       "delivery_each"))
    if INDIVIDUAL_RE.search(text):
        return {"mode": "each", "trips": None, "office_fee": OFFICE_FEE, "parcel": PARCEL_FEE, "why": "공고에 개별 배송 말이 있어요"}
    order = str((f.get("order_way") or {}).get("value") or "")
    if SPLIT_RE.search(order or text):
        nums = [int(n) for n in re.findall(r"(\d+)\s*개", order)]
        return {"mode": "office", "trips": None, "split": True, "min_order": min(nums) if nums else None,
                "office_fee": OFFICE_FEE, "parcel": PARCEL_FEE,
                "why": "분할 발주 — 배송 횟수가 정해지지 않아 물류비는 미확인 (입찰 리스크)"}
    return {"mode": "office", "trips": 1, "office_fee": OFFICE_FEE, "parcel": PARCEL_FEE,
            "why": "발주처 지정 장소(사무실 한 곳)로 납품하는 것으로 봤어요"}


def _apply_staff_delivery(s: dict, q: int | None) -> list[str]:
    """상담원·물류 설정 → 'staff'·'ship' 줄 금액 (1개당). 직접 넣은 금액(견적·계약·입력)은 덮지 않는다. 반환: 계산 메모."""
    notes = []
    st = s.get("staff") or {}
    n, d, daily = st.get("count") or 0, st.get("days") or 0, st.get("daily") or STAFF_DAILY
    lines = s["lines"]
    have = {ln["key"]: ln for ln in lines}
    if n:
        total = n * (d or 0) * daily
        amt = round(total / q) if q and d else None
        note = (f"상담원 {n}명 × {d}일 × {daily:,}원 = {total:,}원" + (f" ÷ {q:,}개" if q else " (수량을 넣으면 1개당으로 나눠요)")
                if d else f"상담원 {n}명 — 투입 일수 미확인 (넣으면 1개당으로 나눠요)")
        line = {"key": "staff", "label": "상담원 인건비 (1개당 배분)", "amount": amt, "basis": "회사 기준" if amt is not None else "미확인",
                "note": note, "search": []}
        if "staff" in have:
            old = have["staff"]
            if old.get("basis") in ("미확인", "회사 기준", None):
                old.update({k: v for k, v in line.items() if k != "key"})
        else:
            lines.insert(max(len(lines) - 1, 1), line)          # 예비비 앞
        notes.append(note)
    elif "staff" in have and have["staff"].get("basis") in ("회사 기준", "미확인"):
        lines.remove(have["staff"])
    dv = s.get("delivery") or {}
    mode = dv.get("mode")
    ship = have.get("ship")
    if mode in ("office", "each") and ship is not None and ship.get("basis") in ("미확인", "회사 기준", None):
        if mode == "each":
            fee = dv.get("parcel") or PARCEL_FEE
            ship.update(amount=fee, basis="회사 기준", note=f"사람마다 택배 1건 {fee:,}원")
        elif dv.get("split") and not dv.get("trips"):
            # 분할 발주 · 횟수 미정 — 금액은 미확인으로 두고 범위만 (입찰 리스크)
            fee = dv.get("office_fee") or OFFICE_FEE
            hi = -(-q // dv["min_order"]) if q and dv.get("min_order") else None
            risk = {"lo_trips": 1, "hi_trips": hi, "lo": round(fee / q) if q else None, "hi": round(fee * hi / q) if q and hi else None,
                    "fee": fee, "min_order": dv.get("min_order")}
            s["delivery_risk"] = risk
            ship.update(amount=None, basis="미확인",
                        note="분할 발주 — 배송 횟수 미정 (입찰 리스크)" + (f": 1회면 1개당 {risk['lo']:,}원" if risk["lo"] else "")
                             + (f", {hi}회(최소 발주 {dv['min_order']}개씩)면 {risk['hi']:,}원" if risk["hi"] else ""))
        else:
            trips, fee = dv.get("trips") or 1, dv.get("office_fee") or OFFICE_FEE
            amt = round(fee * trips / q) if q else None
            ship.update(amount=amt, basis="회사 기준" if amt is not None else "미확인",
                        note=f"사무실 한 곳 배송 {trips}회 × {fee:,}원 = {fee * trips:,}원" + (f" ÷ {q:,}개" if q else " (수량 필요)"))
        notes.append(ship["note"])
    return notes
RATES_BASIS = "회사 기준"
_OLD_DEFAULTS = (0.05, 0.10)                 # 11-29 이전 저장본의 가정값 — 회사 기준으로 바꾼다


def template(facts: dict | None, product: dict | None = None) -> dict:
    """공고 사실(bid_docs.facts) → 빈 산출 내역서. product = {'name','amount','basis'} (고른 상품의 가격)."""
    f = facts or {}
    v = lambda k: (f.get(k) or {}).get("value")  # noqa: E731
    lines = [{"key": "product", "label": f"상품 매입가 ({v('item') or '제안 상품'})", "amount": (product or {}).get("amount"),
              "basis": (product or {}).get("basis") or "미확인", "note": (product or {}).get("name") or "", "search": []}]
    seen = set()
    for inc in v("inclusions") or []:
        for rx, key, label in INCLUSION_KEYS:
            if key not in seen and re.search(rx, inc):
                seen.add(key)
                lines.append({"key": key, "label": label, "amount": None, "basis": "미확인", "note": f"공고: {inc}",
                              "search": SEARCH.get(key, [])})
    if "ship" not in seen:
        lines.append({"key": "ship", "label": "운송·납품 (배송비)", "amount": None, "basis": "미확인",
                      "note": "분할 발주면 건당 배송비 ÷ 건당 수량", "search": SEARCH["ship"]})
    lines.append({"key": "reserve", "label": "하자·교환 예비비", "amount": None, "basis": "미확인", "note": "", "search": []})
    ceiling, ceiling_vat, qty = v("unit_price"), v("unit_vat") or ("별도" if v("unit_price") else None), v("quantity")
    pt = v("price_table")
    if pt and not ceiling:                    # 항목별 예정단가 표 — 가장 많은 항목의 단가·인원을 기준 줄로
        units = [r["unit"] for r in pt["rows"] if r.get("unit")]
        if units:
            ceiling = max(set(units), key=units.count)
            ceiling_vat = pt.get("vat")
            qty = qty or max([r["qty"] for r in pt["rows"] if r.get("unit") == ceiling and r.get("qty")] or [0]) or None
    # 관리비·이윤은 회사 기준. 발주처 산출내역서의 비율은 참고로만 보여 준다 (agency_breakdown)
    return {"lines": lines, "admin_rate": DEFAULT_ADMIN, "profit_rate": DEFAULT_PROFIT, "rates_basis": RATES_BASIS,
            "staff": {"count": v("staff_required") or 0, "days": None, "daily": STAFF_DAILY,
                      "why": f"공고: 상담원 {v('staff_required')}명 이상 — 투입 일수는 확인 필요" if v("staff_required") else None},
            "delivery": delivery_guess(f),
            "agency_breakdown": v("price_breakdown") or [], "price_docs_unread": v("price_docs_unread") or [],
            "agency_table": v("price_table"), "agency_table_src": (f.get("price_table") or {}).get("source"),
            "bid_unit": None, "real_overhead": None, "quantity": qty,
            "ceiling_unit": ceiling, "ceiling_vat": ceiling_vat,
            "est_price": v("est_price"), "budget": v("budget"), "budget_vat": v("budget_vat")}


def merge(saved: dict | None, fresh: dict) -> dict:
    """저장된 입력은 두고, 공고에서 새로 읽은 값(예정 단가·수량·포함 비용 줄)은 채운다."""
    if not saved:
        return fresh
    out = {**fresh, **{k: saved[k] for k in ("admin_rate", "profit_rate", "rates_basis", "bid_unit", "real_overhead", "staff", "delivery")
                       if k in saved}}
    old_dv = saved.get("delivery") or {}
    # 2026-11-30 (GPT 검토): 공고는 개별 배송인데 예전 판단('사무실 한 곳')이 저장돼 남던 문제 — 자동 판단값이면 새로 읽은 쪽으로
    if fresh.get("delivery", {}).get("mode") == "each" and old_dv.get("mode") != "each" and \
            str(old_dv.get("why") or "").startswith("발주처 지정 장소") and old_dv.get("trips") in (None, 1):
        out["delivery"] = fresh["delivery"]
    if (fresh.get("staff") or {}).get("count") and not (saved.get("staff") or {}).get("count"):
        out["staff"] = fresh["staff"]                     # 공고의 상담원 수 (저장본이 0명이면)
    if fresh.get("delivery", {}).get("split") and not old_dv.get("split") and old_dv.get("trips") in (None, 1) and \
            str(old_dv.get("why") or "").startswith("발주처 지정 장소"):
        out["delivery"] = fresh["delivery"]               # 11-29 판에서 '1회'로 가정해 저장된 것 — 분할 발주는 미확인(리스크)로
    if saved.get("rates_basis") in ("가정", "발주처 산출내역", None) and \
            (saved.get("admin_rate"), saved.get("profit_rate")) in (_OLD_DEFAULTS, (None, None)):
        out.update(admin_rate=DEFAULT_ADMIN, profit_rate=DEFAULT_PROFIT, rates_basis=RATES_BASIS)
    have = {ln["key"]: ln for ln in saved.get("lines") or []}
    lines = []
    for ln in fresh["lines"]:
        old = have.pop(ln["key"], None)
        lines.append({**ln, **{k: old[k] for k in ("amount", "basis", "note") if old and old.get(k) not in (None, "")}} if old else ln)
    lines += [ln for ln in have.values() if ln.get("custom") or ln.get("key") == "staff"]
    out["lines"] = lines
    for k in ("quantity", "ceiling_unit"):
        if saved.get(k) and not fresh.get(k):
            out[k] = saved[k]
    return out


def clean(sheet: dict) -> dict:
    """화면에서 온 값 다듬기 — 금액은 0 이상 정수, 비율 0~0.5, 근거는 정해진 낱말."""
    def amt(x):
        try:
            n = int(round(float(str(x).replace(",", ""))))
        except (TypeError, ValueError):
            return None
        return n if 0 <= n <= 100_000_000 else None

    def rate(x, d):
        try:
            r = float(x)
        except (TypeError, ValueError):
            return d
        r = r / 100 if r > 1 else r
        return min(max(r, 0.0), 0.5)

    lines = []
    for ln in (sheet.get("lines") or [])[:20]:
        key = re.sub(r"[^a-z0-9_]", "", str(ln.get("key") or ""))[:20] or f"x{len(lines)}"
        a = amt(ln.get("amount"))
        basis = ln.get("basis") if ln.get("basis") in BASES else "입력"
        if a is not None and basis == "미확인":
            basis = "입력"                                  # 금액을 넣었으면 '미확인'이 아니다
        elif a is None:
            basis = "미확인"
        lines.append({"key": key, "label": str(ln.get("label") or key)[:40], "amount": a,
                      "basis": basis, "note": str(ln.get("note") or "")[:120],
                      "search": [str(s)[:30] for s in (ln.get("search") or [])][:3], **({"custom": True} if ln.get("custom") else {})})
    return {**sheet, "lines": lines, "admin_rate": rate(sheet.get("admin_rate"), DEFAULT_ADMIN),
            "profit_rate": rate(sheet.get("profit_rate"), DEFAULT_PROFIT),
            "rates_basis": sheet.get("rates_basis") if sheet.get("rates_basis") in BASES else "입력",
            "bid_unit": amt(sheet.get("bid_unit")), "real_overhead": amt(sheet.get("real_overhead")),
            "quantity": amt(sheet.get("quantity")), "ceiling_unit": amt(sheet.get("ceiling_unit")),
            "staff": {"count": min(amt((sheet.get("staff") or {}).get("count")) or 0, 500),
                      "days": amt((sheet.get("staff") or {}).get("days")),
                      "daily": amt((sheet.get("staff") or {}).get("daily")) or STAFF_DAILY},
            "delivery": {**(sheet.get("delivery") or {}),
                         "mode": (sheet.get("delivery") or {}).get("mode") if (sheet.get("delivery") or {}).get("mode") in ("office", "each") else None,
                         "trips": amt((sheet.get("delivery") or {}).get("trips")),
                         "office_fee": amt((sheet.get("delivery") or {}).get("office_fee")) or OFFICE_FEE,
                         "parcel": amt((sheet.get("delivery") or {}).get("parcel")) or PARCEL_FEE}}


def compute(sheet: dict) -> dict:
    """산출 — 빈 금액이 있으면 status '산출 불가' (그래도 아는 만큼 합계와 '최대 매입가'는 보여 준다)."""
    s = clean(sheet)
    dv = s.get("delivery") or {}
    if dv.get("mode") == "each" and not re.search(r"개별|사람|택배", str(dv.get("why") or "")):
        dv["why"] = "사람마다 택배로 계산"                   # 배송 방식을 바꾸면 설명도 같이 (GPT 검토 11-30)
    elif dv.get("mode") == "office" and re.search(r"개별|사람마다", str(dv.get("why") or "")):
        dv["why"] = "사무실 한 곳으로 계산 (직접 고름 — 공고는 개별 배송)"
    calc_notes = _apply_staff_delivery(s, s.get("quantity"))
    lines = s["lines"]
    missing = [ln["label"] for ln in lines if ln["amount"] is None]
    known = sum(ln["amount"] or 0 for ln in lines)
    ar, pr = s["admin_rate"], s["profit_rate"]
    ceil_ex = s["ceiling_unit"]
    if ceil_ex and s.get("ceiling_vat") == "포함":
        ceil_ex = round(ceil_ex / 1.1)
    out = {"sheet": s, "missing": missing, "known_direct": known, "status": "산출 불가" if missing else "추정", "calc_notes": calc_notes,
           "ceiling_ex_vat": ceil_ex, "ceiling_in_vat": round(ceil_ex * 1.1) if ceil_ex else None}
    others = sum(ln["amount"] or 0 for ln in lines if ln["key"] != "product")
    others_missing = [ln["label"] for ln in lines if ln["key"] != "product" and ln["amount"] is None]
    if ceil_ex and not others_missing:                     # 예정 단가 안에 관리비·이윤을 맞추려면 상품 매입가는 얼마 이하
        out["max_product"] = int(ceil_ex / (1 + ar) / (1 + pr)) - others
    elif ceil_ex:                                          # 2026-11-30 (GPT 검토) 아는 비용만 빼 둔 임시 상한 + 미반영 비용
        out["max_product_tmp"] = {"amount": int(ceil_ex / (1 + ar) / (1 + pr)) - others, "unreflected": others_missing,
                                  "known_others": others}
    risk = s.get("delivery_risk")
    if risk:
        out["risks"] = [f"분할 발주 — 배송 횟수 미정: 물류비 1개당 {risk['lo']:,}원(1회)" + (f" ~ {risk['hi']:,}원({risk['hi_trips']}회)" if risk.get("hi") else "")
                        + " · 횟수를 정하지 않고 입찰 리스크로 둠"] if risk.get("lo") else ["분할 발주 — 배송 횟수 미정 (입찰 리스크)"]
        ship_label = next((ln["label"] for ln in lines if ln["key"] == "ship"), None)
        if missing == [ship_label] and risk.get("lo"):        # 물류비만 빠졌으면 1회·최대 횟수 두 경우로 적합 여부를 미리 본다
            rng = {}
            for tag in ("lo", "hi"):
                if risk.get(tag) is None:
                    continue
                d = known + risk[tag]
                a_ = round(d * ar)
                u = d + a_ + round((d + a_) * pr)
                mine, ceil_ = ((round(u * 1.1), s["ceiling_unit"]) if s.get("ceiling_vat") == "포함" else (u, ceil_ex))
                rng[tag] = {"trips": risk[f"{tag}_trips"], "ship": risk[tag], "unit": u,
                            "ok": (mine <= ceil_) if ceil_ else None, "room": (ceil_ - mine) if ceil_ else None}
            out["ship_range"] = rng
        if ceil_ex and others_missing == [ship_label]:
            out["max_product_range"] = {tag: int(ceil_ex / (1 + ar) / (1 + pr)) - (others + risk[tag])
                                        for tag in ("lo", "hi") if risk.get(tag) is not None}
    if missing:
        return out
    direct = known
    admin = round(direct * ar)
    profit = round((direct + admin) * pr)
    unit = direct + admin + profit
    out.update(direct=direct, admin=admin, profit=profit, unit_ex_vat=unit, vat=round(unit * 0.1), unit_in_vat=round(unit * 1.1))
    confirmed = all(ln["basis"] in ("견적", "계약") for ln in lines)
    out["status"] = "확정" if confirmed and s["rates_basis"] not in ("가정", "발주처 산출내역") else "추정"   # 발주처 비율은 참고값
    # 적합 판정 — 구매비용+관리비+이윤 ≤ 예정 단가 (VAT 포함 공고면 우리 단가에도 VAT 를 붙여 견준다)
    if ceil_ex:
        vat_in = s.get("ceiling_vat") == "포함"
        mine, ceiling = (round(unit * 1.1), s["ceiling_unit"]) if vat_in else (unit, ceil_ex)
        out["fit"] = {"ok": mine <= ceiling, "ours": mine, "ceiling": ceiling, "vat": "포함" if vat_in else "별도",
                      "room": ceiling - mine}
    bid = s["bid_unit"] or (min(unit, ceil_ex) if ceil_ex else unit)
    out["bid_unit"] = bid
    out["bid_unit_in_vat"] = round(bid * 1.1)
    if ceil_ex:
        out["room_to_ceiling"] = ceil_ex - bid
        out["over_ceiling"] = unit > ceil_ex
    spend = s["real_overhead"] or 0
    keep = bid - direct - spend
    out.update(keep_unit=keep, keep_rate=round(keep / bid, 4) if bid else None, real_overhead=spend)
    q = s["quantity"]
    if q:
        out["scenarios"] = [{"label": label, "qty": n, "sales_ex_vat": bid * n, "keep": keep * n}
                            for label, n in (("추정 수량 전량", q), ("절반만 발주", q // 2))]
    return out


def to_csv(res: dict) -> str:
    """엑셀로 여는 CSV (BOM) — 산출 내역서 한 장."""
    import csv
    import io

    s = res["sheet"]
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    w.writerow(["구분", "항목", "금액(원, VAT 별도, 1개)", "근거", "메모"])
    for ln in s["lines"]:
        w.writerow(["직접비", ln["label"], ln["amount"] if ln["amount"] is not None else "미확인", ln["basis"], ln["note"]])
    if "direct" in res:
        w.writerow(["소계", "직접비 합계", res["direct"], "", ""])
        w.writerow(["간접비", f"일반관리비 ({s['admin_rate']:.1%})", res["admin"], s["rates_basis"], "직접비 × 관리비율"])
        w.writerow(["이윤", f"이윤 ({s['profit_rate']:.1%})", res["profit"], s["rates_basis"], "(직접비 + 관리비) × 이윤율"])
        w.writerow(["합계", "산출 단가 (VAT 별도)", res["unit_ex_vat"], "", ""])
        w.writerow(["", "부가세 10%", res["vat"], "", ""])
        w.writerow(["", "산출 단가 (VAT 포함)", res["unit_in_vat"], "", ""])
        w.writerow(["비교", "예정(추정) 단가 (VAT 별도)", res.get("ceiling_ex_vat") or "미확인", "공고", ""])
        w.writerow(["투찰", "투찰 단가 (VAT 별도)", res["bid_unit"], "", ""])
        w.writerow(["남는 돈", "1개당", res["keep_unit"], "", "투찰 단가 − 직접비 − 실제 관리비"])
        for sc in res.get("scenarios") or []:
            w.writerow(["남는 돈", sc["label"] + f" {sc['qty']:,}개", sc["keep"], "", f"매출(VAT 별도) {sc['sales_ex_vat']:,}원"])
    else:
        w.writerow(["", "산출 불가 — 비어 있는 금액", ", ".join(res["missing"]), "", ""])
    return buf.getvalue()
