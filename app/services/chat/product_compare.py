"""추천 상품 비교 (2026-11-06 p35) — '굴 상품 비교' 칩.

레시피 후보 비교처럼, 방금 보여 준 상품 후보(state['seen'])를 새 검색 없이 같은 기준으로 한 표에 견준다.

* 값은 서버가 보여 준 후보에서만 가져온다(브라우저가 보낸 값은 받지 않는다). 가격은 확인 시각을 함께 적는다.
* 포장 용량은 상품 제목에 적힌 값만 쓴다(pack_fit.package). 제목에 없으면 '용량 미확인'이고 100g당 가격을 계산하지 않는다.
* 100g당 가격은 같은 단위(g)끼리만, 용량을 확인한 상품끼리만 비교한다.
* 필요량이 있으면(굴전·굴국밥 몇 kg) pack_fit 과 같은 기준으로 '필요량 충족 · 부족 · 대용량'을 적는다.
* 판매자 표기(프리미엄·최상급 …)는 확인하지 않은 판매자 주장으로만 적는다.
* 제휴 여부는 행마다 표시하고, 비교 순서·'가장 낮은 가격' 표시에 제휴 가산점은 없다.
* 판매처 이동은 /go/… (또는 쇼핑커넥트 발급 링크 그대로) — 일반 상품 카드와 같은 최상위 새 탭 이동.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal

from app.services.chat import explain
from app.services.recipe_chat import pack_fit

COMPARE_RE = re.compile(r"^\s*(.{1,20}?)\s*상품\s*(후보\s*)?비교(\s*해\s*(줘|주세요)|\s*하기)?\s*[.?!]?\s*$")

# 손질 상태가 먹는 양을 크게 바꾸는 재료 — 표기만 읽는다(확인한 사실 아님)
PREP_MARKS = {
    "굴": (
        re.compile(r"깐\s*(대|중|소)?\s*굴|알\s*굴|굴\s*알|탈각|(?<![가-힣])깐(?![가-힣])"),
        re.compile(r"각\s*굴|석화|껍질\s*(굴|째)|하프\s*셸"),
        "깐굴 표기",
        "껍질째 표기",
        "손질 상태 미표기",
    ),
}
PREP_CTA = {"굴": "깐굴 표기"}  # 비교 카드 한 줄 설명에 넣는 손질 표기 이름


def _basis_unit(cards: list[dict]) -> str:
    """표에서 견줄 단위 — 상품명 용량이 mL 인 상품이 g 보다 많으면 'mL', 아니면 'g'."""
    units = [p["unit"] for p in (pack_fit.package(c.get("title") or "") for c in cards or []) if p]
    # 2026-12-13 GPT 검토(식용유 18L·4.5L×4): 상품명 꼴이 복잡해 포장을 못 읽어도 카드의 용량(mL)·제목의 L 표기로 단위를 맞춘다
    for c in cards or []:
        if c.get("volume_ml"):
            units.append("mL")
        elif c.get("weight_g"):
            units.append("g")
        elif re.search(r"\d\s*(?:ml|l|리터)(?![a-z])", c.get("title") or "", re.I):
            units.append("mL")
    return "mL" if units.count("mL") > units.count("g") else "g"


def cta(name: str, count: int, need: dict | None, extra: int = 0, cards: list[dict] | None = None,
        mixed_grades: bool = False, frozen: int = 0) -> dict:
    """목록 끝 비교 카드 (A안) — 무엇을 비교하는지 한 줄로. cards 를 주면 단위(100g·100ml)를 그 후보에 맞춘다."""
    from app.services.chat import blocks as B

    key = re.sub(r"\s+", "", name)
    # 2026-11-13: 배송비가 확정되지 않아 '총가격'이라 하지 않음 · 2026-12-09 GPT 검토: 올리브유에 '100g당' → 액체면 '100ml당'
    unit = "100ml" if cards and _basis_unit(cards) == "mL" else "100g"
    parts = ["가격", f"{unit}당 가격"]
    if cards and all(c.get("price_compare_blocked") == "bake_size" for c in cards):      # 케이크·키트는 100g당 값을 견주지 않는다
        parts = ["가격"]
    if need and need.get("display"):
        parts.append(f"필요량 {need['display']} 대비")
    if key in PREP_CTA:
        parts.append(PREP_CTA[key])
    if mixed_grades:   # 2026-12-09 사용자 PDF: 칸끼리 견주지 않았다면서 비교 카드는 모든 등급을 함께 — 참고용임을 밝힌다
        parts.append("등급이 다른 후보는 참고로만 나란히")
    if frozen:  # 2026-12-22: 화면엔 5개인데 비교는 3개 — 표에서 빠지는 냉동 칸을 밝힌다
        parts.append(f"냉동 {frozen}개는 제외")
    if extra:   # 2026-12-08 GPT 검토(머랭롤): '추가 후보 3개'가 있는데 비교 카드는 5개 — 무엇을 견주는지 밝힌다
        return B.compare_cta(f"{name} 추천 후보 {count}개, 한눈에 비교하기", " · ".join(parts) + f" · 추가 후보 {extra}개는 제외",
                             f"{name} 상품 비교")
    return B.compare_cta(f"{name} 상품 {count}개, 한눈에 비교하기", " · ".join(parts), f"{name} 상품 비교")


FIT_SHORT = {"fits": "필요량 충족", "partial": None, "unknown": "용량 미확인", "bulk": "대용량"}


def asked_name(text: str) -> str | None:
    m = COMPARE_RE.match(text or "")
    if not m:
        return None
    name = m.group(1).strip()
    if re.search(r"관심|찜|레시피", name):
        return None
    return name or None


def asks_shown(text: str, state: dict) -> bool:
    """방금 보여 준 상품을 견주자는 말인가 — '훈제연어 상품 비교'(비교 카드가 보내는 문장). AI 가 다시 읽을 것이 없다."""
    name = asked_name(text)
    return bool(name and find_set(state, name))


def find_set(state: dict, name: str) -> dict | None:
    flat = re.sub(r"\s+", "", name)
    for s in reversed(state.get("seen") or []):
        if re.sub(r"\s+", "", s.get("query") or "") == flat:
            return s
    # 2026-12-07: '함박스테이크 상품 비교' — 다른 검색어로 찾은 추가 후보 칸만 따로 비교
    for s in reversed(state.get("seen") or []):
        group = [c for c in s.get("cards") or [] if re.sub(r"\s+", "", c.get("more_as") or "") == flat]
        if len(group) >= 2:
            return dict(s, query=name, cards=group, group=name)
    return None


# 고기 상품의 제품 형태 — 원육 / 시즈닝·양념육 / 가공 제품 (상품명 표기 기준)
_FORM_PROCESSED = re.compile(r"함박|떡갈비|미트볼|패티|직화|조리|훈제|완제품|밀키트|너겟|소시지|까스|커틀릿")
_FORM_SEASONED = re.compile(r"시즈닝|양념|마리네이드|숙성\s*소스")
_ORIGIN = re.compile(r"(국내산|한우|한돈|육우|미국산|호주산|뉴질랜드산|캐나다산|스페인산|멕시코산|칠레산|일본산)")


def meat_info(title: str) -> dict | None:
    """비교 표의 고기 칸 — 제품 형태·부위·원산지·등급 (상품명 표기만, 없으면 None 값)."""
    from app.services.chat import meat_grade

    d = meat_grade.describe(title or "")
    if not d.get("kind"):
        return None
    t = title or ""
    form = (
        "가공 제품"
        if (_FORM_PROCESSED.search(t) or d["kind"] == "섞음")
        else "시즈닝·양념육"
        if _FORM_SEASONED.search(t)
        else "원육"
    )
    origin = None
    if "한돈" in t and "한우" in t:
        origin = "국내산(한돈·한우)"
    elif m := _ORIGIN.search(t):
        origin = {"한우": "국내산(한우)", "한돈": "국내산(한돈)", "육우": "국내산(육우)"}.get(m.group(1), m.group(1))
    grade = d.get("grade")
    if grade and d.get("grade_system") and d["grade_system"] != "국내 육질등급":
        grade = f"{grade} ({d['grade_system']})"
    if grade == "1++" and (mb := d.get("marbling")):
        grade += f" 근내지방도 {mb['exact']}" if mb.get("exact") else f" 근내지방도 {mb['range'][0]}~{mb['range'][1]}"
    return {"form": form, "cut": d.get("cut"), "origin": origin, "grade": grade}


def need_for(state: dict, name: str) -> dict | None:
    dp = state.get("dish_purchase") or {}
    need = dp.get("need")
    if need and re.sub(r"\s+", "", need.get("name") or "") == re.sub(r"\s+", "", name):
        return dict(need)
    return None


def _prep(name: str, title: str) -> str | None:
    marks = PREP_MARKS.get(re.sub(r"\s+", "", name))
    if not marks:
        return None
    peeled, shell, yes, shell_label, unknown = marks
    if peeled.search(title or ""):
        return yes
    if shell.search(title or ""):
        return shell_label
    return unknown


def _price(card: dict) -> int | None:
    v = card.get("total") if card.get("total") is not None else card.get("price")
    try:
        v = int(v)
    except TypeError, ValueError:
        return None
    return v if v > 0 else None


def build(name: str, seen_set: dict, need: dict | None, go_for) -> dict:
    """seen_set: {'query','at','cards'}.  go_for(card) -> '/go/…' path.  Returns the product_compare block data."""
    # 업체 제공 상품(partner)은 같은 기준으로 견주지 않는다고 안내한 상품이라 비교 표에서 뺀다
    group = seen_set.get("group")
    # 2026-12-07 GPT 검토: 처음 안내·비교 버튼은 5개인데 비교 표는 다른 검색어로 찾은 추가 후보(함박 6개)까지 11개였다 —
    # 기본 비교는 원래 후보만, 추가 후보 칸은 '…상품 비교'로 따로
    extra = [c for c in seen_set.get("cards") or [] if c.get("more_as") and not group]
    cards = [
        dict(c)
        for c in seen_set.get("cards") or []
        if c.get("title")
        and not c.get("partner")
        and not c.get("frozen")  # 2026-11-11: 냉동 상품도 같은 기준으로 견주지 않는다
        and not c.get("over_budget")  # 2026-12-24: 말한 예산 밖 상품은 화면에서도 따로 접어 두었다
        and (group or not c.get("more_as"))
    ]
    over_n = sum(1 for c in seen_set.get("cards") or [] if c.get("over_budget"))
    frozen_n = sum(1 for c in seen_set.get("cards") or [] if c.get("frozen"))
    dropped_line = None
    if need:
        cards, dropped_line = pack_fit.arrange(cards, need)
    want = None
    if need and need.get("amount") and need.get("unit") in ("g", "mL"):
        want = Decimal(str(need["amount"]))
    # 2026-12-09 GPT 검토(올리브유): 액체(mL)끼리면 '100ml당'으로 — 표에서 더 많은 단위 하나로만 견준다 (g·mL 섞어 견주지 않음)
    basis = _basis_unit(cards)
    rows = []
    for c in cards:
        # 2026-11-11: 옵션 목록·증정분('500g 1+1' 등)은 채팅 카드와 같게 용량·100g당을 쓰지 않고 그 사실을 알린다
        note = explain.weight_note(c.get("title") or "")
        if explain.page_options_unclear(c):  # 2026-12-28: 카드처럼 — 상품명의 용량이 이 가격의 것인지 모른다
            note = {"kind": "options", "label": explain.PAGE_ITEMS_LABEL, "detail": ""}
        pack = None if note else pack_fit.package(c.get("title") or "")
        price = _price(c)
        per100 = None
        if pack and price and pack["unit"] == basis and not c.get("price_compare_blocked"):
            per100 = int((Decimal(price) * 100 / pack["total"]).quantize(Decimal(1)))
        fit = c.get("fit")
        if fit == "partial" and pack and want:
            fit_text = (
                f"필요량의 약 {(pack['total'] / want).quantize(Decimal(1))}배"
                if pack["total"] > want
                else f"{math.ceil(want / pack['total'])}개 필요"
            )
        else:
            fit_text = FIT_SHORT.get(fit) if fit else None
        rows.append(
            {
                "key": c.get("key"),
                "rank": c.get("rank"),
                "title": c.get("title"),
                "image": c.get("image"),
                "mall": c.get("mall") or c.get("source"),
                "go": go_for(c),
                "url": c.get("url"),
                "direct": bool(c.get("direct")),
                "affiliate": bool(c.get("affiliate")),
                "affiliate_program": c.get("affiliate_program"),
                "total": price,
                "shipping_included": c.get("total") is not None,
                "free_shipping": c.get("free_shipping"),
                # 2026-11-13 (S5): 배송비 상태 — 무료 표시·적힌 금액은 '표시'로만 알린다
                "shipping_status": c.get("shipping_status"),
                "shipping_fee": c.get("shipping_fee"),
                "pack": pack_fit.size_text(pack) if pack else None,
                # 2026-11-11: 옵션 목록·증정분이면 '용량 미확인' 대신 그 사실을 알린다
                "weight_note": note,
                "variety_mix": c.get("variety_mix"),  # 2026-11-11: 여러 품종 구성
                "per100g": per100,
                "per100g_unit": ("100ml" if basis == "mL" else "100g") if per100 is not None else None,
                "fit": fit,
                "fit_text": fit_text,
                "prep": _prep(name, c.get("title") or ""),
                "seller_claims": list(c.get("seller_claims") or []),
                "meat": meat_info(c.get("title") or ""),
            }
        )
    # '가장 낮은' 표시 — 같은 기준끼리만. 필요량이 있으면 필요량을 채우는 상품 중에서.
    pool = [r for r in rows if r["total"] is not None and (not need or r["fit"] in ("fits", "partial"))]
    if need:
        pool = [r for r in pool if r["fit"] == "fits"] or pool
    best_total = min(pool, key=lambda r: r["total"])["key"] if len(pool) > 1 else None
    per_pool = [r for r in rows if r["per100g"] is not None]
    best_per = min(per_pool, key=lambda r: r["per100g"])["key"] if len(per_pool) > 1 else None
    # 2026-12-08 사용자 결정: 단가를 견준 상품이 모두 3kg 이상이면 화면에서 '1kg당'으로 (값은 per100g 그대로 내려 보냄)
    sizes = [pack_fit.package(c.get("title") or "") for c in cards]
    per_g = [p["total"] for p, r in zip(sizes, rows) if p and r["per100g"] is not None and p["unit"] == "g"]
    per_unit = "100ml" if basis == "mL" else "1kg" if per_g and min(per_g) >= explain.BIG_UNIT_G else "100g"
    u = per_unit if per_unit != "1kg" else "100g"
    notes = []
    unknown = sum(1 for r in rows if r["pack"] is None and not r["weight_note"])
    unclear = sum(1 for r in rows if r["pack"] is None and not r["weight_note"] and explain.unclear_amount(r["title"]))
    unknown -= unclear
    options = sum(1 for r in rows if r["pack"] is None and (r["weight_note"] or {}).get("kind") == "options")
    bonus = sum(1 for r in rows if r["pack"] is None and (r["weight_note"] or {}).get("kind") == "bonus")
    if unknown:
        notes.append(f"제목에 용량이 없는 {unknown}개는 {u}당 가격을 계산하지 않았어요.")
    if unclear:
        notes.append(f"용량이 낱개인지 전체인지 상품명만으로 알 수 없는 {unclear}개는 {u}당 가격을 계산하지 않았어요.")
    if options:
        notes.append(f"중량 옵션이 있는 {options}개는 고르는 옵션에 따라 가격이 달라 {u}당 가격을 계산하지 않았어요.")
    if bonus:
        notes.append(
            f"증정분이 있는 {bonus}개는 증정 조건(선착순·기간 등)을 상품명만으로 알 수 없어 100g당 가격을 계산하지 않았어요. 판매처에서 확인해 주세요."
        )
    if any(r["prep"] == "손질 상태 미표기" for r in rows):
        notes.append("'깐굴' 표기가 없는 상품은 껍질 무게가 섞였을 수 있어 100g당 가격을 그대로 견주기 어려워요.")
    if any(r["seller_claims"] for r in rows):
        notes.append("판매자 표기(프리미엄·최상급 등)는 판매자 주장이며 확인하지 않았어요.")
    if over_n:
        notes.append(f"말씀하신 예산에 맞지 않는 {over_n}개는 이 표에서 뺐어요.")
    if frozen_n:
        notes.append(f"냉동 상품 {frozen_n}개는 생과·생물과 쓰임새가 달라 이 표에서 뺐어요.")
    if any(r["total"] is not None and not r["shipping_included"] for r in rows):
        notes.append("가격은 상품가예요. 배송비가 확인되지 않은 상품은 총액을 계산하지 않았어요.")
    if any(r["meat"] for r in rows):
        notes.append(
            "제품 형태·부위·원산지·등급은 상품명 표기만 읽었어요 (판매자 표기 · 확인하지 않음). 비어 있으면 상품명에 없는 거예요."
        )
    if extra:
        alts = list(dict.fromkeys(c["more_as"] for c in extra))
        notes.append(
            f"다른 검색어({', '.join(repr(a) for a in alts[:3])})로 찾은 추가 후보 {len(extra)}개는 이 표에서 뺐어요."
        )
    notes.append("평점·후기·도착일은 현재 확보한 정보로는 비교하지 않았어요. 판매처 페이지에서 확인해 주세요.")
    if dropped_line and "뺐어요" in dropped_line:
        notes.append("같은 재료로 볼 수 없는 상품은 비교에서 뺐어요.")
    return {
        "title": f"{name} 추천 상품 비교",
        "need": ({"display": need.get("display"), "basis": need.get("basis")} if need else None),
        "seen_at": seen_set.get("at"),
        "rows": rows,
        "best_total": best_total,
        "best_per100g": best_per,
        "per_unit": per_unit,
        "notes": notes,
        "extra_groups": list(dict.fromkeys(c["more_as"] for c in extra)),
    }
